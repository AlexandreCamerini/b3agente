"""Fase 53 plan 07 (D-06/D-07/D-10/D-13, H-03/H-04): contrato das rotas HTTP em `on`.

Em `on` os gatilhos (/api/cycle, run-now, ciclo imediato de buy/sell) só ACORDAM
o laço (despertador) e o PUT /api/position vira validar + persistir sem rede e
sem ciclo. Em off/sombra nada muda.

Revisão 4 (W-d): `TestClient(main.app)` SEM `with` (sem `with` o startup não
sobe o scheduler real) e fixture autouse que zera o despertador no setup e no
teardown, para o resultado não depender da ordem dos arquivos.
"""
import asyncio
import importlib
import os
import sys
import tempfile
import time
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app import agent, brapi, candle_provider, db, despertador, frescor, motor_insumos, pregao, store, yahoo

from .relogio_pregao import QUARTA_ABERTA, SABADO_FECHADO, fixar_instante

BRT = pregao.BRT
# Sexta 2026-12-11 11:40 BRT (contínuo): data do cenário do MGLU3.
SEXTA_1140 = datetime(2026, 12, 11, 11, 40, tzinfo=BRT)
QUINTA_1800 = datetime(2026, 12, 10, 18, 0, tzinfo=BRT)


@pytest.fixture(autouse=True)
def _isolado():
    original = sys.modules.get("app.main")
    despertador.limpar()
    despertador.desregistrar()
    yield
    despertador.limpar()
    despertador.desregistrar()
    if original is not None:
        sys.modules["app.main"] = original
    else:
        sys.modules.pop("app.main", None)


def _cliente(monkeypatch, modo="on", relogio=QUARTA_ABERTA):
    d = tempfile.mkdtemp(prefix="b3_rotas_on_")
    monkeypatch.setenv("B3_DB_PATH", os.path.join(d, "b3.db"))
    monkeypatch.delenv("B3_AGENT_KILL", raising=False)
    if modo is None:
        monkeypatch.delenv("B3_MOTOR_EXECUTOR", raising=False)
    else:
        monkeypatch.setenv("B3_MOTOR_EXECUTOR", modo)
    fixar_instante(monkeypatch, relogio)
    monkeypatch.setattr(brapi, "_quote_cache", {})
    monkeypatch.setattr(yahoo, "_quote_cache", {})
    sys.modules.pop("app.main", None)
    m = importlib.import_module("app.main")
    chamadas = []

    async def _fake_run_cycle_for(conn, scope, quotes_getter, origem="agendado", **kw):
        chamadas.append({"scope": scope, "origem": origem})
        return {"events": [], "executed": 0}
    monkeypatch.setattr(m.agent_mod, "run_cycle_for", _fake_run_cycle_for)

    async def _qs(tickers):
        return {t: {"price": 10.0} for t in tickers}
    monkeypatch.setattr(m.candle_provider, "get_quotes_exclusive", _qs)
    c = TestClient(m.app)
    r = c.post("/api/auth/register", json={"email": "on@teste.com", "password": "senhaboa123"})
    assert r.status_code == 200, r.text
    h = {"authorization": "Bearer " + r.json()["token"]}
    return c, m, h, r.json()["user"]["id"], chamadas


def _espera(c):
    time.sleep(0.05)
    c.get("/api/health")


def _pos(m, uid, t="MGLU3"):
    return next((p for p in store.get(m._conn, "positions", user_id=uid) if p["t"] == t), None)


def _cache_brapi(preco, agora, idade_s=0, t="MGLU3"):
    q = {"t": t, "price": preco, "change": 0.0, "asOf": int(agora.timestamp()) - idade_s}
    brapi._quote_cache[t] = (time.time(), q)


# ------------------------------------------------------------------ Task 2
def _laco_de_pe():
    """WR-04: as rotas só dizem "acordado" se há laço registrado (aqui, um loop sem rodar)."""
    loop = asyncio.new_event_loop()
    despertador.registrar(loop, asyncio.Event())
    return loop


def test_cycle_on_pregao_so_acorda(monkeypatch):
    # NOTA 2026-12-14 (WR-04): registra um laço; sem laço a rota agora é honesta (teste abaixo).
    loop = _laco_de_pe()
    c, m, h, uid, chamadas = _cliente(monkeypatch)
    store.buy(m._conn, "PETR4", 100, 40.0, user_id=uid)

    async def _levanta(*a, **k):
        raise AssertionError("run_cycle_for não pode rodar em on no pregão")
    monkeypatch.setattr(m.agent_mod, "run_cycle_for", _levanta)
    antes = store.get(m._conn, "positions", user_id=uid)
    r = c.post("/api/cycle", headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["acordado"] is True and j["cicloEmAndamento"] is True
    assert "em instantes" in j["mensagem"] and "Diário" in j["mensagem"]
    assert store.get(m._conn, "positions", user_id=uid) == antes
    assert despertador.pendentes() == {uid}


def test_cycle_on_fora_do_pregao_roda_corpo_de_hoje(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=SABADO_FECHADO)

    async def _fechado(conn, scope, qg, origem="agendado", **kw):
        chamadas.append(origem)
        return {"events": [], "executed": 0, "mercadoFechado": True}
    monkeypatch.setattr(m.agent_mod, "run_cycle_for", _fechado)
    r = c.post("/api/cycle", headers=h)
    on = r.json()
    assert len(chamadas) == 1
    assert on.get("mercadoFechado") is True and "acordado" not in on
    assert despertador.pendentes() == set()
    # igual ao off, campo a campo
    c2, m2, h2, uid2, ch2 = _cliente(monkeypatch, modo=None, relogio=SABADO_FECHADO)
    monkeypatch.setattr(m2.agent_mod, "run_cycle_for", _fechado)
    off = c2.post("/api/cycle", headers=h2).json()
    assert on["mensagem"] == off["mensagem"] and on["mercadoFechado"] == off["mercadoFechado"]


def test_cycle_on_vencimento_liquida_igual_ao_off(monkeypatch):
    """A3/A4 não regridem em on: sexta 18:30 (vencimento_liquidavel) o corpo de hoje roda."""
    from .test_execucao_fora_pregao import SEXTA_VENC, _conn, _getter, _lastreada, _payload, _snap
    sex_1830 = datetime(2026, 10, 16, 18, 30, tzinfo=BRT)
    estados = {}
    real = agent.run_cycle_for  # antes de _cliente trocar por fake
    for modo in (None, "on"):
        c, m, h, uid, _ = _cliente(monkeypatch, modo=modo, relogio=sex_1830)
        banco = _conn()
        _lastreada(banco)
        g = _getter({("PETR4", SEXTA_VENC): _payload("PETR4", SEXTA_VENC, "PETRG380", 3.0, 41.0)}, [])

        async def _com_banco(conn, scope, qg, origem="agendado", _b=banco, _g=g, **kw):
            async def _q(tickers):
                return {t: {"price": 41.0} for t in tickers}
            return await real(_b, "u1", _q, origem=origem, option_quotes_getter=_g, snapshot_getter=_snap(41.0))
        monkeypatch.setattr(m.agent_mod, "run_cycle_for", _com_banco)
        res = asyncio.run(m._ciclo_com_push("u1", "agendado"))
        assert "acordado" not in res
        estados[modo] = {k: store.get(banco, k, user_id="u1") for k in ("positions", "optionPositions", "history")}
        assert estados[modo]["optionPositions"] == [], "vencimento deveria ter sido liquidado"
        assert despertador.pendentes() == set()
    # `history` carrega horário de execução; compara o que é determinístico
    def _sem_id(lst):  # posicaoId é aleatório por banco
        return [{k: v for k, v in x.items() if k != "posicaoId"} for x in lst]
    for k in ("positions", "optionPositions"):
        assert _sem_id(estados["on"][k]) == _sem_id(estados[None][k])
    assert len(estados["on"]["history"]) == len(estados[None]["history"])


def test_cycle_on_killswitch_nao_acorda(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch)
    monkeypatch.setenv("B3_AGENT_KILL", "1")
    r = c.post("/api/cycle", headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["acordado"] is False and "kill-switch" in j["mensagem"].lower()
    assert "em instantes" not in j["mensagem"]
    assert chamadas == [] and despertador.pendentes() == set()


def test_run_now_on_acorda_sem_executar(monkeypatch):
    # NOTA 2026-12-14 (WR-04): registra um laço; sem laço a rota agora é honesta (teste abaixo).
    loop = _laco_de_pe()
    c, m, h, uid, chamadas = _cliente(monkeypatch)
    r = c.post("/api/agent/run-now", headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] is True and j["iniciado"] is True
    assert j["mensagem"] == "Ciclo iniciado em segundo plano — acompanhe no Diário do operador."
    assert j["acordado"] is True and j["cicloEmAndamento"] is True
    _espera(c)
    assert chamadas == [] and despertador.pendentes() == {uid}


def test_buy_sell_on_so_acordam(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch)

    async def _quote(_t):
        return {"price": 10.0, "change": 0}
    monkeypatch.setattr(m.yahoo, "get_quote", _quote)
    r = c.post("/api/buy", json={"t": "PETR4", "qty": 100}, headers=h)
    assert r.status_code == 200, r.text
    _espera(c)
    assert chamadas == [] and uid in despertador.pendentes()
    despertador.limpar()
    r = c.post("/api/sell", json={"t": "PETR4", "qty": 100}, headers=h)
    assert r.status_code == 200, r.text
    _espera(c)
    assert chamadas == [] and uid in despertador.pendentes()


def test_buy_on_killswitch_nem_acorda(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch)

    async def _quote(_t):
        return {"price": 10.0, "change": 0}
    monkeypatch.setattr(m.yahoo, "get_quote", _quote)
    monkeypatch.setenv("B3_AGENT_KILL", "1")
    c.post("/api/buy", json={"t": "PETR4", "qty": 100}, headers=h)
    _espera(c)
    assert chamadas == [] and despertador.pendentes() == set()


@pytest.mark.parametrize("modo", [None, "off", "sombra"])
def test_off_e_sombra_chamam_run_cycle_for(monkeypatch, modo):
    c, m, h, uid, chamadas = _cliente(monkeypatch, modo=modo)
    store.buy(m._conn, "PETR4", 100, 40.0, user_id=uid)
    r = c.post("/api/cycle", headers=h)
    assert r.status_code == 200, r.text
    assert "acordado" not in r.json()
    _espera(c)
    assert len(chamadas) == 1 and despertador.pendentes() == set()
    r = c.post("/api/agent/run-now", headers=h)
    assert "acordado" not in r.json()


# ------------------------------------------------------------------ Task 3
def _compra(m, uid, t="MGLU3", qty=100, avg=9.0):
    store.buy(m._conn, t, qty, avg, user_id=uid)


def test_put_on_lado_errado_422(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=SEXTA_1140)
    _compra(m, uid)
    _cache_brapi(9.75, SEXTA_1140)
    antes = store.get(m._conn, "positions", user_id=uid)
    r = c.put("/api/position/MGLU3", json={"stop": 9.85}, headers=h)
    assert r.status_code == 422, r.text
    d = r.json()["detail"]
    assert d["regra"] == "R4-LADO-ERRADO" and d["marco"] == "stop"
    assert "9,85" in d["message"] and "9,75" in d["message"]
    assert d["sugestao"]
    assert store.get(m._conn, "positions", user_id=uid) == antes
    assert chamadas == []


def test_put_on_stop_valido_grava_sem_marca(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=SEXTA_1140)
    _compra(m, uid)
    _cache_brapi(9.75, SEXTA_1140)
    r = c.put("/api/position/MGLU3", json={"stop": 9.50}, headers=h)
    assert r.status_code == 200, r.text
    p = _pos(m, uid)
    assert p["stop"] == 9.5 and p.get("stopCriadaEm") and "marcoNaoValidado" not in p
    assert r.json()["validacao"] == {"stop": "ok"}


def test_put_on_sem_cache_grava_nao_validado(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=SEXTA_1140)
    _compra(m, uid)
    r = c.put("/api/position/MGLU3", json={"stop": 9.85}, headers=h)
    assert r.status_code == 200, r.text
    p = _pos(m, uid)
    assert p["stop"] == 9.85
    mk = p["marcoNaoValidado"]["stop"]
    assert mk["estado"] == "pendente" and mk["precoRefSalvar"] is None
    assert "salvo sem conferir com a cotação atual" in r.json()["aviso"]
    assert r.json()["validacao"] == {"stop": "nao_validado"}


def test_put_on_cache_velho_grava_com_referencia_e_salvo_em(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=SEXTA_1140)
    _compra(m, uid)
    _cache_brapi(9.90, SEXTA_1140, idade_s=20 * 60)
    r = c.put("/api/position/MGLU3", json={"stop": 9.85}, headers=h)
    assert r.status_code == 200, r.text
    mk = _pos(m, uid)["marcoNaoValidado"]["stop"]
    assert mk["precoRefSalvar"] == 9.90 and mk["fonteRef"] and mk["refEm"]
    assert mk["salvoEm"] == "2026-12-11T11:40:00-03:00" and mk["salvoEm"] != mk["refEm"]
    assert uid in despertador.pendentes()  # o loop decide (passada rápida no 53-10)


def test_put_on_referencia_so_do_servidor(monkeypatch):
    # (a) fora do pregão, cache velho de RENT3 a 28,40
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=QUINTA_1800)
    _compra(m, uid, t="RENT3", avg=27.0)
    _cache_brapi(28.40, QUINTA_1800, idade_s=3600, t="RENT3")
    r = c.put("/api/position/RENT3", json={"stop": 28.00}, headers=h)
    assert r.status_code == 200, r.text
    p = _pos(m, uid, "RENT3")
    mk_a = p["marcoNaoValidado"]["stop"]
    assert mk_a["precoRefSalvar"] == 28.40 and mk_a["fonteRef"] and mk_a["refEm"]
    assert mk_a["salvoEm"] == "2026-12-10T18:00:00-03:00" and p["stopCriadaEm"] == mk_a["salvoEm"]
    # (b) sem cache
    brapi._quote_cache.clear()
    r = c.put("/api/position/RENT3", json={"stop": 28.10}, headers=h)
    assert r.status_code == 200, r.text
    mk_b = _pos(m, uid, "RENT3")["marcoNaoValidado"]["stop"]
    assert mk_b["precoRefSalvar"] is None and mk_b["fonteRef"] is None and mk_b["refEm"] is None
    # (c) corpo com campos forjados não alimenta a marca
    _cache_brapi(28.40, QUINTA_1800, idade_s=3600, t="RENT3")
    r = c.put("/api/position/RENT3", json={
        "stop": 28.00, "precoRefSalvar": 99.0, "salvoEm": "2026-01-01T00:00:00-03:00",
        "marcoNaoValidado": {"stop": {"estado": "pendente", "salvoEm": "2026-01-01T00:00:00-03:00",
                                      "precoRefSalvar": 99.0, "fonteRef": "x", "refEm": "x"}}}, headers=h)
    assert r.status_code == 200, r.text
    mk_c = _pos(m, uid, "RENT3")["marcoNaoValidado"]["stop"]
    assert mk_c == mk_a


def test_put_on_geometria_impossivel_400(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=SEXTA_1140)
    _compra(m, uid)
    antes = store.get(m._conn, "positions", user_id=uid)
    r = c.put("/api/position/MGLU3", json={"stop": 9.5, "alvo": 9.0}, headers=h)
    assert r.status_code == 400, r.text
    r2 = c.put("/api/position/MGLU3", json={"alvo": 8.0}, headers=h)  # alvo <= PM
    assert r2.status_code == 400, r2.text
    assert store.get(m._conn, "positions", user_id=uid) == antes


def test_put_on_editar_so_alvo_nao_confere_stop_antigo(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=SEXTA_1140)
    _compra(m, uid)
    # stop antigo gravado e hoje do lado errado em relação à cotação fresca
    store.set_position(m._conn, "MGLU3", stop=9.85, has_stop=True, user_id=uid, manual=True)
    _cache_brapi(9.75, SEXTA_1140)
    r = c.put("/api/position/MGLU3", json={"alvo": 11.0}, headers=h)
    assert r.status_code == 200, r.text
    assert _pos(m, uid)["alvo"] == 11.0


def test_put_on_reenvio_nao_toca_marca(monkeypatch):
    espiadas = []
    original = motor_insumos.validar_ao_salvar

    def _espia(t, marco, *a, **k):
        espiadas.append(marco)
        return original(t, marco, *a, **k)
    # (a) stop gravado SEM marca, cache velho; reenvio do stop + alvo novo
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=SEXTA_1140)
    _compra(m, uid)
    store.set_position(m._conn, "MGLU3", stop=9.85, has_stop=True, user_id=uid, manual=True)
    stop_criada = _pos(m, uid)["stopCriadaEm"]
    _cache_brapi(9.90, SEXTA_1140, idade_s=20 * 60)
    monkeypatch.setattr(motor_insumos, "validar_ao_salvar", _espia)
    r = c.put("/api/position/MGLU3", json={"stop": 9.85, "alvo": 11.0}, headers=h)
    assert r.status_code == 200, r.text
    p = _pos(m, uid)
    assert set(p.get("marcoNaoValidado", {})) == {"alvo"}
    assert p["stopCriadaEm"] == stop_criada
    assert espiadas == ["alvo"]
    # (b) stop com marca pendente da véspera; reenvio não renova salvoEm
    marca = {"estado": "pendente", "salvoEm": "2026-12-10T18:00:00-03:00",
             "precoRefSalvar": 9.9, "fonteRef": "brapi", "refEm": "2026-12-10T17:00:00-03:00"}
    pos = store.get(m._conn, "positions", user_id=uid)
    pos[0]["marcoNaoValidado"] = {"stop": dict(marca)}
    db.kv_set(m._conn, "positions", pos, user_id=uid)
    fixar_instante(monkeypatch, datetime(2026, 12, 11, 10, 2, tzinfo=BRT))
    r = c.put("/api/position/MGLU3", json={"stop": 9.85, "alvo": 11.5}, headers=h)
    assert r.status_code == 200, r.text
    assert _pos(m, uid)["marcoNaoValidado"]["stop"] == marca
    # (c) cache fresco, stop gravado do lado errado, reenvio: 200 e alvo gravado
    fixar_instante(monkeypatch, SEXTA_1140)
    _cache_brapi(9.75, SEXTA_1140)
    r = c.put("/api/position/MGLU3", json={"stop": 9.85, "alvo": 12.0}, headers=h)
    assert r.status_code == 200, r.text
    assert _pos(m, uid)["alvo"] == 12.0


@pytest.mark.parametrize("relogio", [SABADO_FECHADO, QUARTA_ABERTA], ids=["sabado", "quarta"])
def test_put_on_sem_ciclo_em_nenhum_horario(monkeypatch, relogio):
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=relogio)
    _compra(m, uid, t="PETR4", avg=40.0)
    contagem = {"n": 0}

    def _levanta(*a, **k):
        contagem["n"] += 1
        raise AssertionError("proibido em on no PUT")

    async def _alevanta(*a, **k):
        contagem["n"] += 1
        raise AssertionError("proibido em on no PUT")
    for obj, nome in ((candle_provider, "get_quote"), (candle_provider, "get_quotes"),
                      (candle_provider, "get_quotes_exclusive"), (m.marcos_servico, "snapshot_canonico"),
                      (m.options_provider, "get_options"), (m.agent_mod, "run_cycle_for"),
                      (brapi, "get_quote"), (brapi, "get_quotes"), (yahoo, "get_quote"), (yahoo, "get_quotes")):
        if hasattr(obj, nome):
            monkeypatch.setattr(obj, nome, _alevanta)
    monkeypatch.setattr(m, "_disparar_ciclo_imediato", _levanta)
    monkeypatch.setattr(m, "_ciclo_com_push", _alevanta)
    t0 = time.perf_counter()
    r = c.put("/api/position/PETR4", json={"stop": 38.0}, headers=h)
    assert time.perf_counter() - t0 < 1.0
    assert r.status_code == 200, r.text
    _espera(c)
    assert contagem["n"] == 0
    assert _pos(m, uid, "PETR4")["stop"] == 38.0
    assert uid in despertador.pendentes()


def test_put_on_killswitch_grava_sem_acordar(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch)
    _compra(m, uid, t="PETR4", avg=40.0)
    monkeypatch.setenv("B3_AGENT_KILL", "1")
    r = c.put("/api/position/PETR4", json={"stop": 38.0}, headers=h)
    assert r.status_code == 200, r.text
    assert _pos(m, uid, "PETR4")["stop"] == 38.0 and despertador.pendentes() == set()


def test_put_on_anonimo_nao_acorda(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch)
    store.buy(m._conn, "PETR4", 100, 40.0, user_id=None)
    r = c.put("/api/position/PETR4", json={"stop": 38.0})
    assert r.status_code == 200, r.text
    assert despertador.pendentes() == set()


# ------------------------------------------------------------------ WR-04
def test_cycle_on_sem_laco_nao_promete_em_instantes(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch)
    assert not despertador.ativo()
    r = c.post("/api/cycle", headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["acordado"] is False and "cicloEmAndamento" not in j
    assert "em instantes" not in j["mensagem"] and "fila" in j["mensagem"]
    assert despertador.pendentes() == {uid}   # o pedido não se perde


def test_run_now_on_sem_laco_nao_diz_em_andamento(monkeypatch):
    c, m, h, uid, chamadas = _cliente(monkeypatch)
    r = c.post("/api/agent/run-now", headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["acordado"] is False and "cicloEmAndamento" not in j
    assert "fila" in j["mensagem"] and "Ciclo iniciado" not in j["mensagem"]
