"""Quick 261209-psh — auditoria de disparo de ordens 2026-12-09, achados A5 e A6.

A5: push que não chega precisa deixar rastro. Antes:
  - `push.send_to_user` voltava ANTES de `_registrar_envio` quando o APNs não
    estava configurado ou a conta não tinha aparelho — o widget de push dizia
    "nenhum envio", como se nada tivesse acontecido;
  - `main._notify` (closure do startup) descartava `{sent,total,detalhes}`;
  - `agent._registrar_push_falho` só contava EXCEÇÃO, que `send_to_user` nunca
    levanta nos casos que importam.
A6: `/api/cycle`, o ciclo imediato e o run-now executavam stop/alvo SEM push —
o laço agendado não repete o aviso porque a posição já foi vendida.

Regra de compatibilidade: espião que devolve `None` (todos os fakes antigos de
`notify_push`) = resultado desconhecido, NÃO conta falha. Só um dict com
`sent == 0` conta. Espiões aqui SÓ COLETAM (ver docstring de test_push_payload).
"""
import asyncio
import os
import pathlib
import tempfile

from app import agent, db, push, store

from .relogio_pregao import abrir_pregao
from .test_execucao_fora_pregao_rotas import _cliente, _registrar, _app_main_isolado  # noqa: F401

_SRC_MAIN = (pathlib.Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")


def _conn():
    d = tempfile.mkdtemp(prefix="b3_push_funil_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c, user_id="u1")
    return c


def _zerar_falhas():
    agent.PUSH_FAIL_TODAY.update(date=None, falhas=0)


# ------------------------------------------------ A5: push.send_to_user
def test_sem_aparelho_registra_historico_com_motivo(monkeypatch):
    c = _conn()
    monkeypatch.setattr(push, "is_configured", lambda: True)
    r = asyncio.run(push.send_to_user(c, "u1", "Stop PETR4", "corpo"))
    assert r["sent"] == 0 and r["total"] == 0
    assert r["detalhes"], "sem aparelho precisa dizer o motivo, não lista vazia"
    h = push.info_for(c, "u1")["ultimos"]
    assert len(h) == 1 and h[0]["titulo"] == "Stop PETR4"
    assert h[0]["enviados"] == 0 and "aparelho" in (h[0]["erro"] or "")


def test_apns_nao_configurado_registra_historico(monkeypatch):
    c = _conn()
    monkeypatch.setattr(push, "is_configured", lambda: False)
    r = asyncio.run(push.send_to_user(c, "u1", "Alvo VALE3", "corpo"))
    assert r["sent"] == 0
    h = push.info_for(c, "u1")["ultimos"]
    assert len(h) == 1 and "não configurado" in (h[0]["erro"] or "")


# ------------------------------------------------ A5: main._notify_push
def test_notify_push_devolve_diagnostico_e_registra_falha(monkeypatch):
    client, m = _cliente(monkeypatch)
    _h, uid = _registrar(client, "a5@push-funil.dev", m=m)
    _zerar_falhas()

    async def fake_send(conn, u, title, body, **kw):
        return {"sent": 0, "total": 0, "detalhes": ["nenhum aparelho registrado nesta conta"]}
    monkeypatch.setattr(m.push, "send_to_user", fake_send)

    r = asyncio.run(m._notify_push(uid, "Stop acionado · PETR4", "corpo", extra={"kind": "operador"}))
    assert r == {"sent": 0, "total": 0, "detalhes": ["nenhum aparelho registrado nesta conta"]}
    # o CONTADOR é de execução do agente e mora em `agent._avisar` (que recebe
    # este dict de volta) — aqui só o rastro, senão a falha contaria 2x.
    assert agent.PUSH_FAIL_TODAY["falhas"] == 0
    log = db.kv_get(m._conn, "agentLog", [], user_id=uid) or []
    warn = [e for e in log if e.get("kind") == "warn" and "NÃO entregue" in e.get("text", "")]
    assert len(warn) == 1
    assert "Stop acionado · PETR4" in warn[0]["text"]
    assert "nenhum aparelho registrado" in warn[0]["text"]


def test_notify_push_entregue_nao_conta_falha(monkeypatch):
    client, m = _cliente(monkeypatch)
    _h, uid = _registrar(client, "a5ok@push-funil.dev", m=m)
    _zerar_falhas()

    async def fake_send(conn, u, title, body, **kw):
        return {"sent": 1, "total": 1, "detalhes": []}
    monkeypatch.setattr(m.push, "send_to_user", fake_send)
    r = asyncio.run(m._notify_push(uid, "T", "B"))
    assert r["sent"] == 1
    assert agent.PUSH_FAIL_TODAY["falhas"] == 0
    log = db.kv_get(m._conn, "agentLog", [], user_id=uid) or []
    assert not [e for e in log if "NÃO entregue" in e.get("text", "")]


def test_notify_push_preserva_kind_do_radar(monkeypatch):
    """Guardião de 260824-i45: a prévia do Radar chama SEM extra e ganha
    `kind=radar` pelo título canônico."""
    client, m = _cliente(monkeypatch)
    _h, uid = _registrar(client, "radar@push-funil.dev", m=m)
    vistos = []

    async def fake_send(conn, u, title, body, **kw):
        vistos.append(kw.get("extra"))
        return {"sent": 1, "total": 1, "detalhes": []}
    monkeypatch.setattr(m.push, "send_to_user", fake_send)
    asyncio.run(m._notify_push(uid, m.skill_ref.PUSH_RADAR["titulo"], "corpo"))
    assert vistos == [{"kind": "radar"}]


# ------------------------------------- A5: agent.push_eventos_executados
_EV_STOP = {"time": "09/12 14:00", "kind": "buy", "t": "PETR4", "tag": "stop",
            "pnl": -250.0, "preco": 37.5, "text": "Proteção simulada: PETR4 vendido (stop)."}


def test_funil_conta_falha_quando_notify_devolve_sent_zero():
    c = _conn()
    _zerar_falhas()

    async def nada_entregue(uid, title, body, extra=None):
        return {"sent": 0, "total": 1, "detalhes": ["x"]}
    res = {"events": [_EV_STOP], "executed": 1, "appMode": "operador"}
    n = asyncio.run(agent.push_eventos_executados(c, "u1", res, nada_entregue))
    assert n == 1
    assert agent.PUSH_FAIL_TODAY["falhas"] == 1


def test_funil_notify_que_devolve_none_nao_conta_falha():
    c = _conn()
    _zerar_falhas()
    coletados = []

    async def espiao(uid, title, body, extra=None):
        coletados.append((title, extra))
    res = {"events": [_EV_STOP, {"kind": "warn", "text": "não é execução"}],
           "executed": 1, "appMode": "operador"}
    n = asyncio.run(agent.push_eventos_executados(c, "u1", res, espiao))
    assert n == 1 and len(coletados) == 1
    assert coletados[0][1] == {"kind": "operador", "t": "PETR4"}
    assert agent.PUSH_FAIL_TODAY["falhas"] == 0


def test_funil_excecao_conta_falha():
    c = _conn()
    _zerar_falhas()

    async def quebra(uid, title, body, extra=None):
        raise RuntimeError("rede")
    res = {"events": [_EV_STOP], "executed": 1, "appMode": "operador"}
    asyncio.run(agent.push_eventos_executados(c, "u1", res, quebra))
    assert agent.PUSH_FAIL_TODAY["falhas"] == 1


def test_funil_sem_execucao_ou_sem_notify_nao_envia():
    c = _conn()
    coletados = []

    async def espiao(uid, title, body, extra=None):
        coletados.append(title)
    assert asyncio.run(agent.push_eventos_executados(c, "u1", {"events": [_EV_STOP], "executed": 0}, espiao)) == 0
    assert asyncio.run(agent.push_eventos_executados(c, "u1", {"events": [_EV_STOP], "executed": 1}, None)) == 0
    assert asyncio.run(agent.push_eventos_executados(c, None, {"events": [_EV_STOP], "executed": 1}, espiao)) == 0
    assert coletados == []


# ------------------------------------------------ A6: rotas de ciclo
def _fake_ciclo_vendeu(m, monkeypatch):
    async def vendeu(*a, **k):
        return {"events": [dict(_EV_STOP)], "executed": 1, "appMode": "operador"}
    monkeypatch.setattr(m.agent_mod, "run_cycle_for", vendeu)


def _espiao_send(m, monkeypatch):
    enviados = []

    async def fake_send(conn, u, title, body, **kw):
        enviados.append({"uid": u, "title": title, "extra": kw.get("extra")})
        return {"sent": 1, "total": 1, "detalhes": []}
    monkeypatch.setattr(m.push, "send_to_user", fake_send)
    return enviados


def test_api_cycle_notifica_stop_executado(monkeypatch):
    """Foreground: o funil roda em task solta (não segura a resposta); aqui o
    helper é aguardado num loop próprio até a task terminar."""
    abrir_pregao(monkeypatch)
    client, m = _cliente(monkeypatch)
    _h, uid = _registrar(client, "a6@push-funil.dev", m=m)
    _fake_ciclo_vendeu(m, monkeypatch)
    enviados = _espiao_send(m, monkeypatch)

    async def _rodar():
        await m._ciclo_com_push(uid, "agendado", push_em_background=True)
        for _ in range(20):
            if enviados:
                break
            await asyncio.sleep(0)
    asyncio.run(_rodar())
    assert len(enviados) == 1
    assert enviados[0]["uid"] == uid and "PETR4" in enviados[0]["title"]
    assert enviados[0]["extra"] == {"kind": "operador", "t": "PETR4"}
    corpo = _SRC_MAIN.split("async def cycle(")[1].split("\n@app.")[0]
    assert '_ciclo_com_push(scope, "agendado", push_em_background=True)' in corpo


def test_ciclo_com_push_imediato_e_manual_notificam(monkeypatch):
    abrir_pregao(monkeypatch)
    client, m = _cliente(monkeypatch)
    _h, uid = _registrar(client, "a6bg@push-funil.dev", m=m)
    _fake_ciclo_vendeu(m, monkeypatch)
    enviados = _espiao_send(m, monkeypatch)
    for origem in ("imediato", "manual"):
        asyncio.run(m._ciclo_com_push(uid, origem))
    assert len(enviados) == 2


def test_rotas_de_ciclo_passam_pelo_funil_unico():
    """Guardião de fonte: os três caminhos fora do laço (imediato, /api/cycle,
    run-now) usam `_ciclo_com_push`; nenhum chama `run_cycle_for` cru."""
    for nome in ("def _disparar_ciclo_imediato", "async def cycle(", "async def agent_run_now"):
        corpo = _SRC_MAIN.split(nome)[1].split("\n@app.")[0].split("\ndef ")[0]
        assert "_ciclo_com_push(" in corpo, nome
        assert "run_cycle_for(" not in corpo, nome
    assert "notify_push=_notify_push" in _SRC_MAIN


def test_ciclo_sem_aparelho_conta_uma_falha_e_deixa_um_warn(monkeypatch):
    """Ponta a ponta do A5 sem espião de send: stop executado, conta sem
    aparelho → 1 falha (não 2) e 1 warn "NÃO entregue" no Diário."""
    abrir_pregao(monkeypatch)
    client, m = _cliente(monkeypatch)
    _h, uid = _registrar(client, "a5e2e@push-funil.dev", m=m)
    _fake_ciclo_vendeu(m, monkeypatch)
    monkeypatch.setattr(m.push, "is_configured", lambda: True)
    _zerar_falhas()
    asyncio.run(m._ciclo_com_push(uid, "manual"))
    assert agent.PUSH_FAIL_TODAY["falhas"] == 1
    log = db.kv_get(m._conn, "agentLog", [], user_id=uid) or []
    assert len([e for e in log if "NÃO entregue" in e.get("text", "")]) == 1
    assert push.info_for(m._conn, uid)["ultimos"][0]["enviados"] == 0


# ------------------------------------------------ A8: frase canônica
def test_protecao_sem_operador_txt_por_modo():
    from app import skill_ref
    op = skill_ref.protecao_sem_operador_txt("operador", "aviso_titulo")
    ed = skill_ref.protecao_sem_operador_txt("educacional", "aviso_titulo")
    assert op and ed and op != ed
    assert skill_ref.protecao_sem_operador_txt("marciano", "aviso_texto") == \
        skill_ref.protecao_sem_operador_txt("educacional", "aviso_texto")
    import pytest
    with pytest.raises(KeyError):
        skill_ref.protecao_sem_operador_txt("operador", "nao-existe")


def test_status_expoe_protecao_sem_operador(monkeypatch):
    """O banner da tela do Operador lê este booleano (A8)."""
    client, m = _cliente(monkeypatch)
    h, uid = _registrar(client, "a8@push-funil.dev", m=m)
    db.kv_set(m._conn, "positions", [{"t": "PETR4", "qty": 100, "avg": 30.0, "stop": 28.0}], user_id=uid)
    db.kv_set(m._conn, "agent", {"serverEnabled": False}, user_id=uid)
    assert client.get("/api/agent/status", headers=h).json()["minhaProtecaoSemOperador"] is True
    db.kv_set(m._conn, "agent", {"serverEnabled": True}, user_id=uid)
    assert client.get("/api/agent/status", headers=h).json()["minhaProtecaoSemOperador"] is False


def test_notify_push_radar_sem_aparelho_nao_gera_warn_no_diario(monkeypatch):
    """A prévia do Radar vai para quase todos — sem aparelho, só histórico e log,
    nunca warn diário no Diário (ruído)."""
    client, m = _cliente(monkeypatch)
    _h, uid = _registrar(client, "radar-sem@push-funil.dev", m=m)
    monkeypatch.setattr(m.push, "is_configured", lambda: True)
    r = asyncio.run(m._notify_push(uid, m.skill_ref.PUSH_RADAR["titulo"], "corpo"))
    assert r["sent"] == 0
    log = db.kv_get(m._conn, "agentLog", [], user_id=uid) or []
    assert not [e for e in log if "NÃO entregue" in e.get("text", "")]
    assert push.info_for(m._conn, uid)["ultimos"][0]["enviados"] == 0


def test_api_cycle_responde_sem_esperar_o_apns(monkeypatch):
    """Foreground: APNs travado não segura a resposta do ciclo (princípio 9)."""
    abrir_pregao(monkeypatch)
    client, m = _cliente(monkeypatch)
    h, _uid = _registrar(client, "a6lento@push-funil.dev", m=m)
    _fake_ciclo_vendeu(m, monkeypatch)
    chamado = []

    async def apns_travado(conn, u, title, body, **kw):
        chamado.append(title)
        await asyncio.Event().wait()   # nunca volta
    monkeypatch.setattr(m.push, "send_to_user", apns_travado)
    r = client.post("/api/cycle", headers=h)
    assert r.status_code == 200, r.text
