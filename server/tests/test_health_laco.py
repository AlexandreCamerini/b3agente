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
