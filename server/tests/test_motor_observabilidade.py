"""Observabilidade pura do motor (diagnostico 2026-12-18): heartbeat H-01 vazio,
linha D-08 enriquecida e qty/qtyTravada no bloqueio por lastro. Zero decisao."""
import asyncio
import os
import tempfile
from datetime import datetime, timedelta, timezone

import pytest

from app import agent, db, executor_estado as ee, motor_sombra as ms, obslog, store
from app.calendario_pregao import CalendarioPregao

BRT = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 12, 14, 10, 5, tzinfo=BRT)


def _msgs(cat, msg):
    return [e for e in obslog.recent(500, cat=cat) if e["msg"] == msg]


def _conn():
    c = db.connect(os.path.join(tempfile.mkdtemp(prefix="b3_obs_"), "b3.db"))
    store.ensure_defaults(c, user_id="u1")
    return c


@pytest.fixture(autouse=True)
def _limpo():
    obslog._buffer.clear()
    yield


@pytest.mark.parametrize("modo", ["on", "sombra"])
def test_heartbeat_vazio_quando_sem_conta_h01(monkeypatch, modo):
    monkeypatch.setenv("B3_MOTOR_EXECUTOR", modo)
    asyncio.run(agent._ciclo_contas_h01(_conn(), None, AGORA, tick_em="t-1"))
    vazio = _msgs("agent", "motor h01 tick vazio")
    assert len(vazio) == 1
    ex = vazio[0]["extra"]
    assert ex["modo"] == modo and ex["tick_em"] == "t-1" and ex["candidatas"] == "0"
    assert vazio[0]["level"] == "info"
    assert not _msgs("agent", "motor h01 tick")


def test_heartbeat_ausente_em_off(monkeypatch):
    monkeypatch.setenv("B3_MOTOR_EXECUTOR", "off")
    asyncio.run(agent._ciclo_contas_h01(_conn(), None, AGORA, tick_em="t-1"))
    assert not _msgs("agent", "motor h01 tick vazio")
    assert not _msgs("agent", "motor h01 tick")


def _d08(q):
    ms._MEDIDOS.clear()
    assert ms.medir_abertura({"PETR4": q}, AGORA, CalendarioPregao()) == 1
    return _msgs("motor", "medicao D-08 abertura")[0]["extra"]


def test_d08_marcador_de_falha_traz_motivo():
    ex = _d08({"t": "PETR4", "price": None, "source": "brapi", "motivo": "orcamento",
               "motivoBrapi": "401", "fallback": "yahoo"})
    assert ex["motivo"] == "orcamento" and ex["motivoBrapi"] == "401" and ex["fallback"] == "yahoo"
    assert ex["source"] == "brapi" and ex["price"] == "None" and ex["open"] == "None"
    assert ex["chaves"] == "fallback,motivo,motivoBrapi,price,source,t"


def test_d08_cotacao_normal_mantem_valores_medidos():
    ex = _d08({"price": 8.5, "open": 8.71, "low": 8.37, "high": 8.86, "source": "brapi"})
    assert (ex["open"], ex["low"], ex["high"], ex["fonte"]) == ("8.71", "8.37", "8.86", "brapi")
    assert ex["motivo"] == "None" and "open" in ex["chaves"].split(",")


def test_bloqueio_lastro_traz_qty_e_qtytravada():
    b = ee._bloqueio({"t": "PETR3", "qty": 200, "qtyTravada": 100, "stop": 10.0}, "stop", "lastro")
    assert b["qty"] == 200 and b["qtyTravada"] == 100
    assert (b["t"], b["marco"], b["motivo"]) == ("PETR3", "stop", "lastro")


def test_bloqueio_lastro_via_montar_ordens():
    from tests.test_motor_executor_estado import CALL, PAR, _conn as _c2, _rodar, dt, pos, q
    qd = {"PETR4": q(27.0, dt(11, 11, 0), open=29.0, low=26.9, high=29.1),
          "PETRH340": q(0.5, dt(11, 11, 0))}
    ctx = _rodar(_c2(), [pos(alvo=None, qtyTravada=100)], qd, dt(11, 11, 0, 30), [CALL])
    bl = [b for b in ctx.bloqueios if b["motivo"] == "lastro"]
    assert bl and bl[0]["qty"] == 100 and bl[0]["qtyTravada"] == 100


def test_bloqueio_nao_lastro_mantem_schema_antigo():
    b = ee._bloqueio({"t": "VALE3", "qty": 100, "stop": 28.0}, "stop", "dado_corrompido")
    assert set(b) == {"t", "marco", "motivo", "preco_gatilho"}
