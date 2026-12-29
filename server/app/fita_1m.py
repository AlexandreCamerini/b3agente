"""Fita de 1 minuto em SOMBRA — mede o que o robô de stop/alvo não enxerga.

O robô (`agent._run_cycle_inner`) olha UM preço a cada passada. Entre duas
passadas o preço pode tocar o stop e voltar, e nos minutos finais do contínuo a
cotação gratuita (15 min de atraso) nem chega a ser lida, porque o laço já saiu
do pregão. Este módulo lê as barras de 1 minuto do dia (abertura, máxima,
mínima, fechamento), decide barra a barra em que minuto e a que preço o marco
teria sido tocado e compara com o que o robô de fato fez.

Contrato da etapa 1:

  • SÓ MEDE. Nada aqui toca carteira, caixa, histórico, agent, Diário ou push.
    As únicas escritas são duas seções próprias do kv (`fita1m`, por usuário,
    e `fita1mDias`, global, com o resumo dos últimos pregões).
  • DESLIGADA por padrão. `B3_FITA_1M=sombra` liga; ausente = nada roda, zero
    requisição. `on` NÃO existe nesta etapa e é tratado como desligado.
  • GLOBAL por ticker: uma requisição por ticker por passada, para todos os
    usuários. Custo O(tickers com marco), nunca O(usuários).
  • Roda DEPOIS dos ciclos, para não atrasar stop/alvo de ninguém, com tempo
    máximo próprio, e nunca derruba o laço.
  • SEM CURSOR: cada passada reavalia o dia inteiro a partir das barras que a
    fonte devolve (`1m x 1d`). Uma passada perdida, um restart ou uma barra que
    chegou atrasada se corrigem sozinhos na passada seguinte.

Regras da decisão por barra:

  • stop: mínima <= stop. Preço = stop, ou a abertura da barra se ela já abriu
    abaixo dele (gap). Alvo: máxima >= alvo, preço = alvo ou a abertura (gap).
  • os dois na mesma barra: o STOP vence (a barra não diz a ordem; vale a
    leitura desfavorável ao usuário, a mesma prioridade do robô).
  • um marco só vale para barras que COMEÇAM depois do minuto em que ele foi
    armado, e até o minuto em que a posição foi encerrada. Mudou o stop, a barra
    antiga continua julgada pelo stop antigo.
  • a última barra devolvida ainda está em formação e fica de fora até haver uma
    posterior ou até ela ser velha demais para mudar.
  • barra de outro dia, do call ou fora do contínuo é ignorada. Minuto sem barra
    é contado e listado, nunca preenchido (CLAUDE.md, princípio 4).

Medir a fonte à mão, sem banco e sem ligar nada:
    cd server && python -m app.fita_1m PETR4 VALE3
"""
from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta
from typing import Optional

from . import db, frescor, obslog, pregao, store

CHAVE = "fita1m"            # kv por usuário: marcos, leituras do robô e avisos do dia
CHAVE_DIAS = "fita1mDias"   # kv global: resumo dos últimos pregões
INTERVALO, PERIODO = "1m", "1d"
CONCORRENCIA = 4
TEMPO_MAX_S = 45            # a passada inteira; o laço não espera mais que isto
FECHA_APOS_MIN = 20         # fim do contínuo + isto: a última barra já chegou
JANELA_APOS_MIN = 35        # até aqui a passada ainda roda (3 chances de fechar o dia)
ULTIMA_CHANCE_MIN = 29      # daqui em diante fecha o dia mesmo com ticker em erro
BARRA_FINAL_MIN = 20        # barra mais velha que isto não muda mais
DIAS_GUARDADOS = 10

_INVALIDOS_LOGADOS: set = set()

# Explicações possíveis. Só `nao_explicada` conta contra a virada da etapa 2.
PENDENTES = ("aguardando_barra", "aguardando_robo")


def modo() -> str:
    """`off` (padrão) ou `sombra`, lido a cada chamada (molde de
    `motor_insumos.modo`). Qualquer outro valor, `on` incluído, é `off` com um
    log de erro por (valor, dia)."""
    v = (os.environ.get("B3_FITA_1M") or "").strip().lower()
    if v in ("", "off"):
        return "off"
    if v == "sombra":
        return "sombra"
    chave = (v, frescor.agora_brt().date())
    if chave not in _INVALIDOS_LOGADOS:
        _INVALIDOS_LOGADOS.add(chave)
        obslog.log("fita", "B3_FITA_1M com valor inválido; tratado como off "
                   "(só existe `sombra` nesta etapa)", level="error", valor=v)
    return "off"


# ------------------------------------------------------------------ relógio ---
def _minuto(dt: datetime) -> str:
    """Mesma forma da chave de vela intraday do `yahoo._candle_key`: ordena como
    texto na ordem cronológica."""
    return dt.astimezone(pregao.BRT).strftime("%Y-%m-%d %H:%M")


def _dt(minuto: str) -> datetime:
    return datetime.strptime(minuto, "%Y-%m-%d %H:%M").replace(tzinfo=pregao.BRT)


def _iso_para_minuto(v) -> Optional[str]:
    try:
        dt = datetime.fromisoformat(str(v))
    except ValueError:
        return None
    return _minuto(dt) if dt.tzinfo is not None else None


def _br_para_minuto(v) -> Optional[str]:
    """`store.now_str` ("dd/mm/aaaa hh:mm", BRT) -> chave de minuto."""
    try:
        return datetime.strptime(str(v)[:16], "%d/%m/%Y %H:%M").strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return None


def limites(d) -> tuple:
    """(início, fim) do contínuo do dia `d` em BRT; fim exclusivo."""
    g = pregao.grade(d)
    base = datetime(d.year, d.month, d.day, tzinfo=pregao.BRT)
    return (base + timedelta(hours=g.abertura[0], minutes=g.abertura[1]),
            base + timedelta(hours=g.fechamento[0], minutes=g.fechamento[1]))


def should_run(agora: datetime) -> bool:
    """Dia de pregão, da abertura até um pouco DEPOIS do fim do contínuo: sem a
    sobra, os últimos 15 minutos nunca seriam avaliados."""
    d = agora.astimezone(pregao.BRT).date()
    if not pregao.is_trading_day(d):
        return False
    ini, fim = limites(d)
    return ini <= agora < fim + timedelta(minutes=JANELA_APOS_MIN)


# ------------------------------------------------------------------- barras ---
def _num(v) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if v == v and 0 < v < float("inf") else None


def barras_fechadas(candles, agora: datetime) -> list:
    """Barras do contínuo de HOJE, em ordem, sem a que ainda está em formação.
    Minuto repetido é fundido; barra sem preço válido some (e aparece como
    minuto sem barra na cobertura)."""
    ini, fim = limites(agora.astimezone(pregao.BRT).date())
    k_ini, k_fim = _minuto(ini), _minuto(fim)
    por_min: dict = {}
    for c in candles or []:
        k = str(c.get("date") or "")
        o, h, lo, cl = (_num(c.get(x)) for x in ("open", "high", "low", "close"))
        if not (k_ini <= k < k_fim) or None in (o, h, lo, cl) or lo > h:
            continue
        b = por_min.get(k)
        por_min[k] = {"m": k, "o": o, "h": h, "l": lo, "c": cl} if b is None else {
            "m": k, "o": b["o"], "h": max(b["h"], h), "l": min(b["l"], lo), "c": cl}
    barras = [por_min[k] for k in sorted(por_min)]
    # A em formação é a última da SÉRIE, que pode estar fora do contínuo (call).
    ultima_serie = max((str(c.get("date") or "") for c in candles or []), default="")
    if barras and barras[-1]["m"] == ultima_serie \
            and agora - _dt(ultima_serie) < timedelta(minutes=BARRA_FINAL_MIN):
        barras.pop()
    return barras


def cobertura(barras: list, agora: datetime) -> dict:
    """Quantos minutos do contínuo já foram avaliados e quais vieram sem barra.
    Minuto sem barra pode ser falta de negócio ou falha da fonte; daqui não dá
    para distinguir, então só se conta e se lista."""
    ini, fim = limites(agora.astimezone(pregao.BRT).date())
    total = int((fim - ini).total_seconds() // 60)
    if not barras:
        return {"esperados": total, "avaliados": 0, "comBarra": 0, "semBarra": [],
                "maiorBuraco": 0, "ate": None, "atrasoS": None}
    ate = _dt(barras[-1]["m"])
    if agora >= fim + timedelta(minutes=FECHA_APOS_MIN):
        ate = fim - timedelta(minutes=1)   # o dia acabou: nada mais vai chegar
    avaliados = int((ate - ini).total_seconds() // 60) + 1
    tem = {b["m"] for b in barras}
    sem, buraco, maior = [], 0, 0
    for i in range(avaliados):
        k = _minuto(ini + timedelta(minutes=i))
        buraco = 0 if k in tem else buraco + 1
        maior = max(maior, buraco)
        if k not in tem:
            sem.append(k[11:])
    return {"esperados": total, "avaliados": avaliados, "comBarra": len(barras), "semBarra": sem,
            "maiorBuraco": maior, "ate": barras[-1]["m"][11:],
            "atrasoS": int((agora - _dt(barras[-1]["m"])).total_seconds()) - 60}


# ------------------------------------------------------------------ decisão ---
def _vigente(versoes: list, minuto: str) -> Optional[float]:
    """Valor do marco que valia quando a barra `minuto` COMEÇOU. Marco armado
    dentro do minuto só vale a partir da barra seguinte."""
    valor = None
    for v in versoes or []:
        if v["desde"] < minuto:
            valor = v["valor"]
    return valor


def tocou(barra: dict, stop, alvo) -> Optional[dict]:
    """O que esta barra executaria, ou None."""
    if stop is not None and barra["l"] <= stop:
        gap = barra["o"] <= stop
        return {"marco": "stop", "minuto": barra["m"], "preco": barra["o"] if gap else stop, "gap": gap}
    if alvo is not None and barra["h"] >= alvo:
        gap = barra["o"] >= alvo
        return {"marco": "alvo", "minuto": barra["m"], "preco": barra["o"] if gap else alvo, "gap": gap}
    return None


def decidir(reg: dict, barras: list) -> Optional[dict]:
    """Primeiro toque do dia para uma posição. PURA."""
    for b in barras:
        if reg.get("ate") and b["m"] > reg["ate"]:
            return None
        hit = tocou(b, _vigente(reg["stop"], b["m"]), _vigente(reg["alvo"], b["m"]))
        if hit:
            return hit
    return None


# --------------------------------------------------------- memória dos marcos ---
def _marcos_que_valem(pos: dict, par: dict) -> dict:
    """Os marcos que o ROBÔ consideraria nesta posição: regra ligada, geometria
    válida (`agent.marcos_efetivos`) e sem a marca "não validado"."""
    from . import agent  # import local: agent importa este módulo dentro do laço
    stop_vale, alvo_vale, _ = agent.marcos_efetivos(pos)
    presos = pos.get("marcoNaoValidado")
    out = {}
    for marco, vale in (("stop", stop_vale), ("alvo", alvo_vale)):
        preso = presos is not None and (not isinstance(presos, dict) or marco in presos)
        out[marco] = _num(pos.get(marco)) if (vale and par["rules"][marco] and not preso) else None
    return out


def _anotar(reg: dict, marco: str, valor, carimbo, agora_min: str, inicio: str) -> None:
    """Acrescenta uma versão do marco quando o valor mudou. `desde` é o carimbo
    que o próprio `store` grava; sem carimbo, a hora em que a mudança foi vista
    (ou `inicio`, na primeira vez que a posição aparece)."""
    versoes = reg[marco]
    if versoes and versoes[-1]["valor"] == valor:
        return
    if not versoes and valor is None:
        return
    c = _iso_para_minuto(carimbo) if (carimbo and valor is not None) else None
    if versoes:
        desde = c if (c and versoes[-1]["desde"] <= c <= agora_min) else agora_min
    else:
        desde = c if (c and c <= agora_min) else inicio
    versoes.append({"desde": desde, "valor": valor})


def _chave_pos(pos: dict) -> str:
    return str(pos.get("posicaoId") or f"{pos.get('t')}|{pos.get('abertaEm') or ''}")


def _vendas(history, reg: dict, dia: str) -> list:
    """Vendas de AÇÃO deste ticker hoje, na vida desta posição, em ordem."""
    out = []
    for h in history or []:
        if not isinstance(h, dict) or h.get("type") != "VENDA" or h.get("t") != reg["t"] \
                or h.get("kind") == "opcao" or h.get("status") == "rejeitada":
            continue
        m = _br_para_minuto(h.get("date"))
        if m and m.startswith(dia) and m >= reg["vistaEm"] and not (reg.get("ate") and m > reg["ate"]):
            out.append({"minuto": m, "preco": _num(h.get("price")), "motivo": h.get("motivo"),
                        "automatica": h.get("origem") == "automatico"})
    return sorted(out, key=lambda v: v["minuto"])


def anotar_usuario(conn, uid, agora: datetime) -> dict:
    """Fotografa os marcos das posições do usuário e devolve o estado do dia.
    Escreve só a seção `fita1m` do próprio usuário (sai junto com a conta em
    `db.kv_delete_user`)."""
    from . import agent
    dia, agora_min = agora.astimezone(pregao.BRT).strftime("%Y-%m-%d"), _minuto(agora)
    est = db.kv_get(conn, CHAVE, None, user_id=uid)
    if not isinstance(est, dict) or est.get("dia") != dia:
        est = {"dia": dia, "pos": {}, "ultCiclo": None, "logados": {}}
    ag = store.get(conn, "agent", user_id=uid) or {}
    cfg = store.get(conn, "config", user_id=uid) or {}
    par = agent.agent_params(ag, app_mode=cfg.get("appMode") if isinstance(cfg, dict) else None)
    # O robô avaliou esta conta desde a última passada? `LAST_USER_RUN` volta ao
    # valor anterior quando o ciclo não conseguiu avaliar.
    ult = agent.LAST_USER_RUN.get(uid)
    avaliou = ult is not None and ult != est.get("ultCiclo")
    est["ultCiclo"] = ult
    vivas = set()
    for pos in store.get(conn, "positions", user_id=uid) or []:
        if not isinstance(pos, dict) or not pos.get("t"):
            continue
        ch = _chave_pos(pos)
        vivas.add(ch)
        reg = est["pos"].get(ch)
        if reg is None:
            aberta = _br_para_minuto(pos.get("abertaEm"))
            inicio = aberta if (aberta and aberta.startswith(dia)) else f"{dia} 00:00"
            reg = est["pos"][ch] = {"t": pos["t"], "vistaEm": inicio, "ate": None,
                                    "stop": [], "alvo": [], "leituras": []}
        valem = _marcos_que_valem(pos, par)
        for marco in ("stop", "alvo"):
            _anotar(reg, marco, valem[marco], pos.get(f"{marco}CriadaEm"), agora_min, reg["vistaEm"])
        livre = store.qty_livre(pos)
        reg["ctx"] = {"executa": par["mode"] == "executar", "livre": livre > 0,
                      "alvoDinamico": bool(par["alvoDinamico"]),
                      "tetoDia": agent._ops_today(ag) >= par["maxOpsDia"],
                      "tetoValor": par["maxValorOp"] or None, "qty": pos.get("qty") or 0}
        if avaliou:
            _anotar_leitura(reg, pos["t"])
    for ch, reg in est["pos"].items():
        if ch not in vivas and reg.get("ate") is None:
            v = _vendas(store.get(conn, "history", user_id=uid), reg, dia)
            reg["ate"] = v[-1]["minuto"] if v else agora_min
    return est


def _anotar_leitura(reg: dict, t: str) -> None:
    """O preço que o robô tinha nas mãos nesta passada (cache, sem rede): é o que
    explica por que ele não viu um toque."""
    from . import candle_provider
    q = candle_provider.peek_quote(t)
    fr = (q or {}).get("frescor") or {}
    m, p = _iso_para_minuto(fr.get("asOf")), _num((q or {}).get("price"))
    if fr.get("ok") and m and p is not None and (not reg["leituras"] or reg["leituras"][-1] != [m, p]):
        reg["leituras"].append([m, p])


# --------------------------------------------------------------- comparação ---
def _por_que_nao_viu(reg: dict, hit: dict, ate: Optional[str], encerrado: bool) -> str:
    """Explica um toque da fita que o robô não executou até `ate`."""
    ctx = reg.get("ctx") or {}
    if not ctx.get("executa", True):
        return "so_sinaliza"
    if not ctx.get("livre", True):
        return "lastro"
    if hit["marco"] == "alvo" and ctx.get("alvoDinamico"):
        return "alvo_dinamico"
    depois = [r for r in reg.get("leituras") or [] if r[0] >= hit["minuto"] and (not ate or r[0] <= ate)]
    if not depois:
        return "sem_leitura_depois" if encerrado else "aguardando_robo"
    nivel = _vigente(reg[hit["marco"]], hit["minuto"])
    viu = [p for _, p in depois if (p <= nivel if hit["marco"] == "stop" else p >= nivel)]
    if not viu:
        return "toque_entre_leituras"
    if ctx.get("tetoDia"):
        return "teto_diario"
    if ctx.get("tetoValor") and viu[0] * ctx.get("qty", 0) > ctx["tetoValor"]:
        return "teto_operacao"
    return "nao_explicada" if encerrado else "aguardando_robo"


def comparar(reg: dict, hit: Optional[dict], vendas: list, barras: list, fim_do_dia: bool) -> Optional[dict]:
    """Uma linha de comparação fita x robô para uma posição, ou None quando
    ninguém executou nada. PURA."""
    robo = next((v for v in vendas if v["automatica"] and v["motivo"] in ("stop", "alvo")), None)
    if hit is None and robo is None:
        return None
    linha = {"t": reg["t"],
             "fitaMarco": hit and hit["marco"], "fitaMinuto": hit and hit["minuto"][11:],
             "fitaPreco": hit and hit["preco"], "fitaGap": bool(hit and hit["gap"]),
             "roboMarco": robo and robo["motivo"], "roboMinuto": robo and robo["minuto"][11:],
             "roboPreco": robo and robo["preco"], "difPreco": None, "atrasoRoboMin": None}
    encerrado = fim_do_dia or bool(reg.get("ate"))
    if hit and robo:
        if robo["preco"] is not None:
            linha["difPreco"] = round(robo["preco"] - hit["preco"], 2)
        linha["atrasoRoboMin"] = int((_dt(robo["minuto"]) - _dt(hit["minuto"])).total_seconds() // 60)
        if hit["marco"] == robo["motivo"]:
            return {**linha, "classe": "ambos", "explicacao": None}
        return {**linha, "classe": "marco_diferente",
                "explicacao": _por_que_nao_viu(reg, hit, robo["minuto"], True)}
    if hit:
        manual = next((v for v in vendas if not v["automatica"]), None)
        if manual and reg.get("ate"):
            return {**linha, "classe": "so_fita", "explicacao": "venda_manual"}
        return {**linha, "classe": "so_fita",
                "explicacao": _por_que_nao_viu(reg, hit, reg.get("ate"), encerrado)}
    # Só o robô vendeu.
    ultima = barras[-1]["m"] if barras else ""
    if ultima < robo["minuto"] and not fim_do_dia:
        exp = "aguardando_barra"
    else:
        exp = _por_que_so_o_robo(reg, robo, barras)
    return {**linha, "classe": "so_robo", "explicacao": exp}


def _por_que_so_o_robo(reg: dict, robo: dict, barras: list) -> str:
    """O robô vendeu e nenhuma barra elegível mostra o toque."""
    marco, venda = robo["motivo"], robo["minuto"]
    versoes = [v for v in reg[marco] if v["valor"] is not None and v["desde"] <= venda]
    if not versoes:
        return "marco_nao_visto"   # armado e vendido entre duas passadas da fita
    nivel, desde = versoes[-1]["valor"], versoes[-1]["desde"]
    de = _minuto(_dt(venda) - timedelta(seconds=frescor.max_idade_s()))
    perto = {b["m"]: b for b in barras if de <= b["m"] <= venda}
    if any(m <= desde and tocou(b, nivel if marco == "stop" else None, nivel if marco == "alvo" else None)
           for m, b in perto.items()):
        return "cotacao_anterior_ao_marco"
    if len(perto) < int((_dt(venda) - _dt(de)).total_seconds() // 60) + 1:
        return "minuto_sem_barra"
    return "nao_explicada"


# ------------------------------------------------------------------ passada ---
async def _baixar(fetch, tickers: list, agora: datetime) -> tuple:
    sem, series, erros = asyncio.Semaphore(CONCORRENCIA), {}, {}

    async def um(t):
        async with sem:
            try:
                r = await fetch(t, PERIODO, INTERVALO)
                series[t] = barras_fechadas((r or {}).get("candles"), agora)
            except Exception as e:  # noqa: BLE001 — 1 ticker ruim não derruba a passada
                erros[t] = (str(e) or type(e).__name__)[:120]
    await asyncio.gather(*(um(t) for t in tickers))
    return series, erros


def _logar_linha(est: dict, ch: str, uid, linha: dict) -> None:
    """Uma linha de log por posição enquanto o resultado não muda (dedupe no kv,
    para um restart não repetir o dia inteiro)."""
    if linha["explicacao"] in PENDENTES:
        return
    assinatura = [linha["classe"], linha["explicacao"], linha["fitaMinuto"], linha["roboMinuto"]]
    if est["logados"].get(ch) == assinatura:
        return
    est["logados"][ch] = assinatura
    obslog.log("fita", "fita 1m x robô", escopo=str(uid)[:8], **linha,
               level="warn" if linha["explicacao"] == "nao_explicada" else "info")


async def run_pass(conn, fetch, agora: datetime) -> dict:
    from . import agent
    agora = agora.astimezone(pregao.BRT)
    dia = agora.strftime("%Y-%m-%d")
    fim_do_dia = agora >= limites(agora.date())[1] + timedelta(minutes=FECHA_APOS_MIN)
    estados, falhas = {}, 0
    for uid in agent.list_server_users(conn):
        try:
            estados[uid] = anotar_usuario(conn, uid, agora)
        except Exception as e:  # noqa: BLE001 — 1 conta não derruba as demais
            falhas += 1
            obslog.log("fita", "conta ignorada nesta passada", level="warn",
                       escopo=str(uid)[:8], erro=repr(e)[:150])
    # Grava as fotos ANTES da rede: se a fonte travar, o histórico do marco fica.
    for uid, est in estados.items():
        db.kv_set(conn, CHAVE, est, user_id=uid)
    tickers = sorted({r["t"] for est in estados.values() for r in est["pos"].values()
                      if r["stop"] or r["alvo"]})
    series, erros = await _baixar(fetch, tickers, agora) if tickers else ({}, {})
    linhas = []
    for uid, est in estados.items():
        for ch, reg in est["pos"].items():
            barras = series.get(reg["t"])
            if barras is None:
                continue   # sem dado não se conclui nada
            vendas = _vendas(store.get(conn, "history", user_id=uid), reg, dia)
            linha = comparar(reg, decidir(reg, barras), vendas, barras, fim_do_dia)
            if linha:
                linhas.append(linha)
                _logar_linha(est, ch, uid, linha)
        db.kv_set(conn, CHAVE, est, user_id=uid)
    cob = {t: cobertura(b, agora) for t, b in series.items()}
    resumo = {
        "dia": dia, "em": _minuto(agora), "contas": len(estados), "tickers": len(tickers),
        "erros": erros, "contasComFalha": falhas,
        "esperados": max((c["esperados"] for c in cob.values()), default=0),
        "avaliadosMin": min((c["avaliados"] for c in cob.values()), default=0),
        "semBarraMax": max((len(c["semBarra"]) for c in cob.values()), default=0),
        "maiorBuraco": max((c["maiorBuraco"] for c in cob.values()), default=0),
        "atrasoMaxS": max((c["atrasoS"] for c in cob.values() if c["atrasoS"] is not None), default=None),
        "toquesFita": sum(1 for x in linhas if x["fitaMarco"]),
        "vendasRobo": sum(1 for x in linhas if x["roboMarco"]),
        "naoExplicadas": sum(1 for x in linhas if x["explicacao"] == "nao_explicada"),
    }
    if tickers:
        obslog.log("fita", "fita 1m passada", level="warn" if erros else "info",
                   **{k: v for k, v in resumo.items() if k not in ("dia", "erros")},
                   erros=";".join(f"{t}:{e}" for t, e in erros.items())[:180] or "-")
    ultima_chance = agora >= limites(agora.date())[1] + timedelta(minutes=ULTIMA_CHANCE_MIN)
    _fechar_dia(conn, resumo, cob, linhas, fim_do_dia and (not erros or ultima_chance))
    return {**resumo, "cobertura": cob, "linhas": linhas}


def _fechar_dia(conn, resumo: dict, cob: dict, linhas: list, pronto: bool) -> None:
    """Uma vez por pregão, depois que a última barra chegou: a linha que diz se
    o critério de aceite foi cumprido (100% dos minutos, zero não explicada)."""
    if not pronto or not resumo["tickers"]:
        return
    dias = [d for d in (db.kv_get(conn, CHAVE_DIAS, None, user_id=None) or []) if isinstance(d, dict)]
    if any(d.get("dia") == resumo["dia"] for d in dias):
        return
    explic: dict = {}
    for x in linhas:
        k = x["classe"] + (":" + x["explicacao"] if x["explicacao"] else "")
        explic[k] = explic.get(k, 0) + 1
    item = {**resumo, "comparacoes": explic,
            "semBarra": {t: c["semBarra"] for t, c in cob.items() if c["semBarra"]}}
    db.kv_set(conn, CHAVE_DIAS, (dias + [item])[-DIAS_GUARDADOS:], user_id=None)
    for t, c in sorted(cob.items()):
        obslog.log("fita", "fita 1m cobertura do dia", t=t, esperados=c["esperados"],
                   avaliados=c["avaliados"], comBarra=c["comBarra"], semBarra=len(c["semBarra"]),
                   maiorBuraco=c["maiorBuraco"], minutos=",".join(c["semBarra"]) or "-")
    obslog.log("fita", "fita 1m fechamento do dia", dia=resumo["dia"], tickers=resumo["tickers"],
               esperados=resumo["esperados"], avaliadosMin=resumo["avaliadosMin"],
               naoExplicadas=resumo["naoExplicadas"], semDado=",".join(sorted(resumo["erros"])) or "-",
               comparacoes=",".join(f"{k}={v}" for k, v in sorted(explic.items())) or "-",
               level="warn" if (resumo["naoExplicadas"] or resumo["erros"]) else "info")


async def maybe_run(conn, fetch, agora: Optional[datetime] = None) -> Optional[dict]:
    """Gancho do `scheduler_loop`. None quando pulou ou falhou; nunca levanta."""
    try:
        if fetch is None or modo() != "sombra":
            return None
        agora = agora or frescor.agora_brt()
        from . import agent
        if not should_run(agora) or agent.kill_switch_on():
            return None
        return await asyncio.wait_for(run_pass(conn, fetch, agora), timeout=TEMPO_MAX_S)
    except Exception as e:  # noqa: BLE001 — medição nunca derruba o laço
        obslog.log("fita", "fita 1m passada falhou", level="warn", erro=repr(e)[:180])
        return None


# --------------------------------------------------------- medição à mão (CLI) ---
async def _medir(tickers: list) -> None:
    from . import yahoo
    agora = frescor.agora_brt()
    print(f"Barras de 1 minuto do Yahoo em {_minuto(agora)} BRT")
    for t in tickers:
        try:
            r = await yahoo.get_history(t, PERIODO, INTERVALO)
        except Exception as e:  # noqa: BLE001
            print(f"  {t}: falhou ({e})")
            continue
        velas = r.get("candles") or []
        c = cobertura(barras_fechadas(velas, agora), agora)
        print(f"  {t}: {len(velas)} barras recebidas, última {velas[-1]['date'] if velas else '-'}; "
              f"{c['comBarra']} de {c['avaliados']} minutos com barra até {c['ate'] or '-'}, "
              f"maior buraco {c['maiorBuraco']} min, atraso {c['atrasoS']} s")


if __name__ == "__main__":
    import sys
    asyncio.run(_medir(sys.argv[1:] or ["PETR4", "VALE3"]))
