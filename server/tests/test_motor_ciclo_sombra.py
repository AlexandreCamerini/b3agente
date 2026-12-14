"""Fase 53-09, Task 3: ciclo real em sombra (D-01/D-02) — o legado executa igual, o motor so grava
em execucoes_sombra (e o marcador global do piso), a guarda legada e a unica escrita de carteira."""
import copy
import json
from datetime import datetime, timedelta

import pytest

from app import (agent, candle_cache, db, executor, executor_estado, motor_sombra, obslog,
                 store)
from app.calendario_pregao import CalendarioPregao
from boris_engine import decidir
from boris_engine.tipos import BRT

from .test_motor_ciclo_on import (T13, ciclo, conn_real, getter_real, kv, n_execucoes, pos_real)

CAL = CalendarioPregao()
COT_STOP = (37.5, 38.1, 37.5, 38.2)
ONTEM17 = "2026-12-10T17:00:00-03:00"
ONTEM18 = "2026-12-10T18:00:00-03:00"


@pytest.fixture(autouse=True)
def _limpo():
    candle_cache.reset()
    executor_estado.reiniciar_estado_tick()
    obslog.reset()
    yield
    candle_cache.reset()
    executor_estado.reiniciar_estado_tick()


def linhas(c):
    cur = c.execute("SELECT * FROM execucoes_sombra")
    cols = [x[0] for x in cur.description]
    out = []
    for r in cur.fetchall():
        d = dict(zip(cols, r))
        if isinstance(d.get("rotulos"), str):
            d["rotulos"] = json.loads(d["rotulos"])
        out.append(d)
    return out


def getter_sem_frescor(preco, as_of):
    async def g(tickers):
        return {t: {"t": t, "price": preco, "source": "brapi", "asOf": int(as_of.timestamp()),
                    "open": preco, "low": preco, "high": preco} for t in tickers}
    return g


# ---------------------------------------------------------------- legado igual
def test_sombra_caso_t1_getter_sem_frescor_preco_da_vespera(monkeypatch):
    c = conn_real([pos_real()])
    vespera = T13 - timedelta(days=1)
    r = ciclo(monkeypatch, c, "sombra", T13, getter_sem_frescor(37.5, vespera))
    assert r["executed"] == 1
    h = kv(c, "history")
    assert len(h) == 1 and h[0].get("regra_id") is None and h[0].get("execucao_id") is None
    assert kv(c, "positions") == [] and n_execucoes(c) == 0
    ls = [x for x in linhas(c) if x["tipo_marco"] == "stop"]
    assert len(ls) == 1 and ls[0]["divergente"] == 1 and ls[0]["executou_legado"] == 1
    assert "r1_mais_estrita" in ls[0]["rotulos"]
    assert [e for e in obslog.recent(100) if e["level"] == "warn" and "diverg" in e["msg"].lower()]


def test_sombra_cotacao_fresca_mesmo_preco_nunca_nao_explicada(monkeypatch):
    c = conn_real([pos_real()])
    r = ciclo(monkeypatch, c, "sombra", T13, getter_real(T13, PETR4=COT_STOP))
    assert r["executed"] == 1 and n_execucoes(c) == 0
    ls = [x for x in linhas(c) if x["tipo_marco"] == "stop"]
    assert len(ls) == 1 and "nao_explicada" not in ls[0]["rotulos"]
    assert ls[0]["divergente"] == 0


def test_sombra_registrar_levantando_nao_derruba_legado(monkeypatch):
    c = conn_real([pos_real()])

    def boom(*a, **k):
        raise RuntimeError("registrar")
    monkeypatch.setattr(motor_sombra, "registrar", boom)
    r = ciclo(monkeypatch, c, "sombra", T13, getter_real(T13, PETR4=COT_STOP))
    assert r["executed"] == 1 and kv(c, "positions") == []


def test_sombra_modo_estudo_stop_rompido_sem_nao_explicada(monkeypatch):
    c = conn_real([pos_real()], app_mode="educacional")
    r = ciclo(monkeypatch, c, "sombra", T13, getter_real(T13, PETR4=COT_STOP))
    assert r["executed"] == 0 and kv(c, "positions")[0]["qty"] == 100
    ls = linhas(c)
    assert ls and all("nao_explicada" not in x["rotulos"] for x in ls)


def test_sombra_nao_toca_carteira_sem_marca(monkeypatch):
    c = conn_real([pos_real()])
    c2 = conn_real([pos_real()])
    g = getter_real(T13, PETR4=COT_STOP)
    ciclo(monkeypatch, c, "sombra", T13, g)
    ciclo(monkeypatch, c2, None, T13, g)
    for k in ("positions", "cash", "history"):
        assert json.dumps(kv(c, k), sort_keys=True, default=str) == \
            json.dumps(kv(c2, k), sort_keys=True, default=str) or k == "history"
    assert kv(c, "positions") == kv(c2, "positions") == []
    assert kv(c, "cash") == kv(c2, "cash")
    assert n_execucoes(c) == 0
    assert db.kv_get(c, "motorPisoArmacao", None, user_id=None) is not None  # marcador global


# ------------------------------------- guarda legada x sombra (kv positions)
def _marca(estado="pendente", salvo="2026-12-11T11:40:00-03:00", ref=None, ref_em=None):
    return {"stop": {"estado": estado, "salvoEm": salvo, "precoRefSalvar": ref,
                     "fonteRef": "brapi" if ref else None, "refEm": ref_em}}


def _sem_marca(positions):
    out = copy.deepcopy(positions)
    for p in out:
        p.pop("marcoNaoValidado", None)
        p.pop("stopInicial", None)   # ancora da gestao padrao: o legado a grava igual em off
    return out


T_1040 = datetime(2026, 12, 11, 10, 40, 30, tzinfo=BRT)
T_1005 = datetime(2026, 12, 11, 10, 5, 30, tzinfo=BRT)
A_1040 = datetime(2026, 12, 11, 10, 40, 0, tzinfo=BRT)
A_1005 = datetime(2026, 12, 11, 10, 5, 0, tzinfo=BRT)


@pytest.mark.parametrize("posicao,cot,t_inst,as_of", [
    (pos_real(t="MGLU3", stop=9.85, alvo=15.0, qty=100, avg=10.5,
              marcoNaoValidado=_marca(salvo="2026-12-11T10:30:00-03:00")),
     (9.90, 9.90, 9.85, 9.95), T_1040, A_1040),
    (pos_real(t="RENT3", stop=28.0, alvo=40.0, qty=500, avg=30.0,
              marcoNaoValidado=_marca(salvo=ONTEM18, ref=28.40, ref_em=ONTEM17)),
     (28.10, 27.60, 27.50, 28.20), T_1005, A_1005),
], ids=["sem_C", "com_C"])
def test_guarda_em_sombra_so_marca_igual_ao_off(monkeypatch, posicao, cot, t_inst, as_of):
    antes = copy.deepcopy([posicao])
    c_s = conn_real([copy.deepcopy(posicao)])
    c_o = conn_real([copy.deepcopy(posicao)])
    t = posicao["t"]
    g = getter_real(t_inst, **{t: (*cot, as_of)})
    ciclo(monkeypatch, c_s, "sombra", t_inst, g)
    executor_estado.reiniciar_estado_tick()
    ciclo(monkeypatch, c_o, "off", t_inst, g)
    ps, po = kv(c_s, "positions"), kv(c_o, "positions")
    assert ps == po
    assert _sem_marca(ps) == _sem_marca(antes)
    assert ps[0]["stopCriadaEm"] == antes[0]["stopCriadaEm"] == ONTEM18
    assert "marcoNaoValidado" not in ps[0]            # marca limpa pela guarda
    for k in ("cash", "history", "agent"):
        assert kv(c_s, k) == kv(c_o, k)
    assert n_execucoes(c_s) == 0
    # marcador global gravado pela sombra (fora da carteira); off nao grava
    marc = db.kv_get(c_s, "motorPisoArmacao", None, user_id=None)
    assert marc and t in marc["tickers"]
    assert db.kv_get(c_o, "motorPisoArmacao", None, user_id=None) is None


def test_snapshot_da_sombra_nao_enxerga_a_marca_mutada(monkeypatch):
    p = pos_real(t="MGLU3", stop=9.85, alvo=15.0, avg=10.5,
                 marcoNaoValidado=_marca(salvo="2026-12-11T10:30:00-03:00"))
    c = conn_real([p])
    visto = {}
    orig = executor.sombra

    def esp(conn, escopo, posicoes, *a, **k):
        visto["pos"] = copy.deepcopy(posicoes)
        return orig(conn, escopo, posicoes, *a, **k)
    monkeypatch.setattr(executor, "sombra", esp)
    ciclo(monkeypatch, c, "sombra", T_1040,
          getter_real(T_1040, MGLU3=(9.75, 9.80, 9.70, 9.90, A_1040)))
    assert visto["pos"][0]["marcoNaoValidado"]["stop"]["estado"] == "pendente"
    assert kv(c, "positions")[0]["marcoNaoValidado"]["stop"]["estado"] == "lado_errado"


# ------------------------------------------------- sombra -> on no mesmo pregao
@pytest.mark.parametrize("marca", [
    _marca("lado_errado", salvo=ONTEM18),
    _marca("pendente", salvo=ONTEM18),
], ids=["lado_errado", "pendente_sem_C"])
def test_sombra_para_on_mesmo_pregao_piso(monkeypatch, marca):
    rent = pos_real(t="RENT3", stop=28.0, alvo=40.0, qty=500, avg=30.0, marcoNaoValidado=marca)
    c = conn_real([rent])
    t1, t2 = T_1040, datetime(2026, 12, 11, 11, 0, 30, tzinfo=BRT)
    ciclo(monkeypatch, c, "sombra", t1, getter_real(t1, RENT3=(28.10, 27.60, 27.50, 28.20, A_1040)))
    p = kv(c, "positions")[0]
    assert "marcoNaoValidado" not in p and p["stopCriadaEm"] == ONTEM18
    marc = db.kv_get(c, "motorPisoArmacao", None, user_id=None)
    assert marc["tickers"]["RENT3"]["asOf"].startswith("2026-12-11T10:40:00")
    # restart + on: o espelho some, vale o marcador gravado pela sombra
    executor_estado.reiniciar_estado_tick()
    candle_cache.reset()
    ciclo(monkeypatch, c, "on", t2, getter_real(
        t2, RENT3=(27.95, 27.60, 27.50, 28.20, datetime(2026, 12, 11, 11, 0, 0, tzinfo=BRT))))
    rows = c.execute("SELECT regra_id, preco_execucao, modo FROM execucoes").fetchall()
    assert rows == [("R3-PREGAO-CONTINUO", 27.95, "on")]
    # contraste: o motor puro, so com o carimbo da vespera, venderia no gap a 27,60
    ordem = executor_estado.montar_ordens("u1", [{**rent, "marcoNaoValidado": None}],
                                          {"rules": {"stop": True, "alvo": True}})[0][0][0]
    cot = executor_estado.motor_insumos.cotacao_do_getter(
        "RENT3", {"price": 27.95, "asOf": int(datetime(2026, 12, 11, 11, 0, 0, tzinfo=BRT).timestamp()),
                  "open": 27.60, "low": 27.50, "high": 28.20}, t2, CAL)
    from boris_engine.tipos import EstadoMotor
    dec = decidir(EstadoMotor(ordens=(ordem,), ultimo_tick_em=t2 - timedelta(minutes=3)),
                  {"RENT3": cot}, t2, CAL)
    assert dec[0].execucao.preco_execucao == 27.60


# ------------------------------------------------- fora do laco (tick_em None)
def _rodar_fora_do_laco(monkeypatch, env, marca, preco, t_inst=T_1040, as_of=A_1040,
                        cot_extra=None):
    rent = pos_real(t="RENT3", stop=28.0, alvo=40.0, qty=500, avg=30.0, marcoNaoValidado=marca)
    c = conn_real([rent])
    ciclo(monkeypatch, c, env, t_inst, getter_real(
        t_inst, RENT3=(preco, 27.60, min(27.50, preco), max(28.20, preco), as_of)), tick=False)
    return c


@pytest.mark.parametrize("env", ["sombra", "on"])
def test_sombra_fora_do_laco_espelha_on(monkeypatch, env):
    # marca lado_errado + 28,10 do lado certo: marca intacta, sem marcador, sem observados
    c = _rodar_fora_do_laco(monkeypatch, env, _marca("lado_errado", salvo=ONTEM18), 28.10)
    p = kv(c, "positions")[0]
    assert p["marcoNaoValidado"]["stop"]["estado"] == "lado_errado"
    assert db.kv_get(c, "motorPisoArmacao", None, user_id=None) is None
    assert executor_estado._ESTADO_TICK["observados"] == {}
    # pendente SEM C com 27,89 cruzado: vira lado_errado
    c = _rodar_fora_do_laco(monkeypatch, env, _marca("pendente", salvo=ONTEM18), 27.89)
    assert kv(c, "positions")[0]["marcoNaoValidado"]["stop"]["estado"] == "lado_errado"
    assert n_execucoes(c) == 0
    # pendente COM C com 27,89 cruzado: continua pendente (gap_legitimo nao escreve fora do laco)
    c = _rodar_fora_do_laco(monkeypatch, env,
                            _marca("pendente", salvo=ONTEM18, ref=28.40, ref_em=ONTEM17),
                            27.89, T_1005, A_1005)
    assert kv(c, "positions")[0]["marcoNaoValidado"]["stop"]["estado"] == "pendente"
    assert n_execucoes(c) == 0 and kv(c, "positions")[0]["qty"] == 500
    assert db.kv_get(c, "motorPisoArmacao", None, user_id=None) is None


def test_off_fora_do_laco_a_guarda_nao_muda(monkeypatch):
    c = _rodar_fora_do_laco(monkeypatch, "off", _marca("pendente", salvo=ONTEM18,
                                                       ref=28.40, ref_em=ONTEM17),
                            27.89, T_1005, A_1005)
    assert kv(c, "positions")[0]["marcoNaoValidado"]["stop"]["estado"] == "lado_errado"
    c = _rodar_fora_do_laco(monkeypatch, "off", _marca("lado_errado", salvo=ONTEM18), 28.10)
    assert "marcoNaoValidado" not in kv(c, "positions")[0]


# ------------------------------------- marcas = snapshot de ANTES da guarda
def test_marcas_do_snapshot_antes_da_guarda(monkeypatch):
    marca = _marca("pendente", salvo=ONTEM18, ref=28.40, ref_em=ONTEM17)
    rent = pos_real(t="RENT3", stop=28.0, alvo=40.0, qty=500, avg=30.0, marcoNaoValidado=marca)
    c = conn_real([rent])
    visto = {}
    orig = motor_sombra.comparar

    def esp(decisoes, ordens, bloqueios, legado, **k):
        visto.update(k)
        visto["decisoes"] = decisoes
        return orig(decisoes, ordens, bloqueios, legado, **k)
    monkeypatch.setattr(motor_sombra, "comparar", esp)
    t = datetime(2026, 12, 11, 10, 12, 30, tzinfo=BRT)
    ciclo(monkeypatch, c, "sombra", t, getter_real(
        t, RENT3=(28.10, 27.60, 27.50, 28.20, datetime(2026, 12, 11, 10, 12, 0, tzinfo=BRT))))
    assert "marcoNaoValidado" not in kv(c, "positions")[0]       # guarda limpou
    assert visto["marcas"] == {("RENT3", "stop")}                # mas o snapshot e de antes
    dec = next(d for d in visto["decisoes"] if ":stop:" in d.ordem_id)
    assert dec.acao.value == "EXECUTAR" and dec.regra_id == "R2-GAP-ABERTURA"
    assert dec.execucao.preco_execucao == 27.60 and visto["politica"] == {dec.ordem_id: None}
    ls = [x for x in linhas(c) if x["tipo_marco"] == "stop"]
    assert len(ls) == 1 and ls[0]["divergente"] == 1
    assert ls[0]["rotulos"] == ["nao_explicada", "trajetoria_marca"]
    assert kv(c, "cash") == 100000.0 and kv(c, "positions")[0]["qty"] == 500
    assert kv(c, "history") == []
