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

from . import db, obslog, skill_ref, store
from boris_engine.tipos import BRT, R6_PERNA, Acao, Lado, TipoOrdem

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
                    elif isinstance(pos.get("marcoNaoValidado"), dict) \
                            and marco in pos.get("marcoNaoValidado"):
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
                            positions, cash, history, pnl, entrada = store.venda_nucleo(
                                positions, cash, history, ordem.ticker, preco, qtd, marco,
                                "automatico", extra={"regra_id": exe.regra_id,
                                                     "execucao_id": exec_id})
                            db.kv_set(conn, "positions", positions, user_id=escopo, commit=False)
                            db.kv_set(conn, "cash", cash, user_id=escopo, commit=False)
                            db.kv_set(conn, "history", history, user_id=escopo, commit=False)
                            db.kv_set(conn, "agent", {**ag, "opsToday": ops_hoje + 1, "opsDate": hoje},
                                      user_id=escopo, commit=False)
                            resultado = (pnl, entrada, exec_id)
    except sqlite3.IntegrityError:
        # UNIQUE(user_id, chave): corrida entre a checagem e o INSERT; a transação já voltou.
        saida, resultado = "ja_executada", None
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
