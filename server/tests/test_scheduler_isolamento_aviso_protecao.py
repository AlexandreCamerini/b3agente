"""Investigação "ordens não estão sendo executadas" — fragilidade latente do
`scheduler_loop`: `_avisar_protecao_sem_operador(conn)` roda SEM try/except
próprio dentro do gate (kill-switch off + pregão aberto), ANTES do bloco de
ordens pendentes e do ciclo por usuário. A varredura
(`list_protecao_sem_operador` -> `agent_params`) fica fora do try por-usuário
da função; uma seção `agent` malformada de UM usuário levanta, cai no
`except Exception: print("[agent] laço")` e PULA pendentes + ciclo de TODOS os
usuários, a cada tick (o heartbeat segue batendo, então o laço parece vivo).

Contrato esperado (regra da casa: "componente novo não derruba o ciclo mais
crítico"): a ordem pendente do usuário B executa mesmo com a seção `agent` de
A corrompida. Mesmo contrato vale para o laço de CICLO por usuário (onde roda
stop/alvo/trailing): o gate de intervalo lê `agent_params` por usuário e um
valor corrompido de A não pode impedir o ciclo de B.
"""
import asyncio
import os
import tempfile

from app import agent, db, pending_orders, store


def _conn():
    return db.connect(os.path.join(tempfile.mkdtemp(), "b3.db"))


def test_agent_malformado_de_um_usuario_nao_trava_pendentes_de_outro(monkeypatch):
    c = _conn()
    store.ensure_defaults(c, user_id="uA")
    store.ensure_defaults(c, user_id="uB")
    # A: Operador desligado + stop armado (entra na varredura de proteção) e
    # campo numérico corrompido (string não conversível) na seção agent.
    db.kv_set(c, "agent", {"serverEnabled": False, "maxOpsDia": "abc"}, user_id="uA")
    db.kv_set(c, "positions", [{"t": "AAAA3", "qty": 100, "avg": 10.0, "stop": 9.0, "alvo": 12.0}],
              user_id="uA")
    # B: ordem pendente de compra legítima.
    pending_orders.criar_compra(c, "uB", "EEEE3", 100, 10.0)
    assert len(pending_orders.listar(c, user_id="uB")) == 1

    monkeypatch.setattr(agent, "in_market_hours", lambda *a, **k: True)
    monkeypatch.setattr(agent, "kill_switch_on", lambda: False)
    monkeypatch.setattr(agent, "list_server_users", lambda conn: [])

    async def getter(tickers):
        return {t: {"price": 10.0, "source": "fake"} for t in tickers}

    asyncio.run(agent.scheduler_loop(c, getter, once=True))

    assert pending_orders.listar(c, user_id="uB") == [], \
        "ordem pendente de B não executou: o laço abortou antes do bloco de pendentes"
    posicoes_b = store.get(c, "positions", user_id="uB")
    assert any(p["t"] == "EEEE3" and p["qty"] == 100 for p in posicoes_b)


def test_agent_corrompido_de_um_usuario_nao_trava_ciclo_de_outro(monkeypatch):
    """Laço de CICLO: `list_server_users` REAL (não monkeypatchado). A está
    habilitado com `maxOpsDia` corrompido (agent_params levanta ValueError);
    B é saudável e habilitado. O ciclo de B tem de rodar."""
    c = _conn()
    store.ensure_defaults(c, user_id="uA")
    store.ensure_defaults(c, user_id="uB")
    db.kv_set(c, "agent", {"serverEnabled": True, "maxOpsDia": "abc"}, user_id="uA")
    db.kv_set(c, "agent", {"serverEnabled": True}, user_id="uB")
    assert set(agent.list_server_users(c)) >= {"uA", "uB"}

    monkeypatch.setattr(agent, "in_market_hours", lambda *a, **k: True)
    monkeypatch.setattr(agent, "kill_switch_on", lambda: False)
    agent.LAST_USER_RUN.pop("uA", None)
    agent.LAST_USER_RUN.pop("uB", None)

    chamados = []

    async def fake_run_cycle_for(conn, uid, *a, **k):
        chamados.append(uid)
        return {"executed": 0, "events": []}

    monkeypatch.setattr(agent, "run_cycle_for", fake_run_cycle_for)

    async def getter(tickers):
        return {t: {"price": 10.0, "source": "fake"} for t in tickers}

    asyncio.run(agent.scheduler_loop(c, getter, once=True))

    assert "uB" in chamados, "ciclo de B não rodou: laço abortou no gate de A"
    assert "uA" not in chamados, "usuário corrompido não deve executar ciclo"
    assert "uB" in agent.LAST_USER_RUN
