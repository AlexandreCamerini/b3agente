"""Sombra do motor de decisão (Fase 53, plano 08; D-01, D-02, D-08, D-09, D-13).

Compara o que o motor decidiria com o que o caminho LEGADO fez no mesmo tick e
grava a diferença numa trilha própria (`execucoes_sombra`). Nada aqui toca
carteira, caixa, histórico, agent ou `execucoes`: a única escrita é
`db.inserir_sombra` (T-53-08-01). Sem rede (a medição D-08 recebe o dict de
cotações pronto). Sem estado de processo além dos dois sets de dedupe de log.

Critério de virada (D-02): só o rótulo `nao_explicada` conta contra ir para
`on`. As linhas com `trajetoria_marca` e, por sessão, as de rótulos 4 a 9 e
`politica_produto` são revistas à mão pelo Alex antes da virada (runbook, 53-12).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from boris_engine.tipos import Acao, R1_FRESCOR, R2_GAP, R3_CONTINUO, R5_ATRASO

from . import db, obslog

BRT = timezone(timedelta(hours=-3))

# Rótulos (11). Origem: CONTEXT D-02 itens 1-3; R-13 itens 4-8; revisão 1 do
# plan-checker, item 9 (politica_produto); Simplificação da sombra
# (orquestrador, 2026-12-13), a etiqueta informativa `trajetoria_marca`.
ROTULOS = (
    "h01_sem_serverEnabled",   # 1
    "d09_call_vendida",        # 2
    "r2_sem_abertura",         # 3
    "alvo_no_limite",          # 4
    "gap_abertura",            # 5
    "r5_lacuna",               # 6
    "a13_irmas",               # 7
    "r1_mais_estrita",         # 8
    "politica_produto",        # 9
    "nao_explicada",           # 10 (única que conta contra a virada)
    "trajetoria_marca",        # 11 (etiqueta; nunca esperada, nunca tira de nao_explicada)
)

_TOL_PRECO = 0.005
_POLITICA_LEGADO = {"sinalizar", "teto_diario", "teto_operacao", "lastro", "marco_nao_validado"}
_FRESCOR_LEGADO = {"cotacao_atrasada"}
_GAP_MOTIVO = "gap_da_abertura_executado_a_mercado"
_MARCA_BLOQUEIO = {"lado_errado_ao_salvar", "nao_validado_aguardando"}


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) != float("inf") else None


def _marcados(marcas, legado, bloqueios) -> set:
    out = set()
    try:
        for m in (marcas or ()):
            if isinstance(m, tuple) and len(m) == 2:
                try:
                    hash(m)
                except TypeError:
                    continue
                out.add(m)
    except TypeError:
        pass
    for k, v in (legado or {}).items():
        if isinstance(v, dict) and v.get("motivo") == "marco_nao_validado":
            out.add(k)
    for b in (bloqueios or ()):
        if isinstance(b, dict) and b.get("motivo") in _MARCA_BLOQUEIO:
            out.add((b.get("t"), b.get("marco")))
    return out


def comparar(decisoes, ordens, bloqueios, legado, *, conta_sem_server_enabled=False,
             agora=None, politica=None, marcas=None) -> list[dict]:
    """Função pura: devolve linhas prontas para `db.inserir_sombra` (sem
    user_id; o `registrar` acrescenta). `rotulos` é lista; `divergente` bool."""
    decisoes = list(decisoes or [])
    ordens = ordens or {}
    bloqueios = [b for b in (bloqueios or []) if isinstance(b, dict)]
    legado = legado or {}
    politica = politica or {}
    marcados = _marcados(marcas, legado, bloqueios)
    dia = (agora.astimezone(BRT).date().isoformat() if isinstance(agora, datetime) and agora.tzinfo
           else (agora.date().isoformat() if isinstance(agora, datetime) else None))

    # (t, marco) -> ordem_id; decisão preferida = EXECUTAR, senão a primeira.
    chave_de = {oid: (o.get("t"), o.get("marco")) for oid, o in ordens.items()}
    por_chave_ordem: dict = {}
    for oid, k in chave_de.items():
        por_chave_ordem.setdefault(k, oid)
    dec_de: dict = {}
    for d in decisoes:
        k = chave_de.get(d.ordem_id)
        if k is None:
            continue
        atual = dec_de.get(k)
        if atual is None or (d.acao == Acao.EXECUTAR and atual.acao != Acao.EXECUTAR):
            dec_de[k] = d
    bloq_de = {}
    for b in bloqueios:
        bloq_de.setdefault((b.get("t"), b.get("marco")), b.get("motivo"))

    universo = list(dict.fromkeys([*por_chave_ordem, *bloq_de, *legado]))
    # irmãs: ticker com algum EXECUTAR do motor (A-13).
    tickers_exec = {k[0] for k, d in dec_de.items()
                    if d.acao == Acao.EXECUTAR and politica.get(d.ordem_id) is None}

    linhas = []
    for k in universo:
        t, marco = k
        oid = por_chave_ordem.get(k)
        d = dec_de.get(k)
        pol = politica.get(d.ordem_id) if d is not None else None
        bloqueio = bloq_de.get(k)
        leg = legado.get(k) if isinstance(legado.get(k), dict) else None
        leg_exec = bool(leg and leg.get("executou"))
        leg_preco = _num(leg.get("preco")) if leg else None
        leg_motivo = leg.get("motivo") if leg else None

        motor_exec = d is not None and d.acao == Acao.EXECUTAR and pol is None
        ex = d.execucao if d is not None else None
        p_motor = _num(ex.preco_execucao) if (ex is not None and motor_exec) else None

        # nada a registrar: motor NADA/ausente, sem bloqueio, legado não executou
        trivial = (d is None or d.acao == Acao.NADA) and bloqueio is None and not leg_exec
        if trivial:
            continue

        divergente = motor_exec != leg_exec
        if motor_exec and leg_exec and p_motor is not None and leg_preco is not None:
            divergente = abs(p_motor - leg_preco) > _TOL_PRECO

        rotulos: list = []
        if divergente:
            eh_gap = d is not None and (d.regra_id == R2_GAP or d.motivo == _GAP_MOTIVO)
            if motor_exec and eh_gap and leg is None:
                # Revisão 2 (D-08 x D-02): gap executado sem rompimento visto pelo
                # legado pode ser a abertura da VÉSPERA (open/low/high de ontem com
                # carimbo de hoje; a prova A1 não distingue). Sempre revisão humana,
                # vence r5_lacuna e h01.
                rotulos = ["nao_explicada"]
            else:
                if conta_sem_server_enabled and motor_exec and not leg_exec:
                    rotulos.append("h01_sem_serverEnabled")
                motor_motivo_lastro = (bloqueio == "lastro") or (pol == "lastro")
                if motor_motivo_lastro and leg_exec and not motor_exec:
                    rotulos.append("d09_call_vendida")
                if (d is not None and d.acao == Acao.ENFILEIRAR and d.regra_id == R2_GAP and leg_exec):
                    rotulos.append("r2_sem_abertura")
                if (d is not None and d.regra_id == R1_FRESCOR and not motor_exec and leg_exec) or \
                        (motor_exec and not leg_exec and leg_motivo in _FRESCOR_LEGADO):
                    rotulos.append("r1_mais_estrita")
                if motor_exec and not leg_exec and (
                        (ex is not None and ex.atrasada) or d.regra_id == R5_ATRASO) and leg_motivo not in _POLITICA_LEGADO:
                    rotulos.append("r5_lacuna")
                if motor_exec and leg_exec and eh_gap:
                    rotulos.append("gap_abertura")
                if (motor_exec and leg_exec and marco == "alvo" and d.regra_id == R3_CONTINUO and not eh_gap):
                    rotulos.append("alvo_no_limite")
                if (d is not None and d.acao == Acao.NADA and leg_exec and t in tickers_exec):
                    rotulos.append("a13_irmas")
                if (d is not None and d.acao == Acao.EXECUTAR and pol not in (None, "lastro") and leg_exec) or \
                        (motor_exec and not leg_exec and leg_motivo in _POLITICA_LEGADO):
                    rotulos.append("politica_produto")
                if not rotulos:
                    rotulos = ["nao_explicada"]
            if k in marcados:
                # Etiqueta informativa (Simplificação da sombra, 2026-12-13): só em
                # linha já divergente, sempre por último, nunca tira nao_explicada.
                rotulos.append("trajetoria_marca")

        if motor_exec:
            acao, motivo_m = "EXECUTAR", d.motivo
        elif d is not None and d.acao == Acao.EXECUTAR:
            acao, motivo_m = "EXECUTAR", pol  # barrado pela política = não executaria
        elif d is not None:
            acao, motivo_m = d.acao.value, d.motivo
        else:
            acao, motivo_m = "NADA", None
        if bloqueio is not None and not motor_exec:
            motivo_m = bloqueio
            acao = acao if d is not None else "BLOQUEIO"

        idade = None
        if ex is not None and isinstance(agora, datetime) and isinstance(ex.cotacao_as_of, datetime):
            try:
                idade = int((agora - ex.cotacao_as_of).total_seconds())
            except TypeError:
                idade = None
        linhas.append({
            "dia_pregao": dia,
            "ticker": t,
            "ordem_id": oid or f"{t}:{marco}",
            "tipo_marco": marco,
            "chave_idempotencia": (d.chave_idempotencia if d is not None else None),
            "acao_motor": acao,
            "regra_motor": (d.regra_id if d is not None else None),
            "motivo_motor": motivo_m,
            "preco_motor": p_motor,
            "executou_legado": (int(leg_exec) if leg is not None else None),
            "preco_legado": leg_preco,
            "motivo_legado": leg_motivo,
            "rotulos": rotulos,
            "divergente": bool(divergente),
            "cotacao_as_of": (ex.cotacao_as_of.isoformat() if ex is not None and ex.cotacao_as_of else None),
            "idade_cotacao_s": idade,
            "fonte": (ex.fonte if ex is not None else None),
            "versao_motor": (d.versao_motor if d is not None else None),
        })
    return linhas


# ---------------------------------------------------------------- registro ---
# Dedupe do log de divergência por (escopo, ordem, rótulos, dia BRT). Em memória
# de processo (best-effort, como o dedupe de `agent._aviso_diario`).
_LOG_VISTOS: set = set()


def registrar(conn, escopo, linhas, agora) -> bool:
    """Grava as linhas em `execucoes_sombra` (única escrita) e loga as
    divergências 1x/dia. Nunca propaga exceção (T-53-08-03)."""
    ok = True
    try:
        dia = agora.astimezone(BRT).date().isoformat() if agora.tzinfo else agora.date().isoformat()
    except Exception:  # noqa: BLE001
        dia = ""
    user = "__anon__" if escopo in (None, "") else str(escopo)
    for linha in (linhas or []):
        try:
            reg = dict(linha)
            reg["user_id"] = user
            if isinstance(reg.get("rotulos"), (list, tuple)):
                reg["rotulos"] = json.dumps(list(reg["rotulos"]), ensure_ascii=False)
            reg["divergente"] = 1 if reg.get("divergente") else 0
            db.inserir_sombra(conn, reg)
        except Exception as e:  # noqa: BLE001
            ok = False
            obslog.log("motor", "sombra: falha ao gravar linha", level="warn", erro=repr(e)[:150])
            continue
        if linha.get("divergente"):
            rot = linha.get("rotulos")
            ch = (user, linha.get("ordem_id"), tuple(rot) if isinstance(rot, (list, tuple)) else (rot,), dia)
            if ch in _LOG_VISTOS:
                continue
            _LOG_VISTOS.add(ch)
            try:
                obslog.log(
                    "motor", "sombra: divergência legado x motor", level="warn",
                    escopo=user[:8], t=linha.get("ticker"), marco=linha.get("tipo_marco"),
                    motor_acao=linha.get("acao_motor"), motor_regra=linha.get("regra_motor"),
                    motor_motivo=linha.get("motivo_motor"), motor_preco=linha.get("preco_motor"),
                    legado_executou=linha.get("executou_legado"), legado_preco=linha.get("preco_legado"),
                    legado_motivo=linha.get("motivo_legado"), rotulos=",".join(map(str, rot or [])))
            except Exception:  # noqa: BLE001
                pass
    return ok


# ------------------------------------------------------------- medição D-08 ---
_MEDIDOS: set = set()
_ULTIMO: dict = {}      # t -> assinatura da última linha pós-janela (só loga se mudar)
_JANELA_MIN = 20        # janela original: uma linha por ticker por minuto
_ESTENDIDA_MIN = 90     # 2026-12-21: depois da janela, até 11:30 BRT, só quando o estado muda


def medir_abertura(quotes_data, agora, cal, *, vesperas=None, intraday=None) -> int:
    """D-08: linhas de obslog com asOf/price/open/low/high/fonte/openVespera e, só
    como medição (2026-12-21), openIntraday/barraIntraday (open e `date` da 1ª barra
    de 15 min do dia no cache; None = ainda sem barra) e minDesdeAbertura.
    Nos 20 min iniciais do contínuo: uma linha por ticker por minuto. Depois da
    janela, até `_ESTENDIDA_MIN` min (11:30 BRT), uma linha por ticker só quando
    open/openIntraday/barraIntraday/fonte mudam, para ler a hora em que o open do
    dia chega sem ruído (pedido do Alex, 2026-12-21; D-08 de 21/12 parou às 10:16
    com open do dia em 2 de 8 tickers). Sem requisição: recebe o dict de cotações
    pronto. A leitura desta medição está no runbook (53-12). Devolve quantas
    linhas logou."""
    try:
        d = agora.astimezone(BRT).date()
        ini = cal.inicio_continuo(d)
    except Exception:  # noqa: BLE001
        return 0
    if ini is None or not (ini <= agora < ini + timedelta(minutes=_ESTENDIDA_MIN)):
        return 0
    na_janela = agora < ini + timedelta(minutes=_JANELA_MIN)
    min_desde = int((agora - ini).total_seconds() // 60)
    minuto = agora.astimezone(BRT).strftime("%Y-%m-%dT%H:%M")
    for k in [k for k in _MEDIDOS if not k[1].startswith(d.isoformat())]:
        _MEDIDOS.discard(k)
    if not na_janela and _ULTIMO.get("_dia") != d.isoformat():
        _ULTIMO.clear()
        _ULTIMO["_dia"] = d.isoformat()
    vesperas = vesperas or {}
    intraday = intraday or {}
    n = 0
    for t, q in (quotes_data or {}).items():
        if not isinstance(q, dict) or (t, minuto) in _MEDIDOS:
            continue
        intra = intraday.get(t) or {}
        if not na_janela:
            assinatura = (q.get("open"), intra.get("open"), intra.get("date"), q.get("source"))
            if _ULTIMO.get(t) == assinatura:
                continue
            _ULTIMO[t] = assinatura
        _MEDIDOS.add((t, minuto))
        obslog.log("motor", "medicao D-08 abertura", level="info", t=t, asOf=q.get("asOf"),
                   price=q.get("price"), open=q.get("open"), low=q.get("low"), high=q.get("high"),
                   fonte=q.get("source"), openVespera=vesperas.get(t),
                   openIntraday=intra.get("open"), barraIntraday=intra.get("date"),
                   minDesdeAbertura=min_desde, naJanela=na_janela)
        n += 1
    return n
