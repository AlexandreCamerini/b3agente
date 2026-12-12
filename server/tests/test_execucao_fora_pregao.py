"""quick 261013-vai — nenhuma EXECUÇÃO simulada fora do pregão (motor).

Relógio SEMPRE injetado (`.relogio_pregao`); `B3_DEV_MERCADO_ABERTO` só
aparece no teste da própria flag (A2). Cobre: portão em `_run_cycle_inner`
(F1–F6, A1–A3, T1–T4), aviso deduplicado de ação (D1–D4), vocabulário (S1),
e — acrescentados na Tarefa 1b — vencimento fora do portão (V1–V4), aviso
GENÉRICO de opção (V7–V9, B2) e `somente_vencimento` (T5).
"""
import asyncio
import os
import tempfile
from datetime import date, datetime

import pytest

from app import agent, db, pregao, skill_ref, store
from .relogio_pregao import fixar_instante, injetar_relogio

BRT = pregao.BRT
QUA_14H = datetime(2026, 10, 14, 14, 0, tzinfo=BRT)


@pytest.fixture(autouse=True)
def _env_limpo(monkeypatch):
    monkeypatch.delenv("B3_AFTER_MARKET", raising=False)
    monkeypatch.delenv("B3_DEV_MERCADO_ABERTO", raising=False)


def _conn(modo="operador"):
    d = tempfile.mkdtemp()
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c, user_id="u1")
    cfg = {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"}}
    if modo:
        cfg["appMode"] = modo
    store.set_config(c, cfg, user_id="u1")
    return c


def _seed(c, ag=None, positions=None, opts=None):
    db.kv_set(c, "positions",
              positions if positions is not None else
              [{"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 38.0, "alvo": 45.0}], user_id="u1")
    db.kv_set(c, "optionPositions", opts or [], user_id="u1")
    db.kv_set(c, "cash", 100000.0, user_id="u1")
    db.kv_set(c, "agent", {"autonomous": True, "serverEnabled": True, "mode": "executar",
                            "maxOpsDia": 3, **(ag or {})}, user_id="u1")


def _quotes(prices):
    async def getter(tickers):
        return {t: {"price": prices.get(t)} for t in tickers}
    return getter


def _run(c, prices, **kw):
    return asyncio.run(agent.run_cycle_for(c, "u1", _quotes(prices), **kw))


def _avisos(r):
    return [e for e in r["events"] if e.get("kind") == "warn" and "Mercado fechado" in e.get("text", "")]


def _texto_aviso(modo="operador", ticker="PETR4", motivo="stop"):
    return skill_ref.execucao_fora_pregao_txt(modo, "aviso_diario", ticker=ticker, motivo=motivo)


def _nada_executado(c):
    pos = db.kv_get(c, "positions", user_id="u1")
    assert len(pos) == 1 and pos[0]["t"] == "PETR4" and pos[0]["qty"] == 100
    assert db.kv_get(c, "cash", user_id="u1") == 100000.0
    assert not [h for h in (db.kv_get(c, "history", [], user_id="u1") or []) if h.get("type") == "VENDA"]


FECHADOS = [
    ("F1-noite", datetime(2026, 10, 14, 22, 0, tzinfo=BRT)),
    ("F2-sabado", datetime(2026, 10, 17, 14, 0, tzinfo=BRT)),
    ("F3-feriado", datetime(2026, 11, 2, 14, 0, tzinfo=BRT)),
    ("F4-antes-da-abertura", datetime(2026, 10, 14, 9, 30, tzinfo=BRT)),
    ("F5-call", datetime(2026, 10, 14, 16, 56, tzinfo=BRT)),
    ("F5-zona-morta", datetime(2026, 10, 14, 17, 10, tzinfo=BRT)),
    ("F6-after-sem-optin", datetime(2026, 10, 14, 17, 45, tzinfo=BRT)),
]


def test_pre_condicao_feriado_f3():
    assert pregao.is_holiday(date(2026, 11, 2))


@pytest.mark.parametrize("nome,instante", FECHADOS, ids=[n for n, _ in FECHADOS])
def test_fechado_nao_executa_e_avisa(monkeypatch, nome, instante):
    fixar_instante(monkeypatch, instante)
    c = _conn()
    _seed(c)
    r = _run(c, {"PETR4": 37.5})
    assert r["executed"] == 0
    assert r["mercadoFechado"] is True
    _nada_executado(c)
    assert not [e for e in r["events"] if e.get("kind") == "buy"]
    av = _avisos(r)
    assert len(av) == 1 and av[0]["text"] == _texto_aviso()


def test_a1_after_market_com_optin_executa(monkeypatch):
    monkeypatch.setenv("B3_AFTER_MARKET", "1")
    fixar_instante(monkeypatch, datetime(2026, 10, 14, 17, 45, tzinfo=BRT))
    c = _conn()
    _seed(c)
    r = _run(c, {"PETR4": 37.5})
    assert r["executed"] == 1 and not r.get("mercadoFechado")


def test_a2_dev_forcado_executa_no_sabado(monkeypatch):
    """ÚNICO uso da flag: testando a própria flag (herança de staging)."""
    monkeypatch.setenv("B3_DEV_MERCADO_ABERTO", "1")
    fixar_instante(monkeypatch, datetime(2026, 10, 17, 14, 0, tzinfo=BRT))
    c = _conn()
    _seed(c)
    r = _run(c, {"PETR4": 37.5})
    assert r["executed"] == 1


def test_a3_pregao_vende_pelo_motor(monkeypatch):
    fixar_instante(monkeypatch, QUA_14H)
    c = _conn()
    _seed(c)
    r = _run(c, {"PETR4": 37.5})
    assert r["executed"] == 1
    ev = [e for e in r["events"] if e.get("kind") == "buy"]
    assert len(ev) == 1 and ev[0]["tag"] == "stop"
    assert db.kv_get(c, "positions", user_id="u1") == []


def test_t1_trailing_fechado_nao_sobe_o_stop(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 14, 22, 0, tzinfo=BRT))
    c = _conn()
    _seed(c, ag={"rules": {"trailing": True}, "trailingPct": 5})
    _run(c, {"PETR4": 44.0})
    assert db.kv_get(c, "positions", user_id="u1")[0]["stop"] == 38.0


def test_t2_alvo_dinamico_fechado_nao_estende(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 14, 22, 0, tzinfo=BRT))
    c = _conn()
    _seed(c, ag={"alvoDinamico": True})
    chamadas = []

    async def snap(t):
        chamadas.append(t)
        return {"candles": [], "indicators": {"atr14": [1.0]}}
    _run(c, {"PETR4": 46.0}, snapshot_getter=snap)
    p = db.kv_get(c, "positions", user_id="u1")[0]
    assert p["alvo"] == 45.0 and not p.get("alvoExtensoes")
    assert chamadas == []  # T4


def test_t3_entradas_so_no_pregao(monkeypatch):
    chamadas = []

    async def espiao(*a, **k):
        chamadas.append(1)
        return a[6] if len(a) > 6 else 0
    monkeypatch.setattr(agent, "_avaliar_entradas", espiao)
    fixar_instante(monkeypatch, datetime(2026, 10, 14, 22, 0, tzinfo=BRT))
    c = _conn()
    _seed(c)
    _run(c, {"PETR4": 40.0})
    assert chamadas == []
    fixar_instante(monkeypatch, QUA_14H)
    _run(c, {"PETR4": 40.0})
    assert chamadas == [1]


def test_d1_dedupe_por_dia_e_por_ticker(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 14, 22, 0, tzinfo=BRT))
    c = _conn()
    _seed(c, positions=[
        {"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 38.0, "alvo": 45.0},
        {"t": "VALE3", "qty": 100, "avg": 60.0, "stop": 55.0, "alvo": 65.0}])
    r1 = _run(c, {"PETR4": 37.5, "VALE3": 66.0})
    assert len(_avisos(r1)) == 2
    assert {e["text"] for e in _avisos(r1)} == {_texto_aviso(), _texto_aviso(ticker="VALE3", motivo="alvo")}
    kv = db.kv_get(c, "avisoForaPregao", user_id="u1")
    assert kv["data"] == "2026-10-14" and set(kv["chaves"]) == {"acao:PETR4", "acao:VALE3"}
    r2 = _run(c, {"PETR4": 37.5, "VALE3": 66.0})
    assert _avisos(r2) == []
    log = [e for e in db.kv_get(c, "agentLog", [], user_id="u1") if "Mercado fechado" in e["text"]]
    assert len(log) == 2
    fixar_instante(monkeypatch, datetime(2026, 10, 15, 22, 0, tzinfo=BRT))
    r3 = _run(c, {"PETR4": 37.5, "VALE3": 66.0})
    assert len(_avisos(r3)) == 2


def test_d1_sem_breach_nao_avisa_nem_escreve_no_diario(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 14, 22, 0, tzinfo=BRT))
    c = _conn()
    _seed(c)
    r = _run(c, {"PETR4": 41.0})
    assert r["events"] == [] and r["mercadoFechado"] is True
    assert not db.kv_get(c, "agentLog", [], user_id="u1")


def test_d2_modo_estudo_usa_texto_educacional(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 14, 22, 0, tzinfo=BRT))
    c = _conn(modo=None)
    _seed(c)
    r = _run(c, {"PETR4": 37.5})
    av = _avisos(r)
    assert len(av) == 1 and av[0]["text"] == _texto_aviso("educacional")
    assert av[0]["text"] != _texto_aviso("operador")


def test_d3_abertura_executa_com_gap_e_pnl_do_motor(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 14, 22, 0, tzinfo=BRT))
    c = _conn()
    _seed(c)
    _run(c, {"PETR4": 37.5})
    _nada_executado(c)
    fixar_instante(monkeypatch, datetime(2026, 10, 15, 10, 30, tzinfo=BRT))
    r = _run(c, {"PETR4": 36.0})
    assert r["executed"] == 1
    ev = [e for e in r["events"] if e.get("kind") == "buy"][0]
    assert ev["pnl"] == pytest.approx(-400.0)
    h = [h for h in db.kv_get(c, "history", user_id="u1") if h.get("type") == "VENDA"]
    assert h and h[0]["price"] == 36.0


def test_d4_apenas_sinalizar_fechado_avisa_fora_do_pregao(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 10, 14, 22, 0, tzinfo=BRT))
    c = _conn()
    _seed(c, ag={"mode": "sinalizar", "autonomous": False})
    r = _run(c, {"PETR4": 37.5})
    assert len(_avisos(r)) == 1
    assert not [e for e in r["events"] if "Sinal do agente" in e["text"]]


def test_s1_vocabulario():
    with pytest.raises(ValueError):
        skill_ref.execucao_fora_pregao_txt("operador", "botao_bloqueado")
    assert "{" not in skill_ref.execucao_fora_pregao_txt("operador", "botao_bloqueado_sem_hora")
    with pytest.raises(ValueError):
        skill_ref.execucao_fora_pregao_txt("operador", "aviso_diario", ticker="X")
    with pytest.raises(KeyError):
        skill_ref.execucao_fora_pregao_txt("operador", "nao_existe")
    assert skill_ref.execucao_fora_pregao_txt("xpto", "ciclo_fechado", abertura="10:00") == \
        skill_ref.execucao_fora_pregao_txt("educacional", "ciclo_fechado", abertura="10:00")
    chaves = {"aviso_diario", "aviso_opcao", "ciclo_fechado", "ciclo_fechado_sem_hora", "status_indeterminado",
              "opcao_bloqueada", "opcao_bloqueada_sem_hora", "opcao_bloqueada_acao",
              "botao_bloqueado", "botao_bloqueado_sem_hora"}
    for modo in ("operador", "educacional"):
        assert set(skill_ref.EXECUCAO_FORA_PREGAO[modo]) == chaves


# ---------------------------------------------------------------------------
# Tarefa 1b — vencimento é calendário (roda fora do pregão), aviso GENÉRICO de
# opção (D2-emenda, 2026-10-14: sem preço, sem leitura de prêmio), T5, B2.
# ---------------------------------------------------------------------------
SEXTA_VENC = "2026-10-16"
SEX_1720 = datetime(2026, 10, 16, 17, 20, tzinfo=BRT)
# Revisão adversarial 261211-psj (2026-12-11): V1 liquidava às 17:20 do dia do vencimento; o
# candle do dia ainda está em formação até o after-market (18:00), então o guardião V1 passou
# para 18:05 (SEX_1805). 17:20 agora NÃO liquida (ver test_v4). Guardião atualizado, não apagado.
SEX_1805 = datetime(2026, 10, 16, 18, 5, tzinfo=BRT)
SAB_14H = datetime(2026, 10, 17, 14, 0, tzinfo=BRT)


def _payload(underlying, expiration, contrato, premio, spot, tipo="call", strike=38.0):
    c = {"contractSymbol": contrato, "optionType": tipo, "strike": strike, "lastPrice": premio}
    return {"providerStatus": "ok", "underlyingPrice": spot, "expiration": expiration,
            "calls": [c] if tipo == "call" else [], "puts": [c] if tipo == "put" else []}


def _getter(payloads, chamadas):
    async def g(underlying, expiration):
        chamadas.append((underlying, expiration))
        return payloads.get((underlying, expiration))
    return g


def _snap(close=41.0, data=SEXTA_VENC):
    """261211-psj (2026-12-11): `snapshot_getter` fake — candle diário do
    vencimento. O vencimento passou a usar o FECHAMENTO DIÁRIO do ativo-objeto,
    não o `underlyingPrice` da cadeia (R7)."""
    async def g(underlying):
        return {"candles": [{"date": data, "open": close, "high": close, "low": close, "close": close}]}
    return g


def _legado(id_="PETRH380", expiration=SEXTA_VENC, stop=None, alvo=None, underlying="PETR4"):
    return {"id": id_, "underlying": underlying, "optionType": "call", "strike": 38.0,
            "expiration": expiration, "qty": 100, "avg": 1.0, "stop": stop, "alvo": alvo}


def _lastreada(c, expiration=SEXTA_VENC):
    store.buy(c, "PETR4", 200, 35.0, user_id="u1")
    store.abrir_call_coberta(c, {"id": "PETRG380", "underlying": "PETR4", "optionType": "call",
                                  "strike": 38.0, "expiration": expiration, "ivEntrada": 0.35,
                                  "deltaEntrada": 0.5, "hv21Entrada": 0.3}, 2, 1.50, user_id="u1")
    db.kv_set(c, "agent", {"autonomous": True, "serverEnabled": True, "mode": "executar",
                            "maxOpsDia": 5}, user_id="u1")
    db.kv_set(c, "positions", [p for p in store.get(c, "positions", user_id="u1")], user_id="u1")


def test_t5_somente_vencimento_so_fechado(monkeypatch):
    vistos = []
    original = agent._avaliar_opcoes

    async def espiao(*a, **k):
        vistos.append(k.get("somente_vencimento", False))
        return await original(*a, **k)
    monkeypatch.setattr(agent, "_avaliar_opcoes", espiao)
    fixar_instante(monkeypatch, SAB_14H)
    c = _conn()
    _seed(c)
    _run(c, {"PETR4": 40.0})
    fixar_instante(monkeypatch, QUA_14H)
    _run(c, {"PETR4": 40.0})
    assert vistos == [True, False]


@pytest.mark.parametrize("instante", [SEX_1805, SAB_14H], ids=["V1-sexta-1805", "V2-sabado"])
def test_v1_v2_vencimento_lastreado_liquida_fora_do_pregao(monkeypatch, instante):
    fixar_instante(monkeypatch, instante)
    c = _conn()
    _lastreada(c)
    chamadas, liquidadas = [], []
    original = store.liquidar_lastreada_vencida

    def espiao(conn, id_, spot, **kw):
        liquidadas.append((id_, spot))
        return original(conn, id_, spot, **kw)
    monkeypatch.setattr(store, "liquidar_lastreada_vencida", espiao)
    # 261211-psj (2026-12-11): o spot da cadeia agora DIVERGE (99,0) de propósito: a
    # liquidação usa o fechamento do candle de SEXTA_VENC (41,0), não o spot. Guardião
    # mantido; a fonte do preço é que mudou (R7).
    g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRG380", 3.0, 99.0)}, chamadas)
    r = _run(c, {}, option_quotes_getter=g, snapshot_getter=_snap(41.0))
    assert liquidadas == [("PETRG380", 41.0)]
    assert store.get(c, "optionPositions", user_id="u1") == []
    pos = next(p for p in store.get(c, "positions", user_id="u1") if p["t"] == "PETR4")
    assert pos["qtyTravada"] == 0
    assert any(e.get("tag") == "protecao-opcao" for e in r["events"])
    assert r["mercadoFechado"] is True and r["executed"] == 1


def test_v3_vencimento_legado_liquida_pelo_intrinseco_no_sabado(monkeypatch):
    fixar_instante(monkeypatch, SAB_14H)
    c = _conn()
    _seed(c, opts=[_legado()])
    chamadas = []
    # 261211-psj (2026-12-11): spot da cadeia 99,0 vs candle de vencimento 41,0 —
    # o intrínseco (3,0) sai do candle (R7), `price == 3.0` mantido.
    g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRH380", 3.0, 99.0)}, chamadas)
    r = _run(c, {"PETR4": 40.0}, option_quotes_getter=g, snapshot_getter=_snap(41.0))
    assert store.get(c, "optionPositions", user_id="u1") == []
    h = store.get(c, "history", user_id="u1")[0]
    assert h["motivo"] == "vencimento" and h["price"] == 3.0
    assert r["executed"] == 1


def test_v4_nao_liquida_antes_do_fechamento_do_dia_do_vencimento(monkeypatch):
    # 261211-psj (2026-12-11): ex-`test_v4_nao_liquida_antes_da_abertura_do_dia_do_vencimento`.
    # Guardião ATUALIZADO, não apagado: antes liquidava às 10:30 do dia do vencimento
    # (spot da véspera -> "COMPRA a R$ 0,00" em produção). Agora só após
    # `pregao.FECHAMENTO` (16:55); às 17:00 liquida pelo candle diário do vencimento.
    c = _conn()
    _seed(c, opts=[_legado()])
    chamadas = []
    g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRH380", 3.0, 41.0)}, chamadas)
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 9, 30, tzinfo=BRT))
    r = _run(c, {"PETR4": 40.0}, option_quotes_getter=g)
    assert r["executed"] == 0 and len(store.get(c, "optionPositions", user_id="u1")) == 1
    assert chamadas == []
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 10, 30, tzinfo=BRT))
    r = _run(c, {"PETR4": 40.0}, option_quotes_getter=g, snapshot_getter=_snap(41.0))
    assert r["executed"] == 0 and len(store.get(c, "optionPositions", user_id="u1")) == 1  # 261211-psj
    # Revisão adversarial (2026-12-11): 16:56 e 17:00 também NÃO liquidam (candle do dia
    # ainda em formação, `run-now`/`/api/cycle` rodam fora do pregão); só >= AFTER_FIM (18:00).
    for hm in ((16, 56), (17, 0), (17, 59)):
        fixar_instante(monkeypatch, datetime(2026, 10, 16, *hm, tzinfo=BRT))
        r = _run(c, {"PETR4": 40.0}, option_quotes_getter=g, snapshot_getter=_snap(41.0))
        assert r["executed"] == 0 and len(store.get(c, "optionPositions", user_id="u1")) == 1, hm
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 18, 0, tzinfo=BRT))
    r = _run(c, {"PETR4": 40.0}, option_quotes_getter=g, snapshot_getter=_snap(41.0))
    assert r["executed"] == 1 and store.get(c, "optionPositions", user_id="u1") == []


def test_v4b_snapshot_stale_no_dia_do_vencimento_nao_liquida(monkeypatch):
    # Revisão adversarial 261211-psj: cache velho (`cacheStatus == "stale"`) pode ter o close
    # parcial do dia do vencimento — fail-closed; com cache fresco liquida.
    c = _conn()
    _seed(c, opts=[_legado()])
    g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRH380", 3.0, 41.0)}, [])

    def snap(status):
        async def f(u):
            return {"candles": [{"date": SEXTA_VENC, "close": 41.0}], "cacheStatus": status}
        return f
    fixar_instante(monkeypatch, datetime(2026, 10, 16, 18, 30, tzinfo=BRT))
    r = _run(c, {"PETR4": 40.0}, option_quotes_getter=g, snapshot_getter=snap("stale"))
    assert r["executed"] == 0 and len(store.get(c, "optionPositions", user_id="u1")) == 1
    r = _run(c, {"PETR4": 40.0}, option_quotes_getter=g, snapshot_getter=snap("fresh"))
    assert r["executed"] == 1


def test_v5_v6_stop_de_opcao_nao_executa_fechado_e_nao_le_provedor(monkeypatch):
    c = _conn()
    _seed(c, opts=[_legado(expiration="2026-12-18", stop=1.0)], positions=[])
    chamadas = []
    g = _getter({("PETR4", "2026-12-18"): _payload("PETR4", "2026-12-18", "PETRH380", 0.8, 40.0)}, chamadas)
    fixar_instante(monkeypatch, SAB_14H)
    r = _run(c, {}, option_quotes_getter=g)
    assert r["executed"] == 0 and chamadas == []  # V6
    op = store.get(c, "optionPositions", user_id="u1")
    assert len(op) == 1 and op[0]["stop"] == 1.0
    fixar_instante(monkeypatch, QUA_14H)  # regressão: no pregão vende
    r = _run(c, {}, option_quotes_getter=g)
    assert r["executed"] == 1 and store.get(c, "optionPositions", user_id="u1") == []


@pytest.mark.parametrize("modo", ["operador", None])
def test_v7_aviso_generico_de_opcao_sem_preco(monkeypatch, modo):
    fixar_instante(monkeypatch, SAB_14H)
    c = _conn(modo=modo)
    _seed(c, opts=[_legado(expiration="2026-12-18", stop=1.0)], positions=[])
    chamadas = []
    g = _getter({}, chamadas)
    r = _run(c, {}, option_quotes_getter=g)
    esperado = skill_ref.execucao_fora_pregao_txt(modo or "educacional", "aviso_opcao", contrato="PETRH380")
    av = _avisos(r)
    assert [e["text"] for e in av] == [esperado]
    assert "R$" not in esperado and "atingido" not in esperado
    assert chamadas == []
    kv = db.kv_get(c, "avisoForaPregao", user_id="u1")
    assert kv["chaves"] == ["opcao:PETRH380"]
    op = store.get(c, "optionPositions", user_id="u1")
    assert len(op) == 1 and op[0]["stop"] == 1.0


def test_v8_opcao_sem_stop_nem_alvo_nao_avisa(monkeypatch):
    fixar_instante(monkeypatch, SAB_14H)
    c = _conn()
    _seed(c, opts=[_legado(expiration="2026-12-18")], positions=[])
    chamadas = []
    r = _run(c, {}, option_quotes_getter=_getter({}, chamadas))
    assert _avisos(r) == [] and chamadas == []


def test_v9_dedupe_da_opcao_por_dia(monkeypatch):
    c = _conn()
    _seed(c, opts=[_legado(expiration="2026-12-18", alvo=3.0)], positions=[])
    g = _getter({}, [])
    fixar_instante(monkeypatch, SAB_14H)
    assert len(_avisos(_run(c, {}, option_quotes_getter=g))) == 1
    assert _avisos(_run(c, {}, option_quotes_getter=g)) == []
    fixar_instante(monkeypatch, datetime(2026, 10, 18, 14, 0, tzinfo=BRT))
    assert len(_avisos(_run(c, {}, option_quotes_getter=g))) == 1


def test_b2_acao_e_opcao_avisam_uma_vez_cada(monkeypatch):
    fixar_instante(monkeypatch, SAB_14H)
    c = _conn()
    _seed(c, opts=[_legado(expiration="2026-12-18", stop=1.0)])
    g = _getter({}, [])
    r1 = _run(c, {"PETR4": 37.5}, option_quotes_getter=g)
    assert len(_avisos(r1)) == 2
    assert set(db.kv_get(c, "avisoForaPregao", user_id="u1")["chaves"]) == {"acao:PETR4", "opcao:PETRH380"}
    assert _avisos(_run(c, {"PETR4": 37.5}, option_quotes_getter=g)) == []


# --- 2026-12-12 (quick 261212-men, TESTES-04): o INCIDENTE no inverno ---------
# Desde 03/11/2026 o contínuo vai até 17:55. O agente ficou 1h sem vigiar stop e
# alvo (16:55-17:55) porque o corte era fixo. Mutação confirmada na revisão:
# reintroduzir `... and (h, m) < pregao.FECHAMENTO` no wrapper do agente deixava
# 149 testes verdes, porque todos rodavam em outubro.
INVERNO_1730 = datetime(2026, 12, 14, 17, 30, tzinfo=BRT)


def test_wrapper_do_agente_segue_a_grade_do_inverno():
    assert agent.in_market_hours(datetime(2026, 12, 14, 17, 30, tzinfo=BRT)) is True
    assert agent.in_market_hours(datetime(2026, 12, 14, 17, 54, tzinfo=BRT)) is True
    assert agent.in_market_hours(datetime(2026, 12, 14, 17, 55, tzinfo=BRT)) is False


def test_stop_atingido_as_17h30_no_inverno_executa(monkeypatch):
    fixar_instante(monkeypatch, INVERNO_1730)
    c = _conn()
    _seed(c)
    r = _run(c, {"PETR4": 37.5})
    assert r["executed"] == 1 and not r.get("mercadoFechado")
    assert not db.kv_get(c, "positions", user_id="u1")


def test_stop_as_17h55_no_inverno_nao_executa(monkeypatch):
    fixar_instante(monkeypatch, datetime(2026, 12, 14, 17, 55, tzinfo=BRT))
    c = _conn()
    _seed(c)
    r = _run(c, {"PETR4": 37.5})
    assert r["executed"] == 0 and r["mercadoFechado"] is True
    _nada_executado(c)
