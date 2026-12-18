"""Review 53 IN-03 (marco reenviado igual, tolerância de meio centavo) e IN-02
(mutadores de positions/optionPositions/history sob ORDER_LOCK).
Auditoria: docs/auditoria-lock-positions-2026-12-18.md."""
import os
import sys
import tempfile

import pytest

from app import db, despertador, store
from .test_motor_rotas_on import SEXTA_1140, _cliente, _compra, _isolado, _pos  # noqa: F401


def _fresh():
    conn = db.connect(os.path.join(tempfile.mkdtemp(prefix="b3_marco_igual_"), "t.db"))
    store.ensure_defaults(conn)
    return conn


# ---------------------------------------------------------------- IN-03
def test_marco_igual_tolerancia():
    assert store.marco_igual(10.01, 10.01)
    assert store.marco_igual(10.005, 10.01)
    assert store.marco_igual(9.005, 9.01)
    assert not store.marco_igual(10.02, 10.01)
    assert not store.marco_igual(10.0, 10.01)
    assert store.marco_igual(None, None)
    assert not store.marco_igual(None, 10.0) and not store.marco_igual(10.0, None)


def test_set_position_reenvio_identico_nao_renova_carimbo():
    conn = _fresh()
    store.buy(conn, "PETR4", 100, 20.0)
    store.set_position(conn, "PETR4", stop=19.0, has_stop=True, manual=True)
    p = store.get(conn, "positions")[0]
    carimbo = p["stopCriadaEm"]
    p["stopCriadaEm"] = "2000-01-01T00:00:00-03:00"
    db.kv_set(conn, "positions", [p])
    store.set_position(conn, "PETR4", stop=19.0, has_stop=True, manual=True)
    assert store.get(conn, "positions")[0]["stopCriadaEm"] == "2000-01-01T00:00:00-03:00" != carimbo


def test_set_position_reenvio_com_arredondamento_nao_e_edicao():
    conn = _fresh()
    store.buy(conn, "PETR4", 100, 20.0)
    store.set_position(conn, "PETR4", stop=19.01, has_stop=True, manual=True)
    p = store.get(conn, "positions")[0]
    p["stopCriadaEm"] = "2000-01-01T00:00:00-03:00"
    p["stopInicial"] = 19.01
    db.kv_set(conn, "positions", [p])
    store.set_position(conn, "PETR4", stop=19.005, has_stop=True, manual=True)
    q = store.get(conn, "positions")[0]
    assert q["stop"] == 19.01  # valor gravado preservado
    assert q["stopCriadaEm"] == "2000-01-01T00:00:00-03:00"


def test_set_position_valor_realmente_alterado_renova_carimbo():
    conn = _fresh()
    store.buy(conn, "PETR4", 100, 20.0)
    store.set_position(conn, "PETR4", stop=19.01, has_stop=True, manual=True)
    p = store.get(conn, "positions")[0]
    p["stopCriadaEm"] = "2000-01-01T00:00:00-03:00"
    db.kv_set(conn, "positions", [p])
    store.set_position(conn, "PETR4", stop=19.02, has_stop=True, manual=True)
    q = store.get(conn, "positions")[0]
    assert q["stop"] == 19.02 and q["stopCriadaEm"] != "2000-01-01T00:00:00-03:00"


def test_position_on_reenvio_arredondado_nao_revalida_nem_remarca(monkeypatch):
    # Sem cache de cotação: se o marco fosse tratado como alterado, nasceria a
    # marca "não validado" (e `validacao`). Reenvio de 9.005 sobre o gravado 9.01 não.
    c, m, h, uid, _ = _cliente(monkeypatch, relogio=SEXTA_1140)
    _compra(m, uid)
    store.set_position(m._conn, "MGLU3", stop=9.01, has_stop=True, user_id=uid, manual=True)
    antes = _pos(m, uid)
    r = c.put("/api/position/MGLU3", json={"stop": 9.005}, headers=h)
    assert r.status_code == 200, r.text
    assert "validacao" not in r.json() and "aviso" not in r.json()
    p = _pos(m, uid)
    assert p["stop"] == 9.01 and p["stopCriadaEm"] == antes["stopCriadaEm"]
    assert "marcoNaoValidado" not in p
    # valor realmente alterado segue o caminho de validação
    r = c.put("/api/position/MGLU3", json={"stop": 9.5}, headers=h)
    assert r.status_code == 200 and r.json()["validacao"] == {"stop": "nao_validado"}


# ---------------------------------------------------------------- IN-02
def _exige_lock(monkeypatch):
    real = db.kv_set
    donos = []

    def _kv_set(conn, key, value, *a, **kw):
        donos.append((key, store.ORDER_LOCK._is_owned()))
        return real(conn, key, value, *a, **kw)
    monkeypatch.setattr(db, "kv_set", _kv_set)
    return donos


def test_set_position_grava_sob_order_lock(monkeypatch):
    conn = _fresh()
    store.buy(conn, "PETR4", 100, 20.0)
    donos = _exige_lock(monkeypatch)
    store.set_position(conn, "PETR4", stop=19.0, has_stop=True, manual=True)
    assert donos and all(ok for _k, ok in donos)


def test_atualizar_marca_registrar_rejeicao_sob_order_lock(monkeypatch):
    conn = _fresh()
    store.buy(conn, "PETR4", 100, 20.0)
    store.set_position(conn, "PETR4", stop=19.0, has_stop=True, manual=True,
                       nao_validado={"stop": {"precoRefSalvar": 20.0, "fonteRef": "x", "refEm": "e"}})
    donos = _exige_lock(monkeypatch)
    assert store.atualizar_marca_nao_validado(conn, "PETR4", "stop", "limpar") is True
    store.registrar_rejeicao(conn, "COMPRA", "PETR4", 100, 20.0, "teste")
    assert len(donos) == 2 and all(ok for _k, ok in donos)


def test_opcoes_set_e_sell_sob_order_lock(monkeypatch):
    conn = _fresh()
    db.kv_set(conn, "optionPositions", [{"id": "PETRA1", "underlying": "PETR4", "optionType": "call",
                                          "strike": 20.0, "expiration": "2027-01-15", "qty": 100,
                                          "avg": 1.0, "stop": None, "alvo": None}])
    donos = _exige_lock(monkeypatch)
    store.set_option_position(conn, "PETRA1", stop=0.5, has_stop=True)
    store.sell_option(conn, "PETRA1", 1.2)
    assert donos and all(ok for _k, ok in donos)
