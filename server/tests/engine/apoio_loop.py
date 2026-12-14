"""Harness de replay pelo LOOP REAL (Fase 53-11): `agent.run_cycle_for` com o motor e o
executor de estado reais, banco temporario, relogio fixado e getter sintetico.

Nao tem prefixo `test_`: nao e coletado. Importado por nome, nunca `import *`
(para nao arrastar as fixtures autouse dos modulos de origem).

Reaproveita os moldes ja provados em 53-09/53-10 (`conn_real`, `pos_real`,
`getter_real` de test_motor_ciclo_on.py) e acrescenta so o que o replay precisa:
`rodar_tick` (emula o laco: `registrar_tick` + ciclo + `motorUltimoTick`),
`getter_de_ticks` (com e sem a chave `frescor`), `reiniciar_processo` e a
conversao das linhas de `execucoes` para o contrato de `checar_faixa`.
"""
from __future__ import annotations

import asyncio
from collections import namedtuple
from datetime import datetime, timedelta

from app import (agent, candle_cache, db, despertador, executor_estado, frescor, obslog,
                 yahoo)
from app.calendario_pregao import CalendarioPregao
from boris_engine.tipos import BRT

from ..relogio_pregao import fixar_instante
from ..test_motor_ciclo_on import conn_real, getter_real, kv, pos_real  # noqa: F401

CAL = CalendarioPregao()
VESPERA_18 = "2026-12-10T18:00:00-03:00"
VESPERA_17 = "2026-12-10T17:00:00-03:00"

ExecucaoLinha = namedtuple("ExecucaoLinha", "hora_execucao preco_execucao regra_id motivo_hora_gatilho "
                                            "hora_gatilho")


def D(h, m, s=0, dia=11, mes=12):
    return datetime(2026, mes, dia, h, m, s, tzinfo=BRT)


# --------------------------------------------------------------- ambiente
def preparar_ambiente(monkeypatch):
    """Zera estado de processo e corta rede/hooks diarios (molde de `_limpo` do 53-10)."""
    zerar_processo()
    monkeypatch.setattr(agent, "kill_switch_on", lambda: False)

    async def _sem_rede(*a, **k):
        raise RuntimeError("sem rede no teste")
    monkeypatch.setattr(yahoo, "_yfetch", _sem_rede)


def zerar_processo():
    despertador.limpar()
    despertador.desregistrar()
    candle_cache.reset()
    executor_estado.reiniciar_estado_tick()
    obslog.reset()
    agent.LAST_USER_RUN.clear()
    agent._CYCLE_BUSY.clear()


def reiniciar_processo():
    """Simula restart: estado de PROCESSO zerado; o kv (marcador do piso, marcas) fica."""
    executor_estado.reiniciar_estado_tick()
    agent.LAST_USER_RUN.clear()


# --------------------------------------------------------------- getter
def cotacao_de_tick(t, instante, *, price, as_of, open=None, low=None, high=None,
                    sem_frescor=False, source="brapi"):
    ep = int(as_of.timestamp())
    q = {"t": t, "price": price, "source": source, "asOf": ep}
    if open is not None:
        q.update({"open": open, "low": low, "high": high})
    if not sem_frescor:
        q["frescor"] = frescor.avaliar(ep, instante)
    return q


def getter_de_ticks(instante, ticks, *, sem_frescor=False):
    """`ticks`: {ticker: dict(price, as_of[, open, low, high])} -> getter assincrono que
    devolve, por chamada, o dict no formato do provedor. `sem_frescor=True` omite a
    chave `frescor` (comportamento pre-quick 0.5)."""
    async def g(tickers):
        out = {}
        for t in tickers:
            if t in ticks:
                out[t] = cotacao_de_tick(t, instante, sem_frescor=sem_frescor, **ticks[t])
        return out
    return g


# --------------------------------------------------------------- tick do laco
def semear_ultimo_tick(c, instante):
    db.kv_set(c, "motorUltimoTick", {"ts": instante.timestamp()}, user_id=None)


def rodar_tick(c, instante, getter, monkeypatch, *, escopo="u1", registrar=True, avaliar=True,
               somente_protecao=False, modo="on", gravar_ultimo=True):
    """Um tick do laco no `instante`. `registrar`: emula o laco (`registrar_tick` -> `tick_em`);
    sem isso a chamada e fora do laco (`tick_em=None`). `avaliar=False` so registra o tick: o
    escopo NAO e avaliado e os tickers NAO ficam observados (leitura (A)). Ao fim grava
    `motorUltimoTick` = instante (emula o scheduler, D-12)."""
    if modo is None:
        monkeypatch.delenv("B3_MOTOR_EXECUTOR", raising=False)
    else:
        monkeypatch.setenv("B3_MOTOR_EXECUTOR", modo)
    fixar_instante(monkeypatch, instante)
    monkeypatch.setattr(agent.time, "time", lambda: instante.timestamp())
    agent.LAST_USER_RUN.clear()
    tick = executor_estado.registrar_tick(instante, CAL) if (registrar and modo in ("on", "sombra")) else None
    resultado = None
    if avaliar:
        resultado = asyncio.run(agent.run_cycle_for(c, escopo, getter, somente_protecao=somente_protecao,
                                                    tick_em=tick))
    if gravar_ultimo:
        semear_ultimo_tick(c, instante)
    return resultado


# --------------------------------------------------------------- leitura
def execucoes_como_objetos(c, escopo=None):
    """Linhas de `execucoes` -> namedtuple(hora_execucao aware, preco_execucao, ...) para
    `apoio_fixtures.checar_faixa`."""
    sql = ("SELECT hora_execucao, preco_execucao, regra_id, motivo_hora_gatilho, hora_gatilho "
           "FROM execucoes")
    args = ()
    if escopo:
        sql += " WHERE user_id = ?"
        args = (escopo,)
    out = []
    for h, p, r, m, hg in c.execute(sql + " ORDER BY id", args).fetchall():
        dt = datetime.fromisoformat(h)
        dt = dt.astimezone(BRT) if dt.tzinfo else dt.replace(tzinfo=BRT)
        out.append(ExecucaoLinha(dt, float(p), r, m, hg))
    return out


def n_execucoes(c, escopo=None):
    if escopo:
        return c.execute("SELECT COUNT(*) FROM execucoes WHERE user_id = ?", (escopo,)).fetchone()[0]
    return c.execute("SELECT COUNT(*) FROM execucoes").fetchone()[0]


def n_vendas_history(c, uid="u1"):
    """VENDA de acao no history (exclui as de opcao, que trazem `kind: opcao`)."""
    return len([h for h in (db.kv_get(c, "history", [], user_id=uid) or [])
                if h.get("type") == "VENDA" and h.get("kind") != "opcao"])


def aware(hora_iso):
    return datetime.fromisoformat(hora_iso) if hora_iso else None


# --------------------------------------------------------------- contraste do motor puro
def decidir_puro(ticker, qtd, gatilho, criada_em, q, agora, ultimo_tick_em=None, *, marco="stop"):
    """`boris_engine.decidir` puro sobre UMA ordem de venda, com a Cotacao montada pelo MESMO
    `motor_insumos.cotacao_do_getter` do ciclo (mesmo dict, mesmo carimbo). Devolve a lista de
    Decisao. `criada_em` e o carimbo que o chamador quer provar (gravado ou efetivo)."""
    from app import motor_insumos
    from boris_engine import CalendarioB3, EstadoMotor, Lado, Ordem, TipoOrdem
    from boris_engine.decidir import decidir
    cot = motor_insumos.cotacao_do_getter(ticker, q, agora, CAL)
    ordem = Ordem(id=f"puro:{ticker}", tipo=TipoOrdem.STOP_LOSS if marco == "stop" else TipoOrdem.ALVO,
                  lado=Lado.VENDA, ticker=ticker, qtd=qtd, gatilho=gatilho, criada_em=criada_em)
    est = EstadoMotor(ordens=(ordem,), ultimo_tick_em=ultimo_tick_em)
    return decidir(est, {ticker: cot}, agora, CalendarioB3())


def dict_do_tick(instante, **spec):
    """Dict do getter para um ticker (para `decidir_puro`), igual ao que `getter_de_ticks` entrega."""
    return cotacao_de_tick("X", instante, **spec)


# --------------------------------------------------------------- espiao do decidir_escopo
def espiar_decisoes(monkeypatch):
    """Espiao que DELEGA em `executor_estado.decidir_escopo` e guarda cada ContextoDecisao
    (nao altera o resultado; e o unico monkeypatch permitido no caminho do motor)."""
    guardados = []
    original = executor_estado.decidir_escopo

    def espiao(*a, **k):
        ctx = original(*a, **k)
        guardados.append(ctx)
        return ctx
    monkeypatch.setattr(executor_estado, "decidir_escopo", espiao)
    return guardados


def decisoes_de(ctxs, ticker=None):
    """Todas as Decisao dos contextos guardados (opcionalmente so de um ticker pelo ordem_id)."""
    out = []
    for ctx in ctxs:
        for d in ctx.decisoes:
            if ticker is None or f":{ticker}:" in d.ordem_id:
                out.append(d)
    return out
