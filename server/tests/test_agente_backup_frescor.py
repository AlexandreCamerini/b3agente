"""Auditoria 2026-12-16, achados 1 e 2 — ciclo do agente.

Achado 1: brapi que RESPONDE com carimbo velho (véspera/congelado) não é
sucesso: o Yahoo é tentado e só substitui se passar no frescor. Cada ticker
segue com UMA fonte por ciclo (ADR-008); sem Yahoo fresco, fica a brapi (que o
ciclo barra pelo veredito, como antes).

Achado 2: o TTL do cache brapi do AGENTE não triplica em `degradado("spot")`
(o ×3 das telas somava ao atraso nominal e estourava o limite de 1200 s).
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
def test_brapi_com_carimbo_de_ontem_cai_pro_yahoo_fresco(monkeypatch):
    """Repro da auditoria: brapi asOf=ontem + Yahoo asOf=agora → Yahoo usado."""
    _brapi(monkeypatch, ONTEM_EPOCH)
    y = _yahoo(monkeypatch, AGORA_EPOCH - 900)
    q = _roda()["PETR4"]
    assert y == [["PETR4"]]
    assert q["source"] == "yahoo" and q["price"] == 11.0
    assert q["fallback"] is True and q["motivoBrapi"] == "brapi_atrasada"
    assert q["frescor"]["ok"] is True


def test_brapi_fresca_nao_chama_yahoo(monkeypatch):
    _brapi(monkeypatch, AGORA_EPOCH - 900)
    y = _yahoo(monkeypatch, AGORA_EPOCH)
    q = _roda()["PETR4"]
    assert y == []
    assert q["source"] == "brapi" and not q.get("fallback")
    assert q["frescor"]["ok"] is True


def test_yahoo_tambem_velho_mantem_a_brapi(monkeypatch):
    """Yahoo precisa passar no frescor; senão fica a brapi (barrada adiante)."""
    _brapi(monkeypatch, ONTEM_EPOCH, price=10.0)
    y = _yahoo(monkeypatch, ONTEM_EPOCH, price=11.0)
    q = _roda()["PETR4"]
    assert y == [["PETR4"]]
    assert q["source"] == "brapi" and q["price"] == 10.0
    assert q["frescor"]["ok"] is False
    assert q["frescor"]["motivo"] == "fora_do_pregao_corrente"


def test_yahoo_fora_do_ar_mantem_a_brapi_sem_inventar(monkeypatch):
    _brapi(monkeypatch, ONTEM_EPOCH, price=10.0)
    _yahoo(monkeypatch, AGORA_EPOCH, falha=True)
    q = _roda()["PETR4"]
    assert q["source"] == "brapi" and q["price"] == 10.0
    assert q["frescor"]["ok"] is False


def test_brapi_atrasada_por_idade_tambem_aciona_backup(monkeypatch):
    """Mesmo dia, mas idade > limite (cotacao_atrasada)."""
    _brapi(monkeypatch, AGORA_EPOCH - 2000)
    _yahoo(monkeypatch, AGORA_EPOCH - 900)
    q = _roda()["PETR4"]
    assert q["source"] == "yahoo" and q["motivoBrapi"] == "brapi_atrasada"


def test_backup_desligado_nao_chama_yahoo(monkeypatch):
    monkeypatch.setenv("B3_AGENT_FALLBACK_YAHOO", "0")
    _brapi(monkeypatch, ONTEM_EPOCH)
    y = _yahoo(monkeypatch, AGORA_EPOCH)
    q = _roda()["PETR4"]
    assert y == []
    assert q["source"] == "brapi" and q["frescor"]["ok"] is False


def test_fora_do_horario_de_mercado_nao_gasta_yahoo(monkeypatch):
    monkeypatch.setattr(pregao, "in_market_hours", lambda now=None: False)
    _brapi(monkeypatch, ONTEM_EPOCH)
    y = _yahoo(monkeypatch, AGORA_EPOCH)
    q = _roda()["PETR4"]
    assert y == []
    assert q["source"] == "brapi"


def test_sem_carimbo_segue_caminho_legado_sem_yahoo(monkeypatch):
    """`sem_carimbo` é payload quebrado, não fonte atrasada: não aciona backup."""
    _brapi(monkeypatch, None)
    y = _yahoo(monkeypatch, AGORA_EPOCH)
    q = _roda()["PETR4"]
    assert y == []
    assert q["source"] == "brapi" and q["frescor"]["motivo"] == "sem_carimbo"


def test_lote_misto_so_o_ticker_velho_desce_ao_yahoo(monkeypatch):
    async def fake_fetch(symbol, params):
        r = {"symbol": symbol, "regularMarketPrice": 10.0, "currency": "BRL",
             "regularMarketPreviousClose": 9.9,
             "regularMarketTime": ONTEM_EPOCH if symbol == "VALE3" else AGORA_EPOCH - 600}
        return {"results": [r]}
    monkeypatch.setattr(brapi, "_fetch_json", fake_fetch)
    y = _yahoo(monkeypatch, AGORA_EPOCH - 900)
    out = _roda(("PETR4", "VALE3"))
    assert y == [["VALE3"]]
    assert out["PETR4"]["source"] == "brapi"
    assert out["VALE3"]["source"] == "yahoo" and out["VALE3"]["motivoBrapi"] == "brapi_atrasada"


def test_motivo_novo_tem_frase_em_ptbr():
    assert "brapi_atrasada" in cp.MOTIVOS_SEM_COTACAO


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
