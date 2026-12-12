"""R1 (quick 261211-psj, 2026-12-11): o ciclo não executa stop/alvo com cotação
sem carimbo, de pregão anterior ou atrasada.

Incidente: 11/12 10:05:47 o ciclo vendeu 500 RENT3 a 27,16 = fechamento de
10/12. As cotações abaixo trazem `frescor` montado por `frescor.avaliar` (nunca
dict à mão), para o teste não divergir do contrato do getter de produção.
"""
import asyncio
import os
import tempfile
from datetime import datetime, timedelta

import pytest

from app import agent, db, frescor, obslog, push, skill_ref, store, yahoo

from .relogio_pregao import abrir_pregao, injetar_data, QUARTA_ABERTA

AGORA = QUARTA_ABERTA  # 2026-10-14 14:00 BRT


def _ep(dt):
    return int(dt.timestamp())


def fr_ruim():
    return frescor.avaliar(_ep(datetime(2026, 10, 13, 17, 7, tzinfo=AGORA.tzinfo)), AGORA)


def fr_ok(idade_s=120):
    return frescor.avaliar(_ep(AGORA - timedelta(seconds=idade_s)), AGORA)


@pytest.fixture(autouse=True)
def _pregao(monkeypatch):
    abrir_pregao(monkeypatch)
    injetar_data(monkeypatch, AGORA)
    agent.LAST_USER_RUN.clear()
    monkeypatch.setattr(agent, "kill_switch_on", lambda: False)

    async def _sem_rede(*a, **k):   # jobs paralelos do laço (dia-na-bolsa) não vão à rede
        raise RuntimeError("sem rede no teste")
    monkeypatch.setattr(yahoo, "_yfetch", _sem_rede)
    yield
    agent.LAST_USER_RUN.clear()


def _conn(positions=None, ag=None):
    d = tempfile.mkdtemp(prefix="b3_fresc_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c)
    store.ensure_defaults(c, user_id="u1")
    store.set_config(c, {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"},
                         "appMode": "operador"}, user_id="u1")
    db.kv_set(c, "positions", positions if positions is not None else [_pos()], user_id="u1")
    db.kv_set(c, "cash", 100000.0, user_id="u1")
    db.kv_set(c, "agent", {"serverEnabled": True, "autonomous": True, "mode": "executar",
                           "maxOpsDia": 5, **(ag or {})}, user_id="u1")
    db.kv_set(c, "agentLog", [], user_id="u1")
    return c


def _pos(t="PETR4", stop=38.0, alvo=45.0, qty=100, avg=40.0, **kw):
    return {"t": t, "qty": qty, "avg": avg, "stop": stop, "alvo": alvo, **kw}


def _getter(price=37.5, fr="__sem__", fonte="brapi"):
    async def g(tickers):
        out = {}
        for t in tickers:
            q = {"t": t, "price": price, "source": fonte}
            if fr != "__sem__":
                q["frescor"] = fr
            out[t] = q
        return out
    return g


def _run(c, getter):
    return asyncio.run(agent.run_cycle_for(c, "u1", getter))


def _hist(c):
    return db.kv_get(c, "history", [], user_id="u1")


def _marcados(r):
    return [e for e in r["events"] if e.get("naoExecutado")]


# ---- 1: o incidente RENT3 -------------------------------------------------
def test_stop_rompido_com_cotacao_da_vespera_nao_vende():
    c = _conn()
    ops0 = agent._ops_today(db.kv_get(c, "agent", {}, user_id="u1"))
    r = _run(c, _getter(37.5, fr_ruim()))
    assert r["executed"] == 0
    pos = db.kv_get(c, "positions", [], user_id="u1")
    assert [p["t"] for p in pos] == ["PETR4"] and pos[0]["qty"] == 100
    assert db.kv_get(c, "cash", 0, user_id="u1") == 100000.0
    assert not any("VENDA" in str(h).upper() for h in _hist(c))
    assert agent._ops_today(db.kv_get(c, "agent", {}, user_id="u1")) == ops0
    m = _marcados(r)
    assert len(m) == 1
    assert m[0]["naoExecutado"] == {"tipo": "stop", "motivo": "cotacao_atrasada", "t": "PETR4",
                                    "preco": 37.5, "limite": None, "fonte": "brapi"}
    assert "None" not in m[0]["text"] and "anterior ao pregão de hoje" in m[0]["text"]
    assert "segue armado" in m[0]["text"]
    assert r["cotacaoAtrasada"] == ["PETR4"] and r["semCotacao"] == []
    assert r["marcosBarrados"] == ["PETR4"]
    c.close()


def test_sem_server_enabled_warn_sem_marca():
    c = _conn(ag={"serverEnabled": False})
    r = _run(c, _getter(37.5, fr_ruim()))
    assert r["executed"] == 0 and _marcados(r) == []
    assert any("segue armado" in e.get("text", "") for e in r["events"])
    c.close()


def test_sem_carimbo_barra():
    c = _conn()
    r = _run(c, _getter(37.5, frescor.avaliar(None, AGORA)))
    assert r["executed"] == 0
    assert "não informou o horário" in " ".join(e.get("text", "") for e in r["events"])
    c.close()


def test_dedupe_e_resumo_nao_diz_nenhum_stop_atingido():
    c = _conn()
    r1 = _run(c, _getter(37.5, fr_ruim()))
    r2 = _run(c, _getter(37.5, fr_ruim()))
    assert len([e for e in r1["events"] if "segue armado" in e.get("text", "")]) == 1
    assert [e for e in r2["events"] if "segue armado" in e.get("text", "")] == []
    txt2 = " ".join(e.get("text", "") for e in r2["events"])
    assert "cotação fora do pregão atual/atrasada" in txt2
    assert "Nenhum stop/alvo atingido" not in txt2
    assert any(e.get("kind") == "warn" and "cotação fora do pregão atual" in e.get("text", "")
               for e in r2["events"])
    c.close()


def test_cotacao_atrasada_sem_marco_tocado_resume_sem_barrar():
    c = _conn()
    r = _run(c, _getter(41.0, fr_ruim()))   # entre stop e alvo
    assert r["executed"] == 0 and r["cotacaoAtrasada"] == ["PETR4"]
    assert r["marcosBarrados"] == []
    txt = " ".join(e.get("text", "") for e in r["events"])
    assert "Nenhum stop/alvo atingido" not in txt
    c.close()


def test_frescor_ruim_nao_ajusta_alvo_nem_trailing(monkeypatch):
    chamadas = []
    orig = store.set_position
    monkeypatch.setattr(store, "set_position", lambda *a, **k: chamadas.append((a, k)) or orig(*a, **k))
    # alvo batido com alvoDinamico ligado: o alvo não estende
    c = _conn(positions=[_pos(stop=38.0, alvo=45.0)], ag={"alvoDinamico": True})
    _run(c, _getter(46.0, fr_ruim()))
    assert not [k for a, k in chamadas if k.get("alvo") is not None]
    # trailing percentual ligado: o stop não sobe
    chamadas.clear()
    c2 = _conn(positions=[_pos(stop=38.0, alvo=60.0)], ag={"trailing": True, "trailingPct": 3})
    _run(c2, _getter(50.0, fr_ruim()))
    assert not [k for a, k in chamadas if k.get("stop") is not None]
    assert db.kv_get(c2, "positions", [], user_id="u1")[0]["stop"] == 38.0
    # controle: com frescor ok o trailing sobe o stop (prova que o teste enxerga o efeito)
    c3 = _conn(positions=[_pos(stop=38.0, alvo=60.0)], ag={"trailing": True, "trailingPct": 3})
    _run(c3, _getter(50.0, fr_ok()))
    assert db.kv_get(c3, "positions", [], user_id="u1")[0]["stop"] > 38.0


def test_gate_vem_antes_do_lastro():
    c = _conn(positions=[_pos(qtyTravada=100)])
    r = _run(c, _getter(37.5, fr_ruim()))
    assert [e["naoExecutado"]["motivo"] for e in _marcados(r)] == ["cotacao_atrasada"]
    assert not any("lastro" in e.get("text", "") for e in r["events"])
    c.close()


def test_gate_vem_antes_do_teto_diario():
    c = _conn(ag={"maxOpsDia": 1})
    db.kv_set(c, "agent", {**db.kv_get(c, "agent", {}, user_id="u1"),
                           "opsToday": {"data": agent._today(), "n": 1}}, user_id="u1")
    r = _run(c, _getter(37.5, fr_ruim()))
    assert [e["naoExecutado"]["motivo"] for e in _marcados(r)] == ["cotacao_atrasada"]
    c.close()


def test_modo_sinalizar_barra_sem_marca_e_sem_sinal_com_dado_velho():
    c = _conn(ag={"mode": "sinalizar"})
    r = _run(c, _getter(37.5, fr_ruim()))
    assert _marcados(r) == []
    txt = " ".join(e.get("text", "") for e in r["events"])
    assert "Sinal do agente" not in txt and "segue armado" in txt
    c.close()


# ---- 7/8: execução normal --------------------------------------------------
def test_frescor_ok_vende_e_registra_carimbo_no_evento():
    c = _conn()
    r = _run(c, _getter(37.5, fr_ok(120)))
    assert r["executed"] == 1
    v = next(e for e in r["events"] if e.get("kind") == "buy")
    assert v["idadeCotacaoS"] == 120 and v["asOf"].endswith("-03:00")
    assert v["text"].startswith("Proteção simulada: PETR4 vendido (stop atingido) a R$ 37,50.")
    c.close()


def test_cotacao_sem_chave_frescor_mantem_comportamento_antigo():
    """D-4: o getter de produção SEMPRE anexa `frescor` (guardião em
    test_frescor_getter.py); cotação sem a chave é legado de teste."""
    c = _conn()
    r = _run(c, _getter(37.5))
    assert r["executed"] == 1
    v = next(e for e in r["events"] if e.get("kind") == "buy")
    assert "asOf" not in v
    c.close()


# ---- 9: scheduler -----------------------------------------------------------
def _espiao_push(monkeypatch):
    enviados = []

    async def fake_send(conn, user_id, title, body, **kw):
        enviados.append({"uid": user_id, "title": title, "body": body, **kw})
        return {"sent": 1, "total": 1, "detalhes": []}
    monkeypatch.setattr(push, "send_to_user", fake_send)
    return enviados


def test_scheduler_marco_barrado_nao_consome_intervalo_nem_chama_sem_cotacao(monkeypatch):
    c = _conn()
    _espiao_push(monkeypatch)
    chamou = []

    async def _spy(*a, **k):
        chamou.append(1)
    monkeypatch.setattr(agent, "_push_sem_cotacao", _spy)
    asyncio.run(agent.scheduler_loop(c, _getter(37.5, fr_ruim()), interval_s=1, once=True))
    assert agent.LAST_USER_RUN.get("u1", 0) == 0 and chamou == []
    ticks = [e for e in obslog.recent(50, cat="agent") if e["msg"].startswith("tick")]
    assert ticks and "atrasadas=1" in ticks[0]["msg"] and ticks[0]["level"] == "warn"
    c.close()


def test_scheduler_cotacao_atrasada_sem_marco_tocado_consome_intervalo(monkeypatch):
    """Review do plan-checker (W3): com o Yahoo como backup quase toda posição
    fica 'atrasada'; só o marco efetivamente barrado devolve o intervalo, senão
    todo usuário fica no ciclo de 5 min."""
    c = _conn()
    _espiao_push(monkeypatch)
    asyncio.run(agent.scheduler_loop(c, _getter(41.0, fr_ruim()), interval_s=1, once=True))
    assert agent.LAST_USER_RUN.get("u1", 0) > 0
    ticks = [e for e in obslog.recent(50, cat="agent") if e["msg"].startswith("tick")]
    assert "atrasadas=1" in ticks[0]["msg"]
    c.close()


# ---- 10: push ---------------------------------------------------------------
def test_push_cotacao_atrasada_uma_vez_por_dia(monkeypatch):
    c = _conn()
    col = []

    async def notify(uid, title, body, extra=None):
        col.append({"title": title, "body": body})
    r = _run(c, _getter(37.5, fr_ruim()))
    assert asyncio.run(agent.push_eventos_executados(c, "u1", r, notify)) == 1
    assert col[0]["title"] == skill_ref.push_titulo("operador", "stop-nao-executado", "PETR4")
    assert col[0]["body"] == skill_ref.push_corpo_nao_executado(
        "operador", "stop", "cotacao_atrasada", {"preco": 37.5, "limite": None}, "x")
    assert "atrasad" in col[0]["body"] and len(col[0]["body"]) <= 110
    r2 = _run(c, _getter(37.5, fr_ruim()))
    assert asyncio.run(agent.push_eventos_executados(c, "u1", r2, notify)) == 0
    # dia seguinte: envia de novo
    monkeypatch.setattr(agent, "_today", lambda: "2099-01-01")
    r3 = _run(c, _getter(37.5, fr_ruim()))
    assert asyncio.run(agent.push_eventos_executados(c, "u1", r3, notify)) == 1


def test_agent_continua_com_duas_chamadas_push_titulo():
    import pathlib
    src = (pathlib.Path(agent.__file__)).read_text()
    assert src.count("skill_ref.push_titulo(") == 2


def test_cotacao_atrasada_nao_devolve_intervalo_do_usuario():
    # Revisão adversarial 261211-psj: "cotacao_atrasada" (dado válido porém velho) barra o
    # marco mas NÃO entra em `marcosBarrados` — senão o laço re-roda a cada 300 s e gasta cota.
    c = _conn()
    fr = frescor.avaliar(int((AGORA - timedelta(seconds=2000)).timestamp()), AGORA)
    assert fr["motivo"] == "cotacao_atrasada"
    r = _run(c, _getter(37.5, fr))
    assert r["executed"] == 0 and r["cotacaoAtrasada"] == ["PETR4"]
    assert r["marcosBarrados"] == []
    assert any("segue armado" in e.get("text", "") for e in r["events"])
    c.close()
