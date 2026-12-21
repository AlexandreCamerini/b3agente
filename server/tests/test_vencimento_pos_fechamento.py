"""R7 (quick 261211-psj, 2026-12-11): vencimento de opção só após o fechamento,
pelo fechamento diário do ativo-objeto, fail-closed sem o candle.

Incidente: "COMPRA a R$ 0,00" às 10:00 do próprio dia do vencimento (spot =
`underlyingPrice` da cadeia = fechamento da véspera)."""
import asyncio
from datetime import datetime

import pytest

from app import agent, db, store

from .relogio_pregao import fixar_instante
from .test_execucao_fora_pregao import (BRT, SEXTA_VENC, _conn, _getter, _lastreada, _legado,
                                        _payload, _seed, _snap)


# ---- 1/2: funções puras -----------------------------------------------------
@pytest.mark.parametrize("quando,esperado", [
    (datetime(2026, 10, 16, 10, 0, tzinfo=BRT), False),
    (datetime(2026, 10, 16, 16, 54, tzinfo=BRT), False),
    # Revisão adversarial 2026-12-11: 16:55 e 17:20 liquidavam; o candle do dia segue em
    # formação até o after-market (AFTER_FIM 18:00), então agora só liquida >= 18:00.
    (datetime(2026, 10, 16, 16, 55, tzinfo=BRT), False),
    (datetime(2026, 10, 16, 17, 20, tzinfo=BRT), False),
    (datetime(2026, 10, 16, 17, 59, tzinfo=BRT), False),
    (datetime(2026, 10, 16, 18, 0, tzinfo=BRT), True),
    (datetime(2026, 10, 17, 14, 0, tzinfo=BRT), True),    # sábado
    (datetime(2026, 10, 15, 14, 0, tzinfo=BRT), False),   # quinta
])
def test_vencimento_liquidavel(quando, esperado):
    assert agent.vencimento_liquidavel(SEXTA_VENC, quando) is esperado


def test_fechamento_do_dia():
    cs = [{"date": "2026-10-15", "close": 40.0}, {"date": "2026-10-16", "close": 41.5},
          {"date": "2026-10-19", "close": 0}, {"date": "2026-10-20", "close": None}]
    assert agent.fechamento_do_dia(cs, "2026-10-16") == 41.5
    assert agent.fechamento_do_dia(cs, "2026-10-17") is None
    assert agent.fechamento_do_dia(cs, "2026-10-19") is None
    assert agent.fechamento_do_dia(cs, "2026-10-20") is None
    assert agent.fechamento_do_dia(None, "2026-10-16") is None


def _run(c, g, snap, prices=None):
    return asyncio.run(agent.run_cycle_for(
        c, "u1", _q(prices or {}), option_quotes_getter=g, snapshot_getter=snap))


def _q(prices):
    async def getter(tickers):
        return {t: {"price": prices.get(t)} for t in tickers}
    return getter


# ---- 3: o incidente ---------------------------------------------------------
def test_dia_do_vencimento_dentro_do_pregao_nao_liquida_lastreada(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 10, 30, tzinfo=BRT))
    c = _conn()
    _lastreada(c)
    g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRG380", 3.0, 41.0)}, [])
    r = _run(c, g, _snap(41.0))
    assert r["executed"] == 0
    assert len(store.get(c, "optionPositions", user_id="u1")) == 1
    pos = next(p for p in store.get(c, "positions", user_id="u1") if p["t"] == "PETR4")
    assert pos["qtyTravada"] == 200


# ---- 4: legado no dia do vencimento segue stop/alvo de prêmio ---------------
def test_legado_no_dia_do_vencimento_vende_pelo_stop_de_premio(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 10, 30, tzinfo=BRT))
    c = _conn()
    _seed(c, opts=[_legado(stop=2.0)])
    g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRH380", 1.5, 41.0)}, [])
    r = _run(c, g, _snap(41.0))
    assert r["executed"] == 1
    h = store.get(c, "history", user_id="u1")[0]
    assert h["motivo"] == "stop"


# ---- 5: fora do pregão, referência é o candle -------------------------------
def test_17h_usa_o_candle_e_nao_o_spot_da_cadeia(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 18, 5, tzinfo=BRT))  # revisão 2026-12-11: corte AFTER_FIM 18:00 (era 17:00)
    c = _conn()
    _lastreada(c)
    liquidadas = []
    original = store.liquidar_lastreada_vencida

    def espiao(conn, id_, spot, **kw):
        liquidadas.append((id_, spot))
        return original(conn, id_, spot, **kw)
    monkeypatch.setattr(store, "liquidar_lastreada_vencida", espiao)
    g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRG380", 3.0, 99.0)}, [])
    r = _run(c, g, _snap(41.0))
    assert liquidadas == [("PETRG380", 41.0)]
    ev = next(e for e in r["events"] if e.get("tag") == "protecao-opcao")
    assert ev["referencia"] == {"tipo": "fechamento_diario", "data": SEXTA_VENC, "preco": 41.0}


# ---- 6: pregão seguinte -----------------------------------------------------
def test_segunda_10h05_liquida_pelo_candle_de_sexta(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 19, 10, 5, tzinfo=BRT))
    c = _conn()
    _lastreada(c)
    liquidadas = []
    original = store.liquidar_lastreada_vencida
    monkeypatch.setattr(store, "liquidar_lastreada_vencida",
                        lambda conn, i, sp, **kw: liquidadas.append(sp) or original(conn, i, sp, **kw))
    g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRG380", 3.0, 55.0)}, [])
    _run(c, g, _snap(41.0))
    assert liquidadas == [41.0]


# ---- 7: fail-closed ---------------------------------------------------------
async def _getter_que_levanta(u):
    raise RuntimeError("fonte fora")


@pytest.mark.parametrize("snap", [None, _snap(41.0, "2026-10-15"), _getter_que_levanta],
                         ids=["sem-getter", "sem-candle-do-dia", "getter-levanta"])
def test_sem_candle_do_vencimento_nao_liquida_e_avisa_uma_vez(monkeypatch, snap):
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 18, 5, tzinfo=BRT))  # revisão 2026-12-11: corte AFTER_FIM 18:00 (era 17:00)
    c = _conn()
    _lastreada(c)
    g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRG380", 3.0, 41.0)}, [])
    r1 = _run(c, g, snap)
    r2 = _run(c, g, snap)
    assert r1["executed"] == 0 and r2["executed"] == 0
    assert len(store.get(c, "optionPositions", user_id="u1")) == 1
    avisos = [e for e in r1["events"] + r2["events"] if "ainda não está disponível" in e.get("text", "")]
    assert len(avisos) == 1 and "None" not in avisos[0]["text"] and "16/10" in avisos[0]["text"]


# ---- 8: ADR-004 (revisto em 2026-12-21: opções vencidas não liquidadas) -----
# REVERSÃO DELIBERADA do guardião `test_provedor_degradado_nao_liquida_mesmo_com_candle`.
# A cadeia de um vencimento que já passou não existe nos provedores (mydata: "Vencimento X
# não está disponível"; sem cota idem), então exigir `providerStatus == "ok"` descartava a
# vencida em silêncio. O preço do intrínseco é só o fechamento diário (R7); o fail-closed
# agora é o candle (teste 7). Cadeia degradada segue bloqueando stop/alvo (teste 8c).
@pytest.mark.parametrize("payload", ["degraded", None], ids=["degradado", "sem-payload"])
def test_provedor_degradado_liquida_vencida_pelo_candle(monkeypatch, payload):
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 18, 5, tzinfo=BRT))
    c = _conn()
    _lastreada(c)
    p = None
    if payload:
        p = _payload("PETR4", SEXTA_VENC, "PETRG380", 3.0, 41.0)
        p["providerStatus"] = payload
    r = _run(c, _getter({("PETR4", SEXTA_VENC): p}, []), _snap(41.0))
    assert r["executed"] == 1 and store.get(c, "optionPositions", user_id="u1") == []


def test_provedor_degradado_liquida_vencida_legada_pelo_candle(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 19, 10, 5, tzinfo=BRT))
    c = _conn()
    _seed(c, opts=[_legado()])
    p = _payload("PETR4", SEXTA_VENC, "PETRH380", 3.0, 99.0)
    p["providerStatus"] = "degraded"
    r = _run(c, _getter({("PETR4", SEXTA_VENC): p}, []), _snap(41.0))
    assert r["executed"] == 1
    h = store.get(c, "history", user_id="u1")[0]
    assert h["motivo"] == "vencimento" and h["price"] == 3.0   # intrínseco 41-38, não a cadeia


def test_provedor_degradado_vencida_sem_candle_segue_fail_closed(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 18, 5, tzinfo=BRT))
    c = _conn()
    _lastreada(c)
    r = _run(c, _getter({("PETR4", SEXTA_VENC): None}, []), _snap(41.0, "2026-10-15"))
    assert r["executed"] == 0 and len(store.get(c, "optionPositions", user_id="u1")) == 1


def test_8c_provedor_degradado_antes_do_corte_nao_avalia_stop(monkeypatch):
    """ADR-004 preservado para o que NÃO é liquidação: dia do vencimento, 10:30, cadeia
    degradada → stop de prêmio não é avaliado (mesmo com prêmio abaixo do stop)."""
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 10, 30, tzinfo=BRT))
    c = _conn()
    _seed(c, opts=[_legado(stop=2.0)])
    p = _payload("PETR4", SEXTA_VENC, "PETRH380", 1.5, 41.0)
    p["providerStatus"] = "degraded"
    r = _run(c, _getter({("PETR4", SEXTA_VENC): p}, []), _snap(41.0))
    assert r["executed"] == 0 and len(store.get(c, "optionPositions", user_id="u1")) == 1


# ---- 9: teto (D-11 do plano NÃO aplicado: decisão pendente do Alex) ---------
def test_vencimento_segue_consumindo_o_teto_como_antes(monkeypatch):
    """261211-psj: o plano propunha tirar o vencimento do `maxOpsDia`; ficou
    MANTIDO (o D2 de plano-operador-entrada-e-modos.md fala em 'MESMO maxOpsDia'
    e a ordem era não mudar decisão de produto). Este teste trava o status quo e
    deve ser invertido se o Alex decidir remover."""
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 18, 5, tzinfo=BRT))  # revisão 2026-12-11: corte AFTER_FIM 18:00 (era 17:00)
    c = _conn()
    _lastreada(c)
    antes = agent._ops_today(db.kv_get(c, "agent", {}, user_id="u1"))
    g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRG380", 3.0, 41.0)}, [])
    r = _run(c, g, _snap(41.0))
    assert r["executed"] == 1
    assert agent._ops_today(db.kv_get(c, "agent", {}, user_id="u1")) == antes + 1


# ---- 10: custo --------------------------------------------------------------
def test_duas_opcoes_do_mesmo_ativo_um_snapshot(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 18, 5, tzinfo=BRT))  # revisão 2026-12-11: corte AFTER_FIM 18:00 (era 17:00)
    c = _conn()
    _seed(c, opts=[_legado("PETRH380"), _legado("PETRH390")])
    chamadas = []
    p = _payload("PETR4", SEXTA_VENC, "PETRH380", 3.0, 41.0)
    p["calls"].append({"contractSymbol": "PETRH390", "optionType": "call", "strike": 39.0, "lastPrice": 2.0})

    async def snap(u):
        chamadas.append(u)
        return {"candles": [{"date": SEXTA_VENC, "close": 41.0}]}
    r = _run(c, _getter({("PETR4", SEXTA_VENC): p}, []), snap)
    assert r["executed"] == 2 and chamadas == ["PETR4"]
