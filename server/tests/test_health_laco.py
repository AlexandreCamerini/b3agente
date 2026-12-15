"""/api/health aditivo (quick 261211-psj, 2026-12-11): HTTP 200 sempre, com
lacoVivo/heartbeatHaS/degradado a partir do heartbeat persistido."""
import os
import tempfile
import time

import pytest

from app import agent, db

from .relogio_pregao import abrir_pregao, fechar_pregao
from .test_execucao_fora_pregao_rotas import _cliente


def _conn():
    return db.connect(os.path.join(tempfile.mkdtemp(), "b3.db"))


def _bate(c, ha_s):
    db.kv_set(c, "agentHeartbeat", {"ts": time.time() - ha_s, "atBRT": "10:00", "pregaoAberto": True},
              user_id=None)


def test_saude_laco_vivo_morto_e_sem_heartbeat():
    c = _conn()
    s = agent.saude_laco(c, 300)
    assert s["haS"] is None and s["lacoVivo"] is False
    _bate(c, 60)
    s = agent.saude_laco(c, 300)
    assert s["lacoVivo"] is True and 55 <= s["haS"] <= 70
    _bate(c, 10000)
    assert agent.saude_laco(c, 300)["lacoVivo"] is False


def test_status_snapshot_heartbeat_e_o_mesmo_da_saude_laco():
    c = _conn()
    _bate(c, 30)
    assert agent.status_snapshot(c)["heartbeat"] == agent.saude_laco(c)


def _health(client, m, monkeypatch, hb):
    def fake(conn, interval_s=None):
        if isinstance(hb, Exception):
            raise hb
        return hb
    monkeypatch.setattr(m.agent_mod, "saude_laco", fake)
    r = client.get("/api/health")
    assert r.status_code == 200
    return r.json()


MORTO = {"atBRT": None, "haS": 9999, "pregaoAbertoNoTick": True, "lacoVivo": False}
VIVO = {"atBRT": "10:00", "haS": 30, "pregaoAbertoNoTick": True, "lacoVivo": True}


def test_rota_pregao_aberto_laco_morto_degradado(monkeypatch):
    abrir_pregao(monkeypatch)
    client, m = _cliente(monkeypatch)
    d = _health(client, m, monkeypatch, MORTO)
    assert d["ok"] is True and d["build"] == m.SERVER_BUILD_ID
    assert d["lacoVivo"] is False and d["heartbeatHaS"] == 9999 and d["degradado"] is True


def test_rota_pregao_aberto_laco_vivo(monkeypatch):
    abrir_pregao(monkeypatch)
    client, m = _cliente(monkeypatch)
    d = _health(client, m, monkeypatch, VIVO)
    assert d["degradado"] is False and d["lacoVivo"] is True


def test_rota_fora_do_pregao_laco_morto_nao_degrada(monkeypatch):
    fechar_pregao(monkeypatch)
    client, m = _cliente(monkeypatch)
    d = _health(client, m, monkeypatch, MORTO)
    assert d["degradado"] is False and d["lacoVivo"] is False


def test_rota_leitura_falha_dentro_do_pregao_200_e_degradado(monkeypatch):
    abrir_pregao(monkeypatch)
    client, m = _cliente(monkeypatch)
    d = _health(client, m, monkeypatch, RuntimeError("kv fora"))
    assert d["lacoVivo"] is None and d["heartbeatHaS"] is None and d["degradado"] is True


# --- aditivo (UAT 4 da Fase 53): processoIniciadoEm + motorModo ---------------

@pytest.mark.parametrize("env,esperado", [
    (None, "off"), ("off", "off"), ("sombra", "sombra"), ("on", "on"), ("banana", "off"),
])
def test_motor_modo_acompanha_a_env(monkeypatch, env, esperado):
    fechar_pregao(monkeypatch)
    if env is None:
        monkeypatch.delenv("B3_MOTOR_EXECUTOR", raising=False)
    else:
        monkeypatch.setenv("B3_MOTOR_EXECUTOR", env)
    client, m = _cliente(monkeypatch)
    assert _health(client, m, monkeypatch, VIVO)["motorModo"] == esperado


def test_processo_iniciado_em_iso_utc_e_estavel(monkeypatch):
    from datetime import datetime, timezone
    fechar_pregao(monkeypatch)
    client, m = _cliente(monkeypatch)
    a = _health(client, m, monkeypatch, VIVO)["processoIniciadoEm"]
    b = _health(client, m, monkeypatch, VIVO)["processoIniciadoEm"]
    assert a == b
    dt = datetime.fromisoformat(a)
    assert dt.tzinfo is not None and dt.utcoffset().total_seconds() == 0
    assert abs((datetime.now(timezone.utc) - dt).total_seconds()) < 86400


def test_motor_modo_falha_nao_derruba_health(monkeypatch):
    fechar_pregao(monkeypatch)
    client, m = _cliente(monkeypatch)

    def boom():
        raise RuntimeError("env corrompida")
    monkeypatch.setattr(m.motor_insumos, "modo", boom)
    d = _health(client, m, monkeypatch, VIVO)
    assert d["motorModo"] is None
    assert d["ok"] is True and d["build"] == m.SERVER_BUILD_ID and d["lacoVivo"] is True
    assert d["heartbeatHaS"] == 30 and d["degradado"] is False and "gradeAConfirmar" in d
