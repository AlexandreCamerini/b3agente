"""Auditoria 2026-12-16, achado 2 — TTL do cache brapi do AGENTE.

O TTL do agente não triplica em `degradado("spot")` (o x3 das telas somava ao
atraso nominal da fonte e estourava o limite de frescor de 1200 s). O achado 1
(brapi velha desce ao Yahoo) já está na main (`test_frescor_getter.py`).
"""
import asyncio
from datetime import datetime

import pytest

from app import brapi, brapi_budget, frescor, pregao, yahoo
from app import candle_provider as cp

AGORA = datetime(2026, 12, 16, 11, 30, tzinfo=pregao.BRT)
AGORA_EPOCH = int(AGORA.timestamp())
ONTEM_EPOCH = AGORA_EPOCH - 86400


@pytest.fixture(autouse=True)
def _ambiente(monkeypatch):
    # conftest desliga o backup; aqui volta ao default de produção.
    monkeypatch.delenv("B3_AGENT_FALLBACK_YAHOO", raising=False)
    monkeypatch.setenv("BRAPI_TOKEN", "tok-teste")
    monkeypatch.setattr(frescor, "agora_brt", lambda: AGORA)
    monkeypatch.setattr(pregao, "in_market_hours", lambda now=None: True)
    monkeypatch.setattr(brapi_budget, "reservar", lambda fatia, n=1, now=None: True)
    brapi.reset_quote_cache()
    yield
    brapi.reset_quote_cache()


def _brapi(monkeypatch, as_of, price=10.0):
    chamadas = []

    async def fake_fetch(symbol, params):
        chamadas.append(symbol)
        r = {"symbol": symbol, "regularMarketPrice": price,
             "regularMarketPreviousClose": price - 0.1, "currency": "BRL"}
        if as_of is not None:
            r["regularMarketTime"] = as_of
        return {"results": [r]}
    monkeypatch.setattr(brapi, "_fetch_json", fake_fetch)
    return chamadas


def _yahoo(monkeypatch, as_of, price=11.0, falha=False):
    chamadas = []

    async def fake_get_quotes(ts):
        chamadas.append(list(ts))
        if falha:
            raise yahoo.QuoteUnavailable("Yahoo HTTP 429")
        return {t: {"t": t, "price": price, "change": 0.0, "previousClose": price - 0.1,
                    "currency": "BRL", "asOf": as_of} for t in ts}
    monkeypatch.setattr(yahoo, "get_quotes", fake_get_quotes)
    return chamadas


def _roda(tickers=("PETR4",)):
    return asyncio.run(cp.get_quotes_exclusive(list(tickers), source="brapi"))


# ---------------------------------------------------------------- achado 1

# ---------------------------------------------------------------- achado 2
def test_ttl_do_agente_nao_triplica_em_degradado(monkeypatch):
    monkeypatch.setattr(brapi_budget, "spot_intervalo_s", lambda: 300)
    monkeypatch.setattr(brapi_budget, "degradado", lambda fatia, now=None: True)
    assert cp._spot_ttl() == 900              # telas: soft stop continua alongando
    assert cp._agent_spot_ttl() == 300        # agente: teto fixo


def test_ttl_do_agente_respeita_teto_mesmo_com_intervalo_maior(monkeypatch):
    monkeypatch.setattr(brapi_budget, "spot_intervalo_s", lambda: 900)
    monkeypatch.setattr(brapi_budget, "degradado", lambda fatia, now=None: False)
    assert cp._agent_spot_ttl() == cp.AGENT_SPOT_TTL_MAX_S == 300.0


def test_ttl_do_agente_menor_que_teto_e_preservado(monkeypatch):
    monkeypatch.setattr(brapi_budget, "spot_intervalo_s", lambda: 60)
    assert cp._agent_spot_ttl() == 60


def test_cache_de_400s_em_degradado_refaz_fetch_no_agente(monkeypatch):
    """Comportamento: cache com 400 s não é servido ao agente em degradado
    (antes, TTL 900 s o serviria e a idade somaria ao atraso da fonte)."""
    monkeypatch.setattr(brapi_budget, "spot_intervalo_s", lambda: 300)
    monkeypatch.setattr(brapi_budget, "degradado", lambda fatia, now=None: True)
    chamadas = _brapi(monkeypatch, AGORA_EPOCH - 600)
    import time
    brapi._quote_cache["PETR4"] = (time.time() - 400, {
        "price": 9.0, "asOf": AGORA_EPOCH - 1000, "currency": "BRL"})
    q = _roda()["PETR4"]
    assert chamadas == ["PETR4"]              # refez o fetch
    assert q["price"] == 10.0
