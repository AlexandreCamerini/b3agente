"""R1 (quick 261211-psj, 2026-12-11): carimbo retido pelos mapeadores e
`frescor` em TODA cotação do getter do ciclo."""
import asyncio
import json
from datetime import datetime
from pathlib import Path

import pytest

from app import brapi, frescor, pregao, yahoo
from app import brapi_budget as bb
from app import candle_provider as cp

FIX = Path(__file__).parent / "engine" / "fixtures" / "quotes_raw"
BRT = pregao.BRT


def _fx(nome):
    return json.loads((FIX / nome).read_text())


def test_brapi_map_quote_retem_carimbo_e_chaves_antigas():
    r = _fx("brapi_MGLU3_pos_fechamento_2026-12-11.json")["results"][0]
    q = brapi._map_quote(r)
    assert q["asOf"] == 1797022800
    for k in ("t", "name", "price", "change", "previousClose", "currency"):
        assert k in q


def test_yahoo_chart_retem_carimbo(monkeypatch):
    chart = _fx("yahoo_chart_MGLU3_pos_fechamento_2026-12-11.json")

    async def fake(client, path, params, retries=3):
        return chart
    monkeypatch.setattr(yahoo, "_yfetch", fake)
    q = asyncio.run(yahoo._quote_chart(None, "MGLU3"))
    assert q["asOf"] == 1797023149


def test_yahoo_row_retem_carimbo():
    q = yahoo._map_quote_row({"symbol": "PETR4.SA", "regularMarketPrice": 1.0,
                              "regularMarketTime": 1797023149})
    assert q["asOf"] == 1797023149
    assert yahoo._map_quote_row({"symbol": "PETR4.SA", "regularMarketPrice": 1.0})["asOf"] is None


@pytest.fixture
def _brapi_ok(monkeypatch):
    monkeypatch.setenv("BRAPI_TOKEN", "tok-teste")
    brapi.reset_quote_cache()
    monkeypatch.setattr(bb, "pode_gastar", lambda fatia, now=None: True)
    monkeypatch.setattr(bb, "reservar", lambda fatia, n=1, now=None: True, raising=False)
    monkeypatch.setattr(bb, "debita", lambda fatia, n=1, now=None: None)
    monkeypatch.setattr(frescor, "agora_brt",
                        lambda: datetime(2026, 12, 11, 10, 5, tzinfo=BRT))
    yield
    brapi.reset_quote_cache()


def _fake_brapi(monkeypatch, as_of_iso="2026-12-10T20:00:00.000Z"):
    async def fake_fetch(symbol, params):
        return {"results": [{"symbol": symbol, "regularMarketPrice": 27.16,
                             "regularMarketTime": as_of_iso, "currency": "BRL"}]}
    monkeypatch.setattr(brapi, "_fetch_json", fake_fetch)


def test_guardiao_nenhuma_cotacao_sai_sem_frescor(monkeypatch, _brapi_ok):
    # (b) brapi com sucesso
    _fake_brapi(monkeypatch)
    out = asyncio.run(cp.get_quotes_exclusive(["RENT3"], source="brapi"))
    assert isinstance(out["RENT3"]["frescor"], dict)
    assert out["RENT3"]["frescor"]["ok"] is False
    assert out["RENT3"]["frescor"]["motivo"] == "fora_do_pregao_corrente"
    # (c) cache: 2ª chamada, e o cache NÃO é contaminado
    async def boom(symbol, params):
        raise AssertionError("não devia ir à rede")
    monkeypatch.setattr(brapi, "_fetch_json", boom)
    out2 = asyncio.run(cp.get_quotes_exclusive(["RENT3"], source="brapi"))
    assert isinstance(out2["RENT3"]["frescor"], dict)
    assert "frescor" not in brapi._quote_cache["RENT3"][1]


def test_guardiao_yahoo_only(monkeypatch, _brapi_ok):
    async def fake_y(ts):
        return {t: {"t": t, "price": 10.0, "change": 0, "asOf": 1797023149} for t in ts}
    monkeypatch.setattr(yahoo, "get_quotes", fake_y)
    out = asyncio.run(cp.get_quotes_exclusive(["PETR4"], source="yahoo"))
    assert isinstance(out["PETR4"]["frescor"], dict)


def test_guardiao_backup_yahoo_e_marcador(monkeypatch, _brapi_ok):
    monkeypatch.setenv("B3_AGENT_FALLBACK_YAHOO", "1")
    monkeypatch.setattr(bb, "pode_gastar", lambda fatia, now=None: False)
    monkeypatch.setattr(bb, "reservar", lambda fatia, n=1, now=None: False, raising=False)

    async def fake_y(ts):
        out = {t: {"t": t, "price": 10.0, "change": 0, "asOf": 1797000000} for t in ts if t != "VALE3"}
        out["VALE3"] = {"t": "VALE3", "price": None, "error": "x"}
        return out
    monkeypatch.setattr(yahoo, "get_quotes", fake_y)
    out = asyncio.run(cp.get_quotes_exclusive(["PETR4", "VALE3"], source="brapi"))
    assert out["PETR4"]["fallback"] is True and isinstance(out["PETR4"]["frescor"], dict)
    assert out["VALE3"]["price"] is None
    assert out["VALE3"]["frescor"]["motivo"] == "sem_carimbo"


def test_guardiao_marcador_sem_cotacao_fallback_desligado(monkeypatch, _brapi_ok):
    monkeypatch.setattr(bb, "pode_gastar", lambda fatia, now=None: False)
    monkeypatch.setattr(bb, "reservar", lambda fatia, n=1, now=None: False, raising=False)
    out = asyncio.run(cp.get_quotes_exclusive(["PETR4"], source="brapi"))
    assert out["PETR4"]["price"] is None
    assert isinstance(out["PETR4"]["frescor"], dict)


def test_veredito_ok_com_carimbo_do_pregao(monkeypatch, _brapi_ok):
    _fake_brapi(monkeypatch, "2026-12-11T13:02:00.000Z")  # 10:02 BRT, agora 10:05
    out = asyncio.run(cp.get_quotes_exclusive(["RENT3"], source="brapi"))
    assert out["RENT3"]["frescor"]["ok"] is True
