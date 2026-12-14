"""Fase 53-05, Task 2: piso de armacao (D-13 item 4 revisado, leitura (A) literal,
confirmada pelo Alex em 2026-12-13). Unidades; os casos do motor real que
cruzam marca e piso estao em test_motor_revalidacao_d13.py (R-a a R-f)."""
import ast
import os
import pathlib
import tempfile
from datetime import date, datetime

import pytest

from app import candle_cache, db, executor_estado as ee, obslog, store
from app.calendario_pregao import CalendarioPregao
from boris_engine.tipos import BRT, Acao

CAL = CalendarioPregao()
VESP = "2026-12-10T18:00:00-03:00"
PAR = {"rules": {"stop": True, "alvo": True}}
FONTE = pathlib.Path(ee.__file__)
DIA = date(2026, 12, 11)


def dt(d, h, m, s=0, mes=12):
    return datetime(2026, mes, d, h, m, s, tzinfo=BRT)


def quote(preco, when, **kw):
    base = {"price": preco, "source": "brapi", "asOf": int(when.timestamp()),
            "open": 27.6, "low": 27.5, "high": 28.2}
    base.update(kw)
    return base


def pos(t="RENT3", **kw):
    p = {"t": t, "qty": 500, "avg": 20.0, "stop": 28.0, "alvo": None, "posicaoId": "p1",
         "stopCriadaEm": VESP}
    p.update(kw)
    return p


def _conn():
    d = tempfile.mkdtemp(prefix="b3_piso_")
    c = db.connect(os.path.join(d, "b3.db"))
    for u in ("u1", "u3"):
        store.ensure_defaults(c, user_id=u)
    return c


@pytest.fixture(autouse=True)
def _limpo():
    candle_cache.reset()
    ee.reiniciar_estado_tick()
    yield
    candle_cache.reset()
    ee.reiniciar_estado_tick()


def _decidir(c, escopo, posicoes, quotes, agora, tick_em, opts=None, **kw):
    return ee.decidir_escopo(c, escopo, posicoes, opts or [], PAR, quotes, agora,
                             persistir_marcas=False, tick_em=tick_em, **kw)


def _marcadores(c):
    v = db.kv_get(c, ee.CHAVE_PISO, None, user_id=None)
    return v["tickers"] if v else {}


# ------------------------------------------------------------ (a) pura
T = dt(11, 10, 12, 30)
M = {"RENT3": {"asOf": dt(11, 10, 1).isoformat(), "tick": dt(11, 10, 1, 30).isoformat()}}


def _p(marc=None, esp=None, obs=None, tick=T, primeiro=None, agora=T):
    return ee.piso_de_armacao(marc or {}, esp or {}, obs, "RENT3", tick, primeiro, agora)


def test_piso_pura():
    agora = dt(11, 10, 20)
    assert _p(tick=None, agora=agora) == agora                         # fora do laço
    assert _p(M) == dt(11, 10, 1)                                      # marcador de tick anterior
    mesmo = {"RENT3": {"asOf": dt(11, 10, 12).isoformat(), "tick": T.isoformat()}}
    assert _p(mesmo, obs=dt(11, 10, 5)) is None                        # mesmo tick + observado antes
    assert _p({}, obs=dt(11, 10, 5)) is None                           # sem marcador + observado antes
    assert _p(mesmo, obs=None, primeiro=dt(11, 10, 5)) == dt(11, 10, 5)
    assert _p({}, obs=T, primeiro=dt(11, 10, 5)) == dt(11, 10, 5)      # observado só neste tick
    assert _p({}, obs=None, primeiro=T) is None and _p({}, primeiro=None) is None
    esp = {"RENT3": {"asOf": dt(11, 10, 3).isoformat(), "tick": dt(11, 10, 3, 30).isoformat()}}
    assert _p({}, esp=esp, obs=dt(11, 10, 3, 30)) == dt(11, 10, 3)     # espelho de tick anterior


@pytest.mark.parametrize("m", [{"tick": "2026-12-11T10:01:30-03:00"}, {"asOf": "2026-12-11T10:01:00-03:00"},
                               {"asOf": "x", "tick": "y"}, {"asOf": "2026-12-11T10:01:00", "tick": "2026-12-11T10:01:30-03:00"},
                               "lixo"])
def test_piso_marcador_malformado_fail_closed(monkeypatch, m):
    logs = []
    monkeypatch.setattr(obslog, "log", lambda *a, **k: logs.append(k))
    assert _p({"RENT3": m}, obs=dt(11, 10, 5)) == T
    assert [k for k in logs if k.get("level") == "warn"]


# ------------------------------------------------------------ (b) registrar_tick
def test_registrar_tick():
    assert ee.registrar_tick(dt(11, 9, 55), CAL) == dt(11, 9, 55)
    assert ee._ESTADO_TICK["primeiro"] == {}
    assert ee.registrar_tick(dt(11, 10, 0, 30), CAL) == dt(11, 10, 0, 30)
    ee.registrar_tick(dt(11, 10, 5), CAL)
    assert ee._ESTADO_TICK["primeiro"][DIA] == dt(11, 10, 0, 30)
    ee.registrar_tick(dt(14, 10, 1), CAL)
    assert ee._ESTADO_TICK["primeiro"] == {date(2026, 12, 14): dt(14, 10, 1)}
    ee.reiniciar_estado_tick()
    assert ee._ESTADO_TICK == {"primeiro": {}, "observados": {}, "espelho": {}}


# ------------------------------------------------------------ (c) tick lento / (e) duas contas
def _duas_contas(c, tick, q12, q18):
    r1 = _decidir(c, "u1", [pos()], {"RENT3": q12}, dt(11, 10, 12, 30), tick)
    r3 = _decidir(c, "u3", [pos()], {"RENT3": q18}, dt(11, 10, 18, 40), tick)
    return r1, r3


def test_tick_lento_duas_contas_mesmo_tick_ambas_r2():
    c = _conn()
    db.kv_set(c, ee.CHAVE_ULTIMO_TICK, {"ts": dt(11, 10, 9, 30).timestamp()}, user_id=None)
    t0 = ee.registrar_tick(dt(11, 10, 5, 30), CAL)
    _decidir(c, "u1", [pos()], {"RENT3": quote(28.4, dt(10, 17, 0))}, dt(11, 10, 5, 30), t0)  # observou
    tick = ee.registrar_tick(dt(11, 10, 12, 30), CAL)
    r1, r3 = _duas_contas(c, tick, quote(28.10, dt(11, 10, 12)), quote(28.10, dt(11, 10, 18)))
    for r in (r1, r3):
        assert r.pisos["RENT3"] is None
        (d,) = [d for d in r.decisoes if d.acao is Acao.EXECUTAR]
        assert (d.regra_id, d.execucao.preco_execucao) == ("R2-GAP-ABERTURA", 27.6)


@pytest.mark.parametrize("cenario,esperado", [
    ("primeiro_do_processo", None), ("observado_antes", None), ("nao_observado", dt(11, 10, 5, 30))])
def test_duas_contas_mesmo_tick(cenario, esperado):
    c = _conn()
    if cenario != "primeiro_do_processo":
        t0 = ee.registrar_tick(dt(11, 10, 5, 30), CAL)
        if cenario == "observado_antes":
            _decidir(c, "u1", [pos()], {}, dt(11, 10, 5, 30), t0)
    tick = ee.registrar_tick(dt(11, 10, 12, 30), CAL)
    r1, r3 = _duas_contas(c, tick, quote(28.10, dt(11, 10, 12)), quote(28.10, dt(11, 10, 18)))
    esperado_iso = esperado.isoformat() if esperado else None
    assert r1.pisos["RENT3"] == esperado_iso == r3.pisos["RENT3"]


# ------------------------------------------------------------ (d) marcador e observados
CALL = {"id": "PETRH340", "underlying": "VALE3", "optionType": "call", "strike": 34.0,
        "expiration": "2026-12-18", "qty": 100, "side": "vendida", "lastro": {"t": "VALE3", "qty": 100}}


def _escopo():
    return [pos("RENT3"), pos("PETR4", stop=None), pos("VALE3", qtyTravada=500),
            pos("ITUB4"), pos("BBAS3")]


def _quotes_d(agora):
    q = quote(28.10, dt(11, 10, 12))
    return {"RENT3": q, "PETR4": q, "VALE3": q, "ITUB4": quote(28.10, dt(10, 17, 0)),
            "PETRH340": quote(0.5, dt(11, 10, 12))}


def test_marcador_e_observados(monkeypatch):
    c = _conn()
    chamadas = []
    orig = db.kv_set

    def espiao(conn, chave, valor, user_id=None, **kw):
        chamadas.append((chave, user_id, conn.in_transaction))
        return orig(conn, chave, valor, user_id=user_id, **kw)
    monkeypatch.setattr(db, "kv_set", espiao)
    agora = dt(11, 10, 12, 30)
    tick = ee.registrar_tick(agora, CAL)
    _decidir(c, "u1", _escopo(), _quotes_d(agora), agora, tick, [CALL])
    assert chamadas == [(ee.CHAVE_PISO, None, False)]
    v = db.kv_get(c, ee.CHAVE_PISO, None, user_id=None)
    assert v["pregao"] == "2026-12-11" and set(v["tickers"]) == {"RENT3", "PETR4", "VALE3"}
    obs = ee._ESTADO_TICK["observados"][DIA]
    assert set(obs) == {"RENT3", "PETR4", "VALE3", "ITUB4", "BBAS3"} and set(obs.values()) == {tick}
    # 2ª chamada no mesmo pregão com asOf mais novo: nada muda
    agora2 = dt(11, 10, 20, 30)
    tick2 = ee.registrar_tick(agora2, CAL)
    q2 = {k: quote(28.2, dt(11, 10, 20)) for k in ("RENT3", "PETR4", "VALE3")}
    _decidir(c, "u1", _escopo(), q2, agora2, tick2, [CALL], tickers_observados=["RENT3", "WEGE3"])
    assert db.kv_get(c, ee.CHAVE_PISO, None, user_id=None) == v
    obs = ee._ESTADO_TICK["observados"][DIA]
    assert obs["WEGE3"] == tick2 and obs["RENT3"] == tick
    # pregão novo: o dict é substituído
    agora3 = dt(14, 10, 12, 30)
    tick3 = ee.registrar_tick(agora3, CAL)
    q3 = {"RENT3": quote(28.1, dt(14, 10, 12))}
    _decidir(c, "u1", [pos()], q3, agora3, tick3)
    assert set(ee._ESTADO_TICK["observados"]) == {date(2026, 12, 14)}
    assert db.kv_get(c, ee.CHAVE_PISO, None, user_id=None)["pregao"] == "2026-12-14"
    assert all(u is None for _, u, _ in chamadas)


def test_marcador_gravado_tambem_em_sombra_e_no_off_nao_roda():
    c = _conn()
    agora = dt(11, 10, 12, 30)
    tick = ee.registrar_tick(agora, CAL)
    _decidir(c, "u1", [pos()], {"RENT3": quote(28.1, dt(11, 10, 12))}, agora, tick)   # persistir=False
    assert "RENT3" in _marcadores(c)


def test_em_transacao_nao_grava_e_espelho_cobre_o_tick_seguinte(monkeypatch):
    c = _conn()
    logs = []
    monkeypatch.setattr(obslog, "log", lambda *a, **k: logs.append(k))
    agora = dt(11, 10, 12, 30)
    tick = ee.registrar_tick(agora, CAL)
    c.execute("BEGIN")
    c.execute("INSERT OR REPLACE INTO kv(key, value) VALUES ('lixo', '1')")
    assert c.in_transaction
    r = _decidir(c, "u1", [pos()], {"RENT3": quote(28.1, dt(11, 10, 12))}, agora, tick)
    assert [k for k in logs if k.get("level") == "error"]
    assert r.decisoes[0].acao is Acao.EXECUTAR                      # decisão do tick sai igual (R2)
    c.rollback()
    assert _marcadores(c) == {}
    agora2 = dt(11, 10, 12, 30)
    tick2 = ee.registrar_tick(dt(11, 10, 20, 30), CAL)
    r2 = _decidir(c, "u1", [pos()], {"RENT3": quote(28.1, dt(11, 10, 20))}, dt(11, 10, 20, 30), tick2)
    assert r2.pisos["RENT3"] == dt(11, 10, 12).isoformat()           # espelho em memória, sem gap


def test_kv_corrompido_devolve_vazio_com_warn_e_espelho_cobre(monkeypatch):
    c = _conn()
    agora = dt(11, 10, 12, 30)
    tick = ee.registrar_tick(agora, CAL)
    _decidir(c, "u1", [pos()], {"RENT3": quote(28.1, dt(11, 10, 12))}, agora, tick)
    c.execute("UPDATE kv SET value = '{lixo' WHERE key = ?", (ee.CHAVE_PISO,))
    c.commit()
    logs = []
    monkeypatch.setattr(obslog, "log", lambda *a, **k: logs.append(k))
    assert ee.ler_marcadores(c, DIA) == {}
    assert [k for k in logs if k.get("level") == "warn"]
    tick2 = ee.registrar_tick(dt(11, 10, 20, 30), CAL)
    r2 = _decidir(c, "u1", [pos()], {"RENT3": quote(28.1, dt(11, 10, 20))}, dt(11, 10, 20, 30), tick2)
    assert r2.pisos["RENT3"] == dt(11, 10, 12).isoformat()


def test_restart_com_marcador_persistido_mantem_o_piso():
    c = _conn()
    agora = dt(11, 10, 12, 30)
    _decidir(c, "u1", [pos()], {"RENT3": quote(28.1, dt(11, 10, 12))}, agora,
             ee.registrar_tick(agora, CAL))
    ee.reiniciar_estado_tick()                                       # restart
    agora2 = dt(11, 10, 40, 30)
    r = _decidir(c, "u1", [pos()], {"RENT3": quote(28.1, dt(11, 10, 40))}, agora2,
                 ee.registrar_tick(agora2, CAL))
    assert r.pisos["RENT3"] == dt(11, 10, 12).isoformat()


# ------------------------------------------------------------ (f) sem carimbo
def test_sem_carimbo_criada_em_none_mesmo_com_piso():
    c = _conn()
    p = pos()
    del p["stopCriadaEm"]
    agora = dt(11, 10, 12, 30)
    r = _decidir(c, "u1", [p], {"RENT3": quote(27.9, dt(11, 10, 12))}, agora,
                 ee.registrar_tick(agora, CAL))
    (o, _, _), = r.ordens.values()
    assert o.criada_em is None and o.id.endswith(":stop:sem-carimbo")
    assert [d.regra_id for d in r.decisoes] == ["R3-PREGAO-CONTINUO"]


# ------------------------------------------------------------ (g) estático
def test_decidir_escopo_sincrona_sem_rede_e_sem_carimbo_ao_store():
    tree = ast.parse(FONTE.read_text())
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Await, ast.AsyncFunctionDef))]
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            mods.add((n.module or "").split(".")[0])
            mods |= {a.name for a in n.names}
    assert not mods & {"brapi", "yahoo", "httpx", "requests", "agent", "main"}
    chamadas = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                and getattr(n.func, "attr", None) == "atualizar_marca_nao_validado"]
    assert chamadas
    for n in chamadas:
        assert "criada_em" not in {k.arg for k in n.keywords} and len(n.args) <= 4
    src = "\n".join(l for l in FONTE.read_text().splitlines() if not l.strip().startswith("#"))
    assert "tick_corrente" not in src and "TICK_MAX_S" not in src
