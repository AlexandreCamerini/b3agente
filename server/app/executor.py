"""Executor único de stop/alvo de AÇÃO do motor de decisão (Fase 53, 53-06).

`aplicar` é a ÚNICA função que grava a venda de stop/alvo de ação com
`B3_MOTOR_EXECUTOR=on` (D-03). Tudo que muda dinheiro virtual (positions, cash,
history, agent.opsToday) e a linha de auditoria em `execucoes` entram na MESMA
transação SQLite. Cálculo financeiro vem de `store.venda_nucleo` (princípio 5):
nenhuma aritmética de lucro/prejuízo neste arquivo.

R-01 (RESEARCH): scheduler e handlers `async def` compartilham a conexão da
thread do event loop. Por isso `aplicar` é `def` síncrona e o bloco
BEGIN IMMEDIATE -> COMMIT roda sem `await`, sem rede, sem log e sem evento; o
guardião AST de `test_motor_executor_aplicar.py` trava isso por lista de
chamadas PERMITIDAS. Log de erro e eventos saem FORA do `with`, depois do COMMIT.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from . import db, executor_estado, motor_sombra, obslog, skill_ref, store
from .calendario_pregao import CalendarioPregao
from boris_engine.tipos import BRT, R1_FRESCOR, R2_GAP, R6_PERNA, Acao, Lado, TipoOrdem

_ANON = "__anon__"
_TOL_MARCO = 0.01  # tolerância de centavo ao comparar o marco gravado com o gatilho da Ordem


@dataclass
class ResultadoAplicar:
    executada: bool
    motivo: str | None
    pnl: float | None = None
    qtd: int | None = None
    preco: float | None = None
    execucao_id: int | None = None
    entrada: dict | None = None


def _recusa(motivo: str) -> ResultadoAplicar:
    return ResultadoAplicar(executada=False, motivo=motivo)


def _marco_da_ordem(ordem) -> str | None:
    if ordem.tipo is TipoOrdem.STOP_LOSS:
        return "stop"
    if ordem.tipo is TipoOrdem.ALVO:
        return "alvo"
    return None


def aplicar(conn, escopo, decisao, ordem, par, *, agora) -> ResultadoAplicar:
    """Aplica uma Decisao EXECUTAR de venda de ação. SÍNCRONA (R-01).

    Saídas sem escrita dentro do bloco (obsoleta, ja_executada, lastro, teto_*)
    deixam o `with` normalmente: o COMMIT é de uma transação vazia, aceitável.
    O dado derivado do relógio (`agora` é parâmetro) é calculado ANTES do bloco.
    """
    uid = escopo if escopo else _ANON
    exe = decisao.execucao
    marco = _marco_da_ordem(ordem)

    # ---- pré-checagem (D-09/R-04): perna R6, grupo, compra, ticker alheio ----
    lastro_ok = (decisao.acao is Acao.EXECUTAR and exe is not None and marco is not None
                 and decisao.grupo is None and decisao.regra_id != R6_PERNA
                 and decisao.lado in (None, Lado.VENDA) and ordem.lado is Lado.VENDA
                 and (decisao.ticker is None or decisao.ticker == ordem.ticker))
    if not lastro_ok:
        obslog.log("motor", "executor recusou decisão fora do escopo de stop/alvo de ação",
                   level="error", ordem=ordem.id, regra=decisao.regra_id,
                   grupo=decisao.grupo, lado=str(decisao.lado), ticker=decisao.ticker)
        return _recusa("lastro")

    # ---- insumos puros, fora do bloco ----
    hora_exec = exe.hora_execucao
    idade_s = max(0, int((hora_exec - exe.cotacao_as_of).total_seconds()))
    hoje = agora.astimezone(BRT).date().isoformat()
    preco = float(exe.preco_execucao)
    qtd = int(ordem.qtd)
    valor_op = qtd * preco  # só para o teto por operação; não é número de carteira
    linha = {
        "user_id": uid, "chave_idempotencia": exe.chave_idempotencia,
        "ordem_id": ordem.id, "ticker": ordem.ticker, "lado": "venda", "qtd": qtd,
        "preco_gatilho": float(exe.preco_gatilho),
        "hora_gatilho": exe.hora_gatilho.isoformat() if exe.hora_gatilho else None,
        "motivo_hora_gatilho": exe.motivo_hora_gatilho,
        "preco_execucao": preco, "hora_execucao": hora_exec.isoformat(),
        "cotacao_as_of": exe.cotacao_as_of.isoformat(), "idade_cotacao_s": idade_s,
        "fonte": exe.fonte, "regra_id": exe.regra_id, "versao_motor": exe.versao_motor,
        "atrasada": 1 if exe.atrasada else 0, "modo": "on",
    }

    saida = None          # motivo de saída sem escrita
    resultado = None      # (pnl, entrada, execucao_id) quando gravou
    erro_banco = None
    erro_venda = None
    transacao_alheia = False
    try:
        with store.ORDER_LOCK:
            if conn.in_transaction:
                # Fail-closed: nunca comitar nem reverter escrita de outro.
                transacao_alheia = True
            else:
                # R-01: NENHUM await daqui até o fim do with. R-02: só kv_set(commit=False).
                with db.transacao(conn):
                    ag = store.get(conn, "agent", user_id=escopo)
                    positions = store.get(conn, "positions", user_id=escopo)
                    cash = store.get(conn, "cash", user_id=escopo)
                    history = store.get(conn, "history", user_id=escopo)
                    pos = None
                    for p in positions:
                        if p.get("t") == ordem.ticker:
                            pos = p
                            break
                    ja = conn.execute(
                        "SELECT 1 FROM execucoes WHERE user_id = ? AND chave_idempotencia = ?",
                        (uid, exe.chave_idempotencia)).fetchone()
                    if ja is not None:
                        saida = "ja_executada"
                    elif pos is None or int(pos.get("qty") or 0) != qtd:
                        saida = "obsoleta"
                    elif not isinstance(pos.get(marco), (int, float)) \
                            or abs(float(pos.get(marco)) - float(ordem.gatilho)) > _TOL_MARCO:
                        saida = "obsoleta"
                    elif pos.get("marcoNaoValidado") is not None \
                            and (not isinstance(pos.get("marcoNaoValidado"), dict)
                                 or marco in pos.get("marcoNaoValidado")):
                        # fail-closed (marca malformada tambem barra); inline porque o
                        # guardiao do bloco `aplicar` restringe chamadas a store.*
                        saida = "obsoleta"  # D-13: marca de "não validado" surgiu desde a Ordem
                    elif store.qty_livre(pos) < qtd:
                        saida = "lastro"
                    else:
                        ops_hoje = int(ag.get("opsToday") or 0) if ag.get("opsDate") == hoje else 0
                        teto_dia = int(ag.get("maxOpsDia") or 3)
                        teto_val = float(ag.get("maxValorOp") or 0)
                        if ops_hoje >= teto_dia:
                            saida = "teto_diario"
                        elif teto_val > 0 and valor_op > teto_val:
                            saida = "teto_operacao"
                        else:
                            exec_id = db.inserir_execucao(conn, linha)
                            try:
                                positions, cash, history, pnl, entrada = store.venda_nucleo(
                                    positions, cash, history, ordem.ticker, preco, qtd, marco,
                                    "automatico", extra={"regra_id": exe.regra_id,
                                                         "execucao_id": exec_id})
                            except ValueError as e:  # WR-03: recusa do núcleo (preço inválido...)
                                erro_venda = str(e)  # sem chamada nova no bloco (guardião)
                                raise
                            db.kv_set(conn, "positions", positions, user_id=escopo, commit=False)
                            db.kv_set(conn, "cash", cash, user_id=escopo, commit=False)
                            db.kv_set(conn, "history", history, user_id=escopo, commit=False)
                            db.kv_set(conn, "agent", {**ag, "opsToday": ops_hoje + 1, "opsDate": hoje},
                                      user_id=escopo, commit=False)
                            resultado = (pnl, entrada, exec_id)
    except sqlite3.IntegrityError as e:
        if str(e).startswith("UNIQUE constraint failed"):
            # UNIQUE(user_id, chave): corrida entre a checagem e o INSERT; a transação já voltou.
            saida, resultado = "ja_executada", None
        else:
            # WR-02: NOT NULL/CHECK etc. não é idempotência. Nada foi gravado (rollback); sem
            # disfarçar de "ja_executada" (silencioso a cada ciclo): conta como falha interna.
            obslog.log("motor", "executor: violação de integridade que não é a chave R8",
                       level="error", ordem=ordem.id, t=ordem.ticker, erro=str(e))
            saida, resultado = "falha_interna", None
    except ValueError:
        if erro_venda is None:
            raise  # ValueError de outra origem (não é a recusa do núcleo): propaga como antes
        # WR-03: venda_nucleo recusou (ex.: preço inválido). A transação já voltou: caixa e
        # posição intactos. Falha interna visível, nunca silêncio.
        obslog.log("motor", "executor: venda_nucleo recusou a venda", level="error",
                   ordem=ordem.id, t=ordem.ticker, erro=erro_venda)
        saida, resultado = "falha_interna", None
    except sqlite3.OperationalError as e:
        # Lock do SQLite depois do busy_timeout (inclusive no BEGIN IMMEDIATE). Sem retentativa
        # aqui: a chave R8 não foi gravada, o ciclo seguinte decide de novo e R8 evita duplicar.
        saida, resultado, erro_banco = "banco_ocupado", None, str(e)

    if transacao_alheia:
        obslog.log("motor", "executor recusou: transação alheia aberta na conexão",
                   level="error", ordem=ordem.id, t=ordem.ticker)
        return _recusa("transacao_alheia")
    if erro_banco is not None:
        obslog.log("motor", "executor sem lock do banco; tenta de novo no próximo ciclo",
                   level="warn", t=ordem.ticker, erro=erro_banco)
        return _recusa("banco_ocupado")
    if resultado is None:
        return _recusa(saida or "obsoleta")
    pnl, entrada, exec_id = resultado
    return ResultadoAplicar(executada=True, motivo=None, pnl=pnl, qtd=qtd, preco=preco,
                            execucao_id=exec_id, entrada=entrada)


# ---------------------------------------------------------------------------
# motivos e eventos (fora da transação, depois do COMMIT)
# ---------------------------------------------------------------------------
_MOTIVOS_R1 = frozenset({
    "cotacao_atrasada", "fora_do_pregao_corrente", "sem_negocio_no_dia",
    "carimbo_sem_fuso", "sem_cotacao", "fora_do_pregao_pelo_calendario",
    "sem_carimbo", "carimbo_futuro",
})
_MOTIVOS_R2 = frozenset({"sem_abertura", "abertura_sem_prova", "abertura_inconsistente"})
_MOTIVOS_DIRETOS = frozenset({"lastro", "teto_diario", "teto_operacao", "falha_interna",
                              "lado_errado_ao_salvar"})
_PREFIXO_R6 = "perna_vinculada_sem_cotacao_valida"


def motivo_push(motivo) -> str:
    """Motivo do motor/bloqueio -> motivo de `naoExecutado` (frase em
    `skill_ref.PUSH_CORPOS_NAO_EXECUTADO`). Desconhecido = `falha_interna`
    (fail-closed e honesto: nada foi vendido, nova tentativa a cada ciclo)."""
    m = str(motivo or "")
    if m in _MOTIVOS_DIRETOS:
        return m
    if m in _MOTIVOS_R1 or m.startswith("cotacao_"):
        return "cotacao_atrasada"
    if m.startswith(_PREFIXO_R6):
        return "lastro"
    if m in _MOTIVOS_R2:
        return "sem_abertura_confiavel"
    return "falha_interna"


def evento_execucao(ordem, decisao, res, cot_dict, marco) -> dict:
    """Evento do Diário da venda executada: mesmo molde do legado (agent.py,
    kind "buy", tag stop|alvo) + regraId, execucaoId, atrasada. Só números do
    ResultadoAplicar/Execucao; asOf e idade vêm do que foi GRAVADO (H-02)."""
    from . import agent  # import local: agent importa executor (53-09)
    exe = decisao.execucao
    cot = cot_dict if isinstance(cot_dict, dict) else {}
    tag = "stop" if marco == "stop" else "alvo"
    idade = max(0, int((exe.hora_execucao - exe.cotacao_as_of).total_seconds()))
    return {
        "time": agent._now_str(), "kind": "buy", "t": ordem.ticker, "tag": tag,
        "pnl": res.pnl, "fonte": exe.fonte,
        **({"fallback": True} if cot.get("fallback") else {}),
        "asOf": exe.cotacao_as_of.isoformat(), "idadeCotacaoS": idade,
        "preco": res.preco,
        "regraId": exe.regra_id, "execucaoId": res.execucao_id, "atrasada": bool(exe.atrasada),
        "text": (f"Proteção simulada: {ordem.ticker} vendido ({tag}) a R$ {skill_ref.num_br(res.preco)}."
                 f" Resultado realizado: R$ {skill_ref.num_br_sinal(res.pnl)}."),
    }


def evento_nao_executado(ticker, marco, motivo, preco, limite=None, fonte=None) -> dict:
    """Evento `warn` SEM `tag` (não muda a classe de push) com o campo
    estruturado `naoExecutado` que o funil de push já lê."""
    from . import agent  # import local: sem ciclo
    mp = motivo_push(motivo)
    tipo = "stop" if marco == "stop" else "alvo"
    return {
        "time": agent._now_str(), "kind": "warn", "t": ticker,
        "text": (f"{ticker}: {tipo} atingido a R$ {skill_ref.num_br(preco)}, mas a venda simulada "
                 f"não foi feita ({mp.replace('_', ' ')}). Nada foi vendido."),
        "naoExecutado": agent._marco_nao_executado(tipo, mp, ticker, preco, limite, fonte),
    }


# ===========================================================================
# 53-09: orquestração do ciclo (A1) — decidir -> política do produto -> aplicar
# ===========================================================================
# Fase 53, D-01/D-03/D-04/D-11. `agent._run_cycle_inner` chama `ciclo_a1` em
# `on` e `sombra` em `sombra`; o legado de A1 continua no agent.py atrás de
# `modo != "on"`. NENHUMA aritmética financeira aqui (princípio 5): preço e pnl
# vêm do motor e de `store.venda_nucleo` (via `aplicar`).
# O motor é sempre chamado pelo atributo do módulo (`executor_estado.decidir_escopo`,
# `motor_sombra.comparar`), nunca por `from ... import`, para o monkeypatch dos testes.

# Contador em memória (escopo -> ciclos seguidos com >=1 decisão em transacao_alheia /
# banco_ocupado). Zera no restart do processo (aceito: a falha volta a ser contada em
# 4 ticks). Revisão 4 (W-f).
# INVARIANTE (53-REVIEW IN-04): só roda no event loop (`ciclo_a1` e a passada são
# `async` no mesmo loop); read-modify-write sem lock. Chamador em thread-pool
# exigiria `threading.Lock`.
_FALHAS_INTERNAS: dict = {}
_LIMITE_FALHAS = 3
_MOTIVOS_FALHA_INTERNA = ("transacao_alheia", "banco_ocupado", "falha_interna")


def _chave_escopo(escopo) -> str:
    return escopo if escopo else _ANON


def contar_falha_interna(escopo) -> int:
    """Soma 1 ao contador do escopo (o ramo `on` do agent chama quando o `ciclo_a1`
    inteiro levanta). Devolve o novo valor."""
    k = _chave_escopo(escopo)
    _FALHAS_INTERNAS[k] = _FALHAS_INTERNAS.get(k, 0) + 1
    return _FALHAS_INTERNAS[k]


def falha_total_ciclo(conn, escopo, posicoes_efetivas, par, quotes_data) -> list:
    """WR-01: `ciclo_a1` inteiro levantou em `on` (ex.: `decidir_escopo`). Conta a falha e,
    passado o limite, devolve os avisos de "falha interna repetida" (deduplicados por dia via
    `_aviso_diario`, com `naoExecutado` só em mode executar) para cada marco armado. Não
    vende nada: o legado de A1 segue desligado em `on` (D-03, escritor único)."""
    from . import agent  # import local: agent importa executor
    n = contar_falha_interna(escopo)
    obslog.log("agent", "motor ciclo_a1 falhou", level="error", escopo=_chave_escopo(escopo)[:8],
               ticks=n)
    if n <= _LIMITE_FALHAS:
        return []
    mode_exec = (par or {}).get("mode") == "executar"
    events: list = []
    for p in (posicoes_efetivas or []):
        if not isinstance(p, dict) or not isinstance(p.get("t"), str):
            continue
        t = p["t"]
        preco = _preco_getter(quotes_data or {}, t)
        for marco in ("stop", "alvo"):
            if not _num_ok(p.get(marco)) or p.get(marco) <= 0:
                continue
            for ev in agent._aviso_diario(conn, escopo, "avisoFalhaInterna", f"{marco}:{t}", t,
                                          _texto_falha_interna(t, marco)):
                if mode_exec:  # D-11
                    ev["naoExecutado"] = agent._marco_nao_executado(
                        marco, "falha_interna", t, preco, None, None)
                events.append(ev)
    return events


def _num_ok(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v \
        and abs(v) != float("inf")


def _preco_getter(quotes_data, t):
    q = (quotes_data or {}).get(t) if isinstance(quotes_data, dict) else None
    p = q.get("price") if isinstance(q, dict) else None
    return float(p) if _num_ok(p) else None


def _fonte_getter(quotes_data, t):
    q = (quotes_data or {}).get(t) if isinstance(quotes_data, dict) else None
    return q.get("source") if isinstance(q, dict) else None


def _cruzou(marco, preco, gatilho) -> bool:
    """Mesma regra de `agent._gatilho_saida`: stop <=, alvo >=."""
    if not _num_ok(preco) or not _num_ok(gatilho):
        return False
    return preco <= gatilho if marco == "stop" else preco >= gatilho


def politica_a1(decisoes, ordens, par, ag, posicoes, agora) -> dict:
    """Política do produto sobre as decisões EXECUTAR (R-12). PURA e fonte única:
    `ciclo_a1` e `sombra` a usam. Devolve {ordem_id: None | "sinalizar" | "teto_diario"
    | "teto_operacao" | "lastro"} só para decisões EXECUTAR. Contador simulado de
    opsToday (dia BRT de `agora`): cada decisão liberada consome uma operação."""
    par = par or {}
    ag = ag or {}
    hoje = agora.astimezone(BRT).date().isoformat()
    feitas = int(ag.get("opsToday") or 0) if ag.get("opsDate") == hoje else 0
    teto_dia = int(par.get("maxOpsDia") or 3)
    teto_val = float(par.get("maxValorOp") or 0)
    por_t = {p.get("t"): p for p in (posicoes or []) if isinstance(p, dict)}
    saida: dict = {}
    for d in decisoes or []:
        if d.acao is not Acao.EXECUTAR:
            continue
        ent = (ordens or {}).get(d.ordem_id)
        ordem = ent[0] if ent else None
        pos = ent[1] if ent else por_t.get(d.ticker)
        exe = d.execucao
        if par.get("mode") != "executar":
            saida[d.ordem_id] = "sinalizar"
            continue
        qtd = int(ordem.qtd) if ordem is not None else 0
        if pos is not None and qtd and store.qty_livre(pos) < qtd:
            saida[d.ordem_id] = "lastro"
            continue
        if feitas >= teto_dia:
            saida[d.ordem_id] = "teto_diario"
            continue
        valor_op = qtd * float(exe.preco_execucao) if exe is not None else 0.0
        if teto_val > 0 and valor_op > teto_val:
            saida[d.ordem_id] = "teto_operacao"
            continue
        saida[d.ordem_id] = None
        feitas += 1
    return saida


def _medir_abertura(quotes_data, agora) -> None:
    """D-08: medição da abertura sem requisição nova (usa o quotes_data pronto)."""
    try:
        cal = CalendarioPregao()
        dia = agora.astimezone(BRT).date()
        vesperas = {}
        for t in list((quotes_data or {}).keys()):
            vela = executor_estado.vela_do_pregao_anterior(t, dia)
            if isinstance(vela, dict) and _num_ok(vela.get("open")):
                vesperas[t] = vela["open"]
        motor_sombra.medir_abertura(quotes_data, agora, cal, vesperas=vesperas)
    except Exception as e:  # noqa: BLE001 - medição nunca derruba o ciclo
        obslog.log("motor", "medir_abertura falhou", level="warn", erro=repr(e))


def _marcas_do_snapshot(posicoes) -> frozenset:
    """Conjunto de (t, marco) com `marcoNaoValidado` presente nas posições que a
    sombra recebeu (snapshot de ANTES da guarda legada). Total: chave stop/alvo
    presente conta qualquer que seja o valor; marca presente que não é dict marca
    os dois marcos; posição que não é dict ou sem `t` string é pulada."""
    out: set = set()
    try:
        for p in posicoes or ():
            if not isinstance(p, dict) or not isinstance(p.get("t"), str):
                continue
            m = p.get("marcoNaoValidado")
            if m is None:
                continue
            if isinstance(m, dict):
                for marco in ("stop", "alvo"):
                    if marco in m:
                        out.add((p["t"], marco))
            else:
                out.add((p["t"], "stop"))
                out.add((p["t"], "alvo"))
    except Exception as e:  # noqa: BLE001
        obslog.log("motor", "marcas do snapshot da sombra falharam", level="warn", erro=repr(e))
    return frozenset(out)


# ---- textos (frases do legado de agent.py; origem apontada) ----------------
def _texto_sinal(t, marco, preco) -> str:
    # Mesmo texto de agent.py ("Sinal do agente", ramo `par["mode"] != "executar"`).
    motivo = "stop atingido" if marco == "stop" else "alvo atingido"
    return (f"Sinal do agente: {t} com {motivo} (R$ {skill_ref.num_br(preco)}). "
            f"Modo 'apenas sinalizar' — nenhuma operação feita.")


def _texto_lastro(t, marco, preco, pos) -> str:
    motivo = "stop atingido" if marco == "stop" else "alvo atingido"
    trav = (pos or {}).get("qtyTravada")
    quem = f"{trav} ação(ões) estão travadas" if trav else "as ações estão travadas"
    return (f"{t} com {motivo} (R$ {skill_ref.num_br(preco)}): nenhuma venda foi feita porque "
            f"{quem} como lastro de uma CALL coberta aberta — recompre a call para liberar. "
            f"Nada foi debitado do teto diário de operações. Este aviso aparece uma vez por dia.")


def _texto_marco_nao_validado(t, marco) -> str:
    return (f"{t}: o {marco} foi salvo sem conferir com a cotação e ainda não foi confirmado; "
            f"nenhuma venda simulada foi feita. Revise o {marco} para reativar a proteção automática.")


def _texto_falha_interna(t, marco) -> str:
    return (f"{t}: a venda simulada pelo {marco} não foi feita por uma falha interna do servidor. "
            f"O sistema tenta de novo a cada ciclo.")


def ciclo_a1(conn, escopo, posicoes_efetivas, option_positions, par, ag, app_mode, quotes_data,
             agora, *, server_enabled, silenciar_cotacao=False, tick_em=None,
             tickers_observados=None) -> dict:
    """A1 em `on` (D-01/D-03): decidir -> política do produto -> aplicar -> eventos.
    SÍNCRONA. Devolve {"events", "executed", "marcosBarrados"}. Falha de uma
    decisão não derruba as outras; falha de `decidir_escopo` propaga (o agent
    contém). D-11: `naoExecutado` só com `par["mode"] == "executar"`, com ou sem
    `serverEnabled`."""
    from . import agent  # import local: agent importa executor
    ctx = executor_estado.decidir_escopo(
        conn, escopo, posicoes_efetivas, option_positions, par, quotes_data, agora,
        tick_em=tick_em, tickers_observados=tickers_observados)
    politica = politica_a1(ctx.decisoes, ctx.ordens, par, ag, posicoes_efetivas, agora)
    mode_exec = (par or {}).get("mode") == "executar"
    por_t = {p.get("t"): p for p in (posicoes_efetivas or []) if isinstance(p, dict)}
    events: list = []
    barrados: list = []
    afetados: list = []   # (t, marco, preco) em transacao_alheia/banco_ocupado
    executed = 0
    _medir_abertura(quotes_data, agora)

    def _barra(t):
        if t not in barrados:
            barrados.append(t)

    def _sinal(t, marco, preco):
        texto = _texto_sinal(t, marco, preco)
        if server_enabled:
            events.append({"time": agent._now_str(), "kind": "warn", "text": texto})
        else:
            # W-c: conta H-01 passa por aqui a cada tick; 1x por (ticker, marco) por dia.
            events.extend(agent._aviso_diario(conn, escopo, "avisoSinalAgente",
                                              f"{marco}:{t}", t, texto))

    def _barrado_politica(motivo, t, marco, preco, pos, fonte):
        # teto_diario | teto_operacao | lastro (D-11: mode executar já garantido).
        if motivo == "lastro":
            for ev in agent._avisar_lastro_travado(
                    conn, escopo, t, _texto_lastro(t, marco, preco, pos), marco):
                ev["naoExecutado"] = agent._marco_nao_executado(marco, "lastro", t, preco, None, fonte)
                events.append(ev)
            return
        limite = (par.get("maxOpsDia") if motivo == "teto_diario" else par.get("maxValorOp"))
        events.append(evento_nao_executado(t, marco, motivo, preco, limite, fonte))

    for d in ctx.decisoes:
        ent = ctx.ordens.get(d.ordem_id)
        if ent is None:
            continue
        ordem, pos, marco = ent
        t = ordem.ticker
        preco_g = _preco_getter(quotes_data, t)
        fonte = _fonte_getter(quotes_data, t)
        try:
            if d.acao is Acao.EXECUTAR:
                exe = d.execucao
                preco = preco_g if preco_g is not None else (
                    float(exe.preco_execucao) if exe is not None else float(ordem.gatilho))
                pol = politica.get(d.ordem_id)
                if pol == "sinalizar":
                    _sinal(t, marco, preco)
                    continue
                if pol in ("teto_diario", "teto_operacao", "lastro"):
                    _barrado_politica(pol, t, marco, preco, pos, fonte)
                    continue
                res = aplicar(conn, escopo, d, ordem, par, agora=agora)
                if res.executada:
                    executed += 1
                    events.append(evento_execucao(ordem, d, res, quotes_data.get(t), marco))
                    continue
                m = res.motivo
                if m in ("ja_executada", "obsoleta"):
                    obslog.log("motor", "decisão sem efeito (já executada ou obsoleta)",
                               level="info", t=t, marco=marco, motivo=m)
                elif m in _MOTIVOS_FALHA_INTERNA:
                    _barra(t)
                    afetados.append((t, marco, preco))
                    obslog.log("motor", "decisão adiada para o próximo ciclo",
                               level="warn" if m == "banco_ocupado" else "error",
                               t=t, marco=marco, motivo=m)
                elif m in ("teto_diario", "teto_operacao", "lastro"):
                    _barrado_politica(m, t, marco, preco, pos, fonte)
                else:
                    obslog.log("motor", "aplicar recusou a decisão", level="warn",
                               t=t, marco=marco, motivo=m)
            elif d.acao is Acao.ENFILEIRAR:
                if not _cruzou(marco, preco_g, ordem.gatilho):
                    continue  # o motor enfileira toda ordem com cotação velha; sem cruzar, nada a dizer
                if silenciar_cotacao:
                    obslog.log("motor", "cotação de cache não vira aviso (tick H-01)", level="info",
                               t=t, marco=marco, regra=d.regra_id)
                    continue
                if d.regra_id == R1_FRESCOR:
                    if d.motivo != "cotacao_atrasada":
                        _barra(t)
                    q = quotes_data.get(t) or {}
                    fr = q.get("frescor") if isinstance(q.get("frescor"), dict) else None
                    from . import frescor as _frescor
                    razao = (_frescor.frase(fr, q.get("source")) if fr and fr.get("ok") is False
                             else "a cotação disponível não está atualizada o bastante para executar")
                    texto = (f"{t} com {marco} atingido (cotação R$ {skill_ref.num_br(preco_g)}), mas "
                             f"{razao}. Nenhuma venda simulada foi feita: o {marco} segue armado e o "
                             f"ciclo tenta de novo com cotação do pregão atual. Este aviso aparece "
                             f"uma vez por dia.")
                    chave_kv, motivo_ne = "avisoCotacaoAtrasada", "cotacao_atrasada"
                elif d.regra_id == R2_GAP:
                    _barra(t)
                    texto = (f"{t} com {marco} atingido (cotação R$ {skill_ref.num_br(preco_g)}), mas "
                             f"não há prova confiável da abertura do pregão. Nenhuma venda simulada "
                             f"foi feita: o {marco} segue armado e o ciclo tenta de novo. Este aviso "
                             f"aparece uma vez por dia.")
                    chave_kv, motivo_ne = "avisoSemAberturaConfiavel", "sem_abertura_confiavel"
                else:
                    obslog.log("motor", "ENFILEIRAR de outra regra com cruzamento", level="info",
                               t=t, marco=marco, regra=d.regra_id, motivo=d.motivo)
                    continue
                for ev in agent._aviso_diario(conn, escopo, chave_kv, f"{marco}:{t}", t, texto):
                    if mode_exec:  # D-11: com ou sem serverEnabled; nunca em sinalizar/Estudo
                        ev["naoExecutado"] = agent._marco_nao_executado(
                            marco, motivo_ne, t, preco_g, None, fonte)
                    events.append(ev)
            elif d.acao is Acao.REJEITAR:
                obslog.log("motor", "decisão REJEITAR", level="warn", t=t, marco=marco,
                           regra=d.regra_id, motivo=d.motivo)
        except Exception as e:  # noqa: BLE001 - uma decisão não derruba as outras
            _barra(t)
            obslog.log("motor", "decisão falhou; contida", level="error", t=t, marco=marco,
                       erro=repr(e))

    # bloqueios (marca D-13, lastro, dado corrompido)
    for b in ctx.bloqueios:
        try:
            t, marco, motivo = b.get("t"), b.get("marco"), b.get("motivo")
            if not isinstance(t, str) or marco not in ("stop", "alvo"):
                continue
            preco_g = _preco_getter(quotes_data, t)
            preco = preco_g if preco_g is not None else b.get("preco_gatilho")
            fonte = _fonte_getter(quotes_data, t)
            if motivo in ("lado_errado_ao_salvar", "nao_validado_aguardando"):
                for ev in agent._aviso_diario(conn, escopo, "avisoMarcoNaoValidado",
                                              f"{marco}:{t}", t, _texto_marco_nao_validado(t, marco)):
                    if motivo == "lado_errado_ao_salvar" and mode_exec:
                        ev["naoExecutado"] = agent._marco_nao_executado(
                            marco, "lado_errado_ao_salvar", t, preco, None, fonte)
                    events.append(ev)
            elif motivo == "dado_corrompido":
                events.extend(agent._aviso_diario(
                    conn, escopo, "avisoDadoCorrompido", f"{marco}:{t}", t,
                    f"{t}: os dados do {marco} estão ilegíveis; nenhuma venda simulada foi feita "
                    f"por ele. Revise a posição."))
            elif motivo == "lastro":
                if not _cruzou(marco, preco_g, b.get("preco_gatilho")):
                    continue
                if not mode_exec:
                    _sinal(t, marco, preco_g)
                    continue
                _barrado_politica("lastro", t, marco, preco_g, por_t.get(t), fonte)
        except Exception as e:  # noqa: BLE001
            obslog.log("motor", "bloqueio falhou; contido", level="error", erro=repr(e))

    # W-f: falha interna repetida (transacao_alheia/banco_ocupado) por escopo
    k = _chave_escopo(escopo)
    if afetados:
        n = _FALHAS_INTERNAS.get(k, 0) + 1
        _FALHAS_INTERNAS[k] = n
        if n > _LIMITE_FALHAS:
            obslog.log("agent", "motor falha interna repetida", level="error",
                       escopo=k, ticks=n)
            if mode_exec:  # D-11 / T-53-09-08
                for t, marco, preco in afetados:
                    for ev in agent._aviso_diario(conn, escopo, "avisoFalhaInterna",
                                                  f"{marco}:{t}", t, _texto_falha_interna(t, marco)):
                        ev["naoExecutado"] = agent._marco_nao_executado(
                            marco, "falha_interna", t, preco, None, None)
                        events.append(ev)
    else:
        _FALHAS_INTERNAS.pop(k, None)

    return {"events": events, "executed": executed, "marcosBarrados": barrados}


def sombra(conn, escopo, posicoes_efetivas, option_positions, par, ag, quotes_data, agora,
           legado, *, conta_sem_server_enabled=False, tick_em=None,
           tickers_observados=None) -> None:
    """D-01/D-02: roda o motor com chaves vazias e sem persistir marcas, aplica a
    MESMA política do `on` e compara com o desfecho do legado; só grava em
    `execucoes_sombra` (e o marcador global do piso, fora da carteira). Try total:
    nunca propaga."""
    try:
        ctx = executor_estado.decidir_escopo(
            conn, escopo, posicoes_efetivas, option_positions, par, quotes_data, agora,
            chaves=frozenset(), persistir_marcas=False, tick_em=tick_em,
            tickers_observados=tickers_observados)
        politica = politica_a1(ctx.decisoes, ctx.ordens, par, ag, posicoes_efetivas, agora)
        ordens = {oid: {"t": o.ticker, "marco": marco, "gatilho": o.gatilho}
                  for oid, (o, _pos, marco) in ctx.ordens.items()}
        try:
            marcas = _marcas_do_snapshot(posicoes_efetivas)
        except Exception as e:  # noqa: BLE001
            obslog.log("motor", "marcas da sombra falharam", level="warn", erro=repr(e))
            marcas = None
        linhas = motor_sombra.comparar(
            ctx.decisoes, ordens, ctx.bloqueios, legado or {},
            conta_sem_server_enabled=conta_sem_server_enabled, agora=agora,
            politica=politica, marcas=marcas)
        motor_sombra.registrar(conn, escopo, linhas, agora)
        _medir_abertura(quotes_data, agora)
    except Exception as e:  # noqa: BLE001 - T-53-09-04
        obslog.log("motor", "sombra falhou; legado segue", level="warn", erro=repr(e))


def sombra_somente(conn, escopo, agora, *, tick_em=None) -> None:
    """Sombra para conta H-01 (sem serverEnabled; 53-10). SÍNCRONA e cache-only
    (D-08): cotação só de `candle_provider.peek_quote`; ticker sem cache não é
    comparado, mas é observado. Nunca grava carteira."""
    try:
        from . import agent, candle_provider  # import local: sem ciclo
        positions = store.get(conn, "positions", user_id=escopo) or []
        ag = store.get(conn, "agent", user_id=escopo) or {}
        cfg = store.get(conn, "config", user_id=escopo) or {}
        app_mode = cfg.get("appMode") if isinstance(cfg, dict) else None
        opcoes = store.get(conn, "optionPositions", user_id=escopo) or []
        par = agent.agent_params(ag, app_mode=app_mode)
        tickers = [p["t"] for p in positions if isinstance(p, dict) and p.get("t")]
        quotes: dict = {}
        for t in tickers:
            q = candle_provider.peek_quote(t)
            if isinstance(q, dict):
                quotes[t] = q
        efetivas = [agent._pos_efetiva(p)[0] for p in positions if isinstance(p, dict)]
        sombra(conn, escopo, efetivas, opcoes, par, ag, quotes, agora, {},
               conta_sem_server_enabled=True, tick_em=tick_em, tickers_observados=tickers)
    except Exception as e:  # noqa: BLE001
        obslog.log("motor", "sombra_somente falhou", level="warn", erro=repr(e))
