"""261209-cot — auditoria de disparo de ordens (2026-12-09), achados A1–A3,
M4 e M9.

Produção provou: a cota da brapi esgotava às 15:15 BRT e, dali ao
fechamento, o ciclo pulava TODAS as posições sem rastro (nenhum log de
servidor, Diário culpando "provável rate-limit", nenhum push). O que estes
testes travam:

  • A1: o stop dispara com o preço do backup (Yahoo), e o evento de venda
    carrega a FONTE estruturada (`fonte`, `fallback`) — rotulada, não
    inventada;
  • A2: posição sem cotação gera evento no Diário com o motivo REAL, linha
    `obslog` warn e push "sem cotação" no máximo 1x por usuário por dia,
    respeitando a classe `protecao`;
  • A3: o laço loga uma linha por tick de pregão;
  • M4: sem cotação, `LAST_USER_RUN` não consome o intervalo do usuário;
  • M9: uma posição corrompida não impede o stop da outra.
"""
import asyncio
import os
import tempfile

import pytest

from app import agent, db, obslog, push, store

from .relogio_pregao import abrir_pregao, injetar_data, QUARTA_ABERTA


@pytest.fixture(autouse=True)
def _pregao(monkeypatch):
    abrir_pregao(monkeypatch)
    injetar_data(monkeypatch, QUARTA_ABERTA)
    agent.LAST_USER_RUN.clear()
    monkeypatch.setattr(agent, "kill_switch_on", lambda: False)
    yield
    agent.LAST_USER_RUN.clear()


def _conn(uid="u1", positions=None, ag=None):
    d = tempfile.mkdtemp(prefix="b3_semcot_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c)
    store.ensure_defaults(c, user_id=uid)
    store.set_config(c, {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"},
                         "appMode": "operador"}, user_id=uid)
    db.kv_set(c, "positions", positions or [], user_id=uid)
    db.kv_set(c, "cash", 100000.0, user_id=uid)
    db.kv_set(c, "agent", {"serverEnabled": True, "autonomous": True, "mode": "executar",
                           "maxOpsDia": 5, **(ag or {})}, user_id=uid)
    db.kv_set(c, "agentLog", [], user_id=uid)
    return c


def _pos(t="PETR4", stop=38.0, alvo=45.0, qty=100, avg=40.0):
    return {"t": t, "qty": qty, "avg": avg, "stop": stop, "alvo": alvo}


async def _sem_cotacao(tickers):
    """Formato do marcador de `candle_provider.get_quotes_exclusive` quando
    nem a brapi nem o backup servem."""
    return {t: {"t": t, "price": None, "change": None, "source": "brapi",
                "motivo": "yahoo_falhou", "motivoBrapi": "orcamento",
                "error": "brapi: orçamento diário da brapi esgotado; Yahoo (backup): HTTP 429"}
            for t in tickers}


def _textos(c, uid="u1"):
    return " | ".join(e.get("text", "") for e in db.kv_get(c, "agentLog", [], user_id=uid))


# --- A1: stop com o preço do backup, fonte rotulada --------------------------
def test_stop_dispara_com_preco_do_backup_e_evento_rotula_a_fonte():
    c = _conn(positions=[_pos()])

    async def backup(tickers):
        return {t: {"t": t, "price": 37.5, "change": -1.0, "source": "yahoo",
                    "fallback": True, "motivoBrapi": "orcamento"} for t in tickers}

    r = asyncio.run(agent.run_cycle_for(c, "u1", backup))
    assert r["executed"] == 1
    venda = next(e for e in r["events"] if e.get("kind") == "buy")
    assert venda["fonte"] == "yahoo" and venda["fallback"] is True
    # o resumo do Diário rotula o uso do backup e o porquê
    textos = _textos(c)
    assert "Yahoo" in textos and "orçamento" in textos
    assert r["fontes"] == {"yahoo": 1}
    c.close()


def test_fonte_primaria_nao_ganha_rotulo_de_backup():
    c = _conn(positions=[_pos()])

    async def brapi_ok(tickers):
        return {t: {"t": t, "price": 37.5, "source": "brapi"} for t in tickers}

    r = asyncio.run(agent.run_cycle_for(c, "u1", brapi_ok))
    venda = next(e for e in r["events"] if e.get("kind") == "buy")
    assert venda["fonte"] == "brapi" and not venda.get("fallback")
    assert "backup" not in _textos(c).lower()
    c.close()


# --- A2: sem cotação nunca some ---------------------------------------------
def test_sem_cotacao_registra_motivo_real_no_diario_e_obslog_warn():
    c = _conn(positions=[_pos()])
    r = asyncio.run(agent.run_cycle_for(c, "u1", _sem_cotacao))
    assert r["semCotacao"] == ["PETR4"]
    textos = _textos(c)
    assert "SEM cotação" in textos and "PETR4" in textos
    assert "orçamento" in textos and "429" in textos
    assert "provável rate-limit" not in textos
    assert "stop/alvo" in textos   # diz o que deixou de ser avaliado
    warns = [e for e in obslog.recent(50, level="warn", cat="agent") if "PETR4" in e["msg"]]
    assert warns, "sem cotação precisa de linha de servidor (A2), não só Diário"
    assert "orcamento" in str(warns[0].get("extra")) or "orçamento" in warns[0]["msg"]
    c.close()


def _espiao_push(monkeypatch):
    enviados = []

    async def fake_send(conn, user_id, title, body, **kw):
        enviados.append({"uid": user_id, "title": title, "body": body, **kw})
        return {"sent": 1, "total": 1, "detalhes": []}

    monkeypatch.setattr(push, "send_to_user", fake_send)
    return enviados


def test_scheduler_push_sem_cotacao_no_maximo_uma_vez_por_dia(monkeypatch):
    c = _conn(positions=[_pos()])
    enviados = _espiao_push(monkeypatch)
    for _ in range(3):
        asyncio.run(agent.scheduler_loop(c, _sem_cotacao, interval_s=1, once=True))
    assert len(enviados) == 1
    p = enviados[0]
    assert p["uid"] == "u1"
    assert "cotação" in p["title"].lower() and "PETR4" in p["body"]
    assert "stop/alvo" in (p["title"] + p["body"])
    c.close()


def test_scheduler_push_sem_cotacao_respeita_classe_protecao(monkeypatch):
    c = _conn(positions=[_pos()])
    db.kv_set(c, "pushPrefs", {"protecao": False}, user_id="u1")
    enviados = _espiao_push(monkeypatch)
    asyncio.run(agent.scheduler_loop(c, _sem_cotacao, interval_s=1, once=True))
    assert enviados == []
    # o Diário segue registrando — preferência de push não apaga o rastro
    assert "SEM cotação" in _textos(c)
    c.close()


def test_scheduler_sem_posicao_sem_preco_nao_manda_push(monkeypatch):
    c = _conn(positions=[_pos()])
    enviados = _espiao_push(monkeypatch)

    async def ok(tickers):
        return {t: {"t": t, "price": 40.0, "source": "brapi"} for t in tickers}

    asyncio.run(agent.scheduler_loop(c, ok, interval_s=1, once=True))
    assert enviados == []
    c.close()


# --- M4: o intervalo não é consumido sem cotação ------------------------------
def test_last_user_run_nao_consumido_quando_falta_cotacao(monkeypatch):
    c = _conn(positions=[_pos()])
    _espiao_push(monkeypatch)
    asyncio.run(agent.scheduler_loop(c, _sem_cotacao, interval_s=1, once=True))
    assert agent.LAST_USER_RUN.get("u1", 0) == 0

    async def ok(tickers):
        return {t: {"t": t, "price": 40.0, "source": "brapi"} for t in tickers}

    asyncio.run(agent.scheduler_loop(c, ok, interval_s=1, once=True))
    assert agent.LAST_USER_RUN.get("u1", 0) > 0
    c.close()


def test_last_user_run_consumido_sem_posicoes():
    """Usuário sem posição não tem o que avaliar: consome o intervalo (senão
    rodaria o ciclo a cada tick sem motivo)."""
    c = _conn(positions=[])
    asyncio.run(agent.scheduler_loop(c, _sem_cotacao, interval_s=1, once=True))
    assert agent.LAST_USER_RUN.get("u1", 0) > 0
    c.close()


# --- A3: uma linha por tick de pregão ------------------------------------------
def test_tick_de_pregao_loga_resumo(monkeypatch):
    c = _conn(positions=[_pos(), _pos("VALE3", stop=50.0, alvo=70.0, avg=60.0)])
    _espiao_push(monkeypatch)

    async def misto(tickers):
        return {"PETR4": {"t": "PETR4", "price": 40.0, "source": "brapi"},
                "VALE3": {"t": "VALE3", "price": None, "motivo": "yahoo_falhou",
                          "motivoBrapi": "orcamento", "error": "sem cotação"}}

    asyncio.run(agent.scheduler_loop(c, misto, interval_s=1, once=True))
    ticks = [e for e in obslog.recent(50, cat="agent") if e["msg"].startswith("tick")]
    assert ticks, "o laço precisa de uma linha por tick de pregão (A3)"
    msg = ticks[0]["msg"] + " " + str(ticks[0].get("extra"))
    assert "usuarios=1" in msg and "posicoes=2" in msg and "semCotacao=1" in msg
    assert "brapi" in msg
    c.close()


# --- M9: uma posição ruim não derruba as outras ---------------------------------
def test_posicao_corrompida_nao_impede_stop_da_outra():
    c = _conn(positions=[{"t": "RUIM3", "qty": "abc", "avg": 10.0, "stop": 9.0, "alvo": 12.0},
                         _pos()])

    async def precos(tickers):
        return {"RUIM3": {"t": "RUIM3", "price": 8.0, "source": "brapi"},
                "PETR4": {"t": "PETR4", "price": 37.5, "source": "brapi"}}

    r = asyncio.run(agent.run_cycle_for(c, "u1", precos))
    assert r["executed"] == 1
    tickers_restantes = [p["t"] for p in db.kv_get(c, "positions", [], user_id="u1")]
    assert "PETR4" not in tickers_restantes
    assert any("RUIM3" in e.get("text", "") and e.get("kind") == "warn" for e in r["events"])
    c.close()
