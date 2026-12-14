"""Fase 53 plano 02: insumos de cotação do motor sem custo de orçamento.

D-08: open/high/low aditivos nos mapeadores, zero requisição nova.
D-07/D-13: peek_quote/peek_referencia só de cache, nunca rede.
"""
import re
from pathlib import Path

from tests.fonte_python import sem_comentarios

APP = Path(__file__).parent.parent / "app"
_RE_URL = re.compile(r'"((?:https?://|/v[0-9])[^"]*)"')


def _src(nome):
    return sem_comentarios((APP / nome).read_text())


# 2026-12-12 baseline antes da Fase 53 (revisão 1): medido na HEAD f2ed32da.
def test_d08_nenhum_endpoint_novo():
    b = _src("brapi.py")
    assert b.count("httpx.AsyncClient(") == 1
    assert b.count("client.get(") == 1
    assert set(_RE_URL.findall(b)) == {"https://brapi.dev/api/quote/"}
    y = _src("yahoo.py")
    assert y.count("httpx.AsyncClient(") == 3
    assert y.count("client.get(") == 3
    assert y.count("_yfetch(client") == 4
    assert set(_RE_URL.findall(y)) == {
        "/v7/finance/quote", "/v8/finance/chart/", "https://fc.yahoo.com/",
        "https://finance.yahoo.com/", "https://query1.finance.yahoo.com",
        "https://query1.finance.yahoo.com/v1/test/getcrumb",
        "https://query2.finance.yahoo.com"}


# ---------------------------------------------------------------------------
# Task 1: retenção aditiva open/high/low
# ---------------------------------------------------------------------------
import json  # noqa: E402

import pytest  # noqa: E402

from app import brapi, yahoo  # noqa: E402

_FIX = Path(__file__).parent / "engine" / "fixtures" / "quotes_raw"


def test_brapi_map_quote_fixture_open_high_low():
    r = json.loads((_FIX / "brapi_MGLU3_pos_fechamento_2026-12-11.json").read_text())["results"][0]
    q = brapi._map_quote(r)
    assert (q["open"], q["high"], q["low"]) == (8.71, 8.86, 8.37)
    assert q["price"] == 8.63 and q["previousClose"] == 8.5 and q["asOf"] == 1797022800


@pytest.mark.parametrize("ruim", [None, 0, -1.0, float("nan"), float("inf"), "8.7", True])
def test_mapeadores_saneiam_open_high_low(ruim):
    campos = {"regularMarketOpen": ruim, "regularMarketDayHigh": ruim, "regularMarketDayLow": ruim}
    q = brapi._map_quote({"symbol": "X4", "regularMarketPrice": 1.0, **campos})
    assert (q["open"], q["high"], q["low"]) == (None, None, None)
    q = yahoo._map_quote_row({"symbol": "X4.SA", "regularMarketPrice": 1.0, **campos})
    assert (q["open"], q["high"], q["low"]) == (None, None, None)


def test_mapeadores_payload_sem_campos_da_none():
    assert brapi._map_quote({"symbol": "X4", "regularMarketPrice": 1.0})["open"] is None
    assert yahoo._map_quote_row({"symbol": "X4.SA", "regularMarketPrice": 1.0})["low"] is None


def test_yahoo_chart_high_low_sem_open(monkeypatch):
    import asyncio
    chart = json.loads((_FIX / "yahoo_chart_MGLU3_pos_fechamento_2026-12-11.json").read_text())

    async def fake(client, path, params, retries=3):
        return chart
    monkeypatch.setattr(yahoo, "_yfetch", fake)
    q = asyncio.run(yahoo._quote_chart(None, "MGLU3"))
    assert (q["open"], q["high"], q["low"]) == (None, 8.86, 8.37)


def test_yahoo_row_v7_sintetica_retem_tres():
    q = yahoo._map_quote_row({"symbol": "PETR4.SA", "regularMarketPrice": 10.0,
                              "regularMarketOpen": 9.9, "regularMarketDayHigh": 10.2,
                              "regularMarketDayLow": 9.8})
    assert (q["open"], q["high"], q["low"]) == (9.9, 10.2, 9.8)


# ---------------------------------------------------------------------------
# Task 2: peek_quote / peek_referencia cache-only
# ---------------------------------------------------------------------------
import inspect  # noqa: E402
import time  # noqa: E402
from datetime import datetime  # noqa: E402

import httpx  # noqa: E402

from app import brapi_budget, candle_cache, frescor, pregao  # noqa: E402
from app import candle_provider as cp  # noqa: E402

_AGORA = datetime(2026, 12, 11, 14, 0, tzinfo=pregao.BRT)
_EP = int(_AGORA.timestamp())


@pytest.fixture
def caches(monkeypatch):
    monkeypatch.setattr(brapi, "_quote_cache", {})
    monkeypatch.setattr(yahoo, "_quote_cache", {})
    monkeypatch.setattr(frescor, "agora_brt", lambda: _AGORA)
    return brapi._quote_cache, yahoo._quote_cache


def _q(preco, as_of, **kw):
    d = {"t": "MGLU3", "price": preco, "change": 0.0, "asOf": as_of}
    d.update(kw)
    return d


def _poe_brapi(preco, as_of, fetch_ha_s=7200):
    brapi._quote_cache["MGLU3"] = (time.time() - fetch_ha_s, _q(preco, as_of))


def _poe_yahoo(preco, as_of):
    yahoo._quote_cache["MGLU3.SA"] = (time.time(), _q(preco, as_of))


def test_peek_brapi_de_2h_devolve_copia_com_frescor_sem_mutar(caches):
    _poe_brapi(8.63, _EP - 60)
    q = cp.peek_quote("MGLU3")
    assert q["source"] == "brapi" and q["price"] == 8.63
    assert q["frescor"]["ok"] is True
    assert "frescor" not in brapi._quote_cache["MGLU3"][1]
    assert "source" not in brapi._quote_cache["MGLU3"][1]


def test_peek_so_yahoo(caches):
    _poe_yahoo(9.0, _EP - 30)
    q = cp.peek_quote("MGLU3")
    assert q["source"] == "yahoo" and q["price"] == 9.0


def test_peek_vazio_none(caches):
    assert cp.peek_quote("MGLU3") is None


@pytest.mark.parametrize("ab,ay,esperado", [
    (_EP - 7200, _EP - 60, "yahoo"),
    (_EP - 60, _EP - 7200, "brapi"),
    (_EP - 60, _EP - 60, "brapi"),
    (None, _EP - 60, "yahoo"),
    (_EP - 60, None, "brapi"),
    (None, None, "brapi"),
])
def test_peek_escolhe_asof_mais_recente(caches, ab, ay, esperado):
    _poe_brapi(8.0, ab)
    _poe_yahoo(9.0, ay)
    q = cp.peek_quote("MGLU3")
    assert q["source"] == esperado
    if esperado == "yahoo":
        assert q["frescor"]["ok"] is True


def test_peek_nao_toca_rede_nem_orcamento(caches, monkeypatch):
    def proibido(*a, **k):
        raise AssertionError("rede/orçamento proibidos no peek")

    async def proibido_async(*a, **k):
        raise AssertionError("rede proibida no peek")
    for obj, nome in [(brapi, "get_quote"), (brapi, "get_quotes"), (yahoo, "get_quotes"),
                      (yahoo, "get_quote"), (cp, "_chama"), (cp, "get_quote"), (cp, "get_quotes")]:
        if hasattr(obj, nome):
            monkeypatch.setattr(obj, nome, proibido_async)
    monkeypatch.setattr(httpx.AsyncClient, "get", proibido_async)
    monkeypatch.setattr(httpx.AsyncClient, "send", proibido_async)
    monkeypatch.setattr(brapi_budget, "reservar", proibido, raising=False)
    _poe_brapi(8.63, _EP - 60)
    assert cp.peek_quote("MGLU3")["price"] == 8.63
    assert cp.peek_referencia("MGLU3")["preco"] == 8.63
    assert cp.peek_quote("ZZZZ9") is None
    cp.peek_referencia("ZZZZ9")


def test_peek_nao_sao_corrotinas():
    assert not inspect.iscoroutinefunction(cp.peek_quote)
    assert not inspect.iscoroutinefunction(cp.peek_referencia)
    for fn in (cp.peek_quote, cp.peek_referencia):
        assert "brapi_budget" not in sem_comentarios(inspect.getsource(fn))


def test_referencia_cache_de_qualquer_idade(caches):
    _poe_brapi(8.5, _EP - 3 * 86400, fetch_ha_s=3 * 86400)
    r = cp.peek_referencia("MGLU3")
    assert r["preco"] == 8.5 and r["fonte"] == "brapi" and r["em"]


def test_referencia_cai_no_candle_cache(caches, monkeypatch):
    monkeypatch.setattr(candle_cache, "peek", lambda s, i="1d": [
        {"date": "2026-12-09", "close": 8.1}, {"date": "2026-12-10", "close": 8.5}])
    r = cp.peek_referencia("MGLU3")
    assert r == {"preco": 8.5, "fonte": "candle_cache:1d", "em": "2026-12-10"}


def test_referencia_sem_nada_none(caches, monkeypatch):
    monkeypatch.setattr(candle_cache, "peek", lambda s, i="1d": [])
    assert cp.peek_referencia("MGLU3") is None
    monkeypatch.setattr(candle_cache, "peek", lambda s, i="1d": [{"date": "x", "close": 0}])
    assert cp.peek_referencia("MGLU3") is None
