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
