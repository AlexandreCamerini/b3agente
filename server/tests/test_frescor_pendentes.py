"""R1 (quick 261211-psj, 2026-12-11): ordem pendente não executa com cotação
sem carimbo/de outro pregão/atrasada — e segue pendente."""
import asyncio
import os
import tempfile
from datetime import datetime, timedelta

import pytest

from app import agent, db, frescor, pending_orders, pregao, store

from .relogio_pregao import abrir_pregao, injetar_data, QUARTA_ABERTA

AGORA = QUARTA_ABERTA


def _ep(dt):
    return int(dt.timestamp())


def _ruim():
    return frescor.avaliar(_ep(datetime(2026, 10, 13, 17, 7, tzinfo=pregao.BRT)), AGORA)


def _ok():
    return frescor.avaliar(_ep(AGORA - timedelta(seconds=90)), AGORA)


@pytest.fixture(autouse=True)
def _rel(monkeypatch):
    abrir_pregao(monkeypatch)
    injetar_data(monkeypatch, AGORA)


def _conn():
    c = db.connect(os.path.join(tempfile.mkdtemp(), "b3.db"))
    store.ensure_defaults(c, user_id="u1")
    return c


def _getter(price, fr="__sem__"):
    def g(t):
        q = {"price": price, "source": "brapi"}
        if fr != "__sem__":
            q["frescor"] = fr
        return q
    return g


def _exec(c, getter):
    return asyncio.run(pending_orders.executar_pendentes(c, "u1", getter))


def test_compra_pendente_com_cotacao_da_vespera_segue_pendente():
    c = _conn()
    pending_orders.criar_compra(c, "u1", "EEEE3", 100, 10.0)
    cash0 = store.get(c, "cash", user_id="u1")
    ev = _exec(c, _getter(10.0, _ruim()))
    lst = pending_orders.listar(c, user_id="u1")
    assert len(lst) == 1 and "pregão atual" in lst[0]["ultimoErro"]
    assert store.get(c, "cash", user_id="u1") == cash0
    assert not any(p["t"] == "EEEE3" for p in store.get(c, "positions", user_id="u1"))
    assert not any(e["kind"] == "buy" for e in ev)
    assert len(ev) == 1 and ev[0]["kind"] == "warn" and "tag" not in ev[0]
    assert "None" not in ev[0]["text"] and "segue pendente" in ev[0]["text"]


def test_venda_pendente_nao_restaura_nem_vende():
    c = _conn()
    db.kv_set(c, "positions", [{"t": "EEEE3", "qty": 200, "avg": 8.0, "stop": None, "alvo": None}], user_id="u1")
    pending_orders.criar_venda(c, "u1", "EEEE3", 100)
    _exec(c, _getter(9.0, _ruim()))
    assert len(pending_orders.listar(c, user_id="u1")) == 1
    pos = next(p for p in store.get(c, "positions", user_id="u1") if p["t"] == "EEEE3")
    assert pos["qty"] == 100   # a reserva NÃO foi devolvida
    assert not any(h.get("type") == "VENDA" for h in (store.get(c, "history", user_id="u1") or []))


def test_dois_ciclos_um_warn():
    c = _conn()
    pending_orders.criar_compra(c, "u1", "EEEE3", 100, 10.0)
    e1 = _exec(c, _getter(10.0, _ruim()))
    e2 = _exec(c, _getter(10.0, _ruim()))
    assert len(e1) == 1 and e2 == []
    assert len(pending_orders.listar(c, user_id="u1")) == 1


def test_frescor_ok_executa():
    c = _conn()
    pending_orders.criar_compra(c, "u1", "EEEE3", 100, 10.0)
    ev = _exec(c, _getter(10.0, _ok()))
    assert pending_orders.listar(c, user_id="u1") == []
    assert any(e.get("tag") == "pendente-executada" for e in ev)


def test_sem_chave_frescor_executa_como_antes():
    c = _conn()
    pending_orders.criar_compra(c, "u1", "EEEE3", 100, 10.0)
    ev = _exec(c, _getter(10.0))
    assert pending_orders.listar(c, user_id="u1") == []
    assert any(e.get("tag") == "pendente-executada" for e in ev)


def test_scheduler_ponta_a_ponta_sem_push_e_sem_execucao(monkeypatch):
    c = _conn()
    pending_orders.criar_compra(c, "u1", "EEEE3", 100, 10.0)
    monkeypatch.setattr(agent, "in_market_hours", lambda *a, **k: True)
    monkeypatch.setattr(agent, "kill_switch_on", lambda: False)
    monkeypatch.setattr(agent, "list_server_users", lambda conn: [])

    async def getter(tickers):
        return {t: {"price": 10.0, "source": "brapi", "frescor": _ruim()} for t in tickers}
    pushes = []

    async def notify(uid, title, body, extra=None):
        pushes.append(title)
    asyncio.run(agent.scheduler_loop(c, getter, notify_push=notify, once=True))
    assert pushes == []
    assert agent.LAST_PENDING["executadas"] == 0
    assert len(pending_orders.listar(c, user_id="u1")) == 1
