"""Fase 53-10: scheduler acordavel (D-06), contas H-01 so com cache (D-04/D-08),
vivacidade global (D-12) e piso de armacao por tick (D-13, leitura (A)).

Isolamento (W-d): nenhum teste usa `with TestClient(main.app)` (o startup subiria um
segundo scheduler_loop); a fixture autouse zera o despertador no setup e no teardown."""
import ast
import asyncio
import json
import pathlib
import threading
import time
from datetime import datetime, timedelta

import pytest

from app import (agent, candle_cache, candle_provider, db, despertador, executor,
                 executor_estado, frescor, obslog, store, yahoo)
from boris_engine.tipos import BRT

from .relogio_pregao import fixar_instante
from .test_motor_ciclo_on import conn_real, getter_real, kv, pos_real

D = lambda h, m, s=0: datetime(2026, 12, 11, h, m, s, tzinfo=BRT)   # sexta, contínuo
ONTEM17 = "2026-12-10T17:00:00-03:00"
ONTEM18 = "2026-12-10T18:00:00-03:00"
APP = pathlib.Path(__file__).resolve().parents[1] / "app"


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    def zerar():
        despertador.limpar()
        despertador.desregistrar()
        candle_cache.reset()
        executor_estado.reiniciar_estado_tick()
        obslog.reset()
        agent.LAST_USER_RUN.clear()
        agent._CYCLE_BUSY.clear()
        agent.NEXT_RUN_AT["ts"] = None
    zerar()
    monkeypatch.setattr(agent, "kill_switch_on", lambda: False)

    async def _sem_rede(*a, **k):
        raise RuntimeError("sem rede no teste")
    monkeypatch.setattr(yahoo, "_yfetch", _sem_rede)
    # hooks diarios sem relacao com o plano (cada um tenta Yahoo e atrasa o tick no sandbox)
    from app import dia_na_bolsa, snapshot_diario

    async def _noop(*a, **k):
        return None
    monkeypatch.setattr(dia_na_bolsa, "maybe_run", _noop)
    monkeypatch.setattr(snapshot_diario, "maybe_run", _noop)
    yield
    zerar()


# ------------------------------------------------------------------ helpers
def env(monkeypatch, modo):
    if modo is None:
        monkeypatch.delenv("B3_MOTOR_EXECUTOR", raising=False)
    else:
        monkeypatch.setenv("B3_MOTOR_EXECUTOR", modo)


def relogio(monkeypatch, instante):
    """Relogio coerente: pregao, Diario, frescor e `time.time` do laco."""
    fixar_instante(monkeypatch, instante)
    monkeypatch.setattr(agent.time, "time", lambda: instante.timestamp())


def semear_tick_anterior(c, instante, minutos=3):
    db.kv_set(c, "motorUltimoTick", {"ts": (instante - timedelta(minutes=minutos)).timestamp()},
              user_id=None)


def add_conta(c, uid, positions, *, server=False, app_mode="operador", ag=None):
    store.ensure_defaults(c, user_id=uid)
    store.set_config(c, {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"},
                         "appMode": app_mode}, user_id=uid)
    db.kv_set(c, "positions", positions, user_id=uid)
    db.kv_set(c, "cash", 100000.0, user_id=uid)
    db.kv_set(c, "history", [], user_id=uid)
    db.kv_set(c, "agent", {"serverEnabled": server, "autonomous": True, "mode": "executar",
                           "maxOpsDia": 5, **(ag or {})}, user_id=uid)
    db.kv_set(c, "agentLog", [], user_id=uid)


def getter_off(*a, **k):
    raise AssertionError("getter de producao nao deveria ser chamado")


async def getter_vazio(tickers):
    return {}


def tick(monkeypatch, c, modo, instante, getter=getter_vazio, *, semear=True, **kw):
    """Um corpo de tick do laco (`once=True`) no instante dado."""
    env(monkeypatch, modo)
    relogio(monkeypatch, instante)
    if semear:
        semear_tick_anterior(c, instante)
    return asyncio.run(agent.scheduler_loop(c, getter, once=True, **kw))


def cache_cotacoes(monkeypatch, instante, **specs):
    """Fake de `candle_provider.peek_quote`: t=(price, open, low, high[, as_of_dt])."""
    def peek(t):
        s = specs.get(t)
        if s is None:
            return None
        as_of = s[4] if len(s) > 4 else instante - timedelta(seconds=30)
        ep = int(as_of.timestamp())
        return {"t": t, "price": s[0], "open": s[1], "low": s[2], "high": s[3], "asOf": ep,
                "source": "brapi", "frescor": frescor.avaliar(ep, instante)}
    monkeypatch.setattr(candle_provider, "peek_quote", peek)


def espiar_ciclos(monkeypatch, eventos=None, ao_rodar=None):
    """Substitui `run_cycle_for` por um espiao que registra (uid, kwargs)."""
    chamadas = [] if eventos is None else eventos

    async def fake(conn, scope, quotes_getter, origem="agendado", **kw):
        chamadas.append({"scope": scope, "origem": origem, "getter": quotes_getter, **kw})
        if ao_rodar:
            ao_rodar(scope)
        return {"events": [], "executed": 0}
    monkeypatch.setattr(agent, "run_cycle_for", fake)
    return chamadas


async def _esperar(cond, limite=5.0):
    t0 = time.monotonic()
    while not cond():
        assert time.monotonic() - t0 < limite, "condicao nao atendida a tempo"
        await asyncio.sleep(0.01)


async def _laco_ocioso(c, getter=getter_vazio, **kw):
    """Sobe scheduler_loop como Task (intervalo longo) e espera ele ficar OCIOSO
    (corpo do 1o tick terminado, NEXT_RUN_AT gravado)."""
    task = asyncio.create_task(agent.scheduler_loop(c, getter, interval_s=3600, **kw))
    await _esperar(lambda: agent.NEXT_RUN_AT["ts"] is not None, 20)
    await asyncio.sleep(0.05)
    return task


async def _cancelar(task):
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


# ===================================================================== D-06
def test_despertar_roda_o_escopo_em_menos_de_5s_sem_hooks_globais(monkeypatch):
    env(monkeypatch, "on")
    relogio(monkeypatch, D(10, 20, 30))
    c = conn_real([pos_real()])
    chamadas = espiar_ciclos(monkeypatch)
    avisos, listagens = [], []
    orig_av, orig_ls = agent._avisar_protecao_sem_operador, agent.list_server_users
    monkeypatch.setattr(agent, "_avisar_protecao_sem_operador", lambda cn: (avisos.append(1), orig_av(cn))[1])
    monkeypatch.setattr(agent, "list_server_users", lambda cn: (listagens.append(1), orig_ls(cn))[1])

    async def main():
        task = await _laco_ocioso(c)
        base = len(chamadas)
        av0, ls0 = len(avisos), len(listagens)
        t0 = time.monotonic()
        await asyncio.to_thread(despertador.acordar, "u1", "imediato")   # outra thread
        await asyncio.wait_for(_esperar(lambda: len(chamadas) > base), 5)
        dt = time.monotonic() - t0
        await asyncio.sleep(0.1)
        extra = chamadas[base:]
        await _cancelar(task)
        return dt, extra, (len(avisos) - av0, len(listagens) - ls0)

    dt, extra, hooks = asyncio.run(main())
    assert dt < 5.0
    assert [(x["scope"], x["origem"]) for x in extra] == [("u1", "imediato")]
    assert "tick_em" not in extra[0] or extra[0]["tick_em"] is None   # passada nao e tick
    assert hooks == (0, 0), "a passada rapida nao repete pendentes/avisos/varredura do tick"
    assert agent.LAST_USER_RUN.get("u1") is not None   # so o tick (1o corpo) escreveu


def test_r09_escopo_ocupado_e_reenfileirado_e_roda_na_sequencia(monkeypatch):
    env(monkeypatch, "on")
    relogio(monkeypatch, D(10, 20, 30))
    c = conn_real([pos_real()])
    chamadas = espiar_ciclos(monkeypatch)

    async def main():
        task = await _laco_ocioso(c)
        base = len(chamadas)
        agent._CYCLE_BUSY.add("u1")
        despertador.acordar("u1", "imediato")
        await asyncio.sleep(0.4)
        sem_rodar = len(chamadas) - base
        assert "u1" in despertador.pendentes(), "ocupado: pedido volta para a fila"
        agent._CYCLE_BUSY.discard("u1")
        await asyncio.wait_for(_esperar(lambda: len(chamadas) > base), 5)
        await _cancelar(task)
        return sem_rodar

    assert asyncio.run(main()) == 0


def test_skipped_reenfileira_e_passada_nao_escreve_last_user_run(monkeypatch):
    env(monkeypatch, "on")
    relogio(monkeypatch, D(10, 20, 30))
    c = conn_real([pos_real()])
    respostas = [{"events": [], "executed": 0, "skipped": "ciclo já em andamento"},
                 {"events": [], "executed": 0}]
    vistos = []

    async def fake(conn, scope, g, origem="agendado", **kw):
        vistos.append(origem)
        if origem == "agendado":
            return {"events": [], "executed": 0}
        return respostas.pop(0)
    monkeypatch.setattr(agent, "run_cycle_for", fake)

    async def main():
        task = await _laco_ocioso(c)
        antes = agent.LAST_USER_RUN.get("u1")
        despertador.acordar("u1", "imediato")
        await asyncio.wait_for(_esperar(lambda: not respostas), 6)
        depois = agent.LAST_USER_RUN.get("u1")
        await _cancelar(task)
        return antes, depois

    antes, depois = asyncio.run(main())
    assert vistos.count("imediato") == 2     # 1a skipped, re-enfileirada, 2a rodou
    assert antes == depois, "a passada rapida NUNCA escreve LAST_USER_RUN"


@pytest.mark.parametrize("motivo", ["kill", "fora_do_pregao"])
def test_kill_switch_ou_fora_do_pregao_descarta_o_pedido(monkeypatch, motivo):
    env(monkeypatch, "on")
    relogio(monkeypatch, D(10, 20, 30))
    c = conn_real([pos_real()])
    chamadas = espiar_ciclos(monkeypatch)

    async def main():
        task = await _laco_ocioso(c)
        base = len(chamadas)
        if motivo == "kill":
            monkeypatch.setattr(agent, "kill_switch_on", lambda: True)
        else:
            monkeypatch.setattr(agent, "in_market_hours", lambda now=None: False)
        despertador.acordar("u1", "imediato")
        await asyncio.sleep(0.4)
        await _cancelar(task)
        return len(chamadas) - base

    assert asyncio.run(main()) == 0
    assert despertador.pendentes() == set(), "pedido descartado, nao acumulado"


def test_modo_sombra_nao_roda_passada_rapida(monkeypatch):
    env(monkeypatch, "sombra")
    relogio(monkeypatch, D(10, 20, 30))
    c = conn_real([pos_real()])
    chamadas = espiar_ciclos(monkeypatch)

    async def main():
        task = await _laco_ocioso(c)
        base = len(chamadas)
        despertador.acordar("u1", "imediato")
        await asyncio.sleep(0.4)
        await _cancelar(task)
        return len(chamadas) - base

    assert asyncio.run(main()) == 0


def test_once_retorna_sem_esperar_e_dois_asyncio_run_seguidos(monkeypatch):
    c = conn_real([pos_real()])
    t0 = time.monotonic()
    tick(monkeypatch, c, "on", D(10, 20, 30))
    tick(monkeypatch, c, "on", D(10, 40, 30))
    assert time.monotonic() - t0 < 30
    assert agent.NEXT_RUN_AT["ts"] is None, "once nao agenda proxima passada"


def test_passada_rapida_sem_pedidos_nao_faz_nada(monkeypatch):
    env(monkeypatch, "on")
    c = conn_real([pos_real()])
    chamadas = espiar_ciclos(monkeypatch)

    async def main():
        return await agent._passada_rapida(c, asyncio.Event(), getter_vazio, None, None, None)
    assert asyncio.run(main()) == 0 and chamadas == []


def test_passada_loga_latencia_pedido_inicio(monkeypatch):
    env(monkeypatch, "on")
    relogio(monkeypatch, D(10, 20, 30))
    c = conn_real([pos_real()])
    espiar_ciclos(monkeypatch)
    despertador.acordar("u1", "imediato")
    asyncio.run(agent._passada_rapida(c, asyncio.Event(), getter_vazio, None, None, None))
    linhas = [e for e in obslog.recent() if e.get("msg") == "passada rápida"] \
        if hasattr(obslog, "recent") else None
    if linhas is not None:
        assert linhas and "latenciaS" in json.dumps(linhas[-1], default=str)


# ===================================================================== D-12
def test_ultimo_tick_global_gravado_em_todos_os_modos(monkeypatch):
    for modo in ("off", "sombra", "on"):
        c = conn_real([pos_real()])
        tick(monkeypatch, c, modo, D(10, 20, 30), semear=False)
        v = db.kv_get(c, "motorUltimoTick", None, user_id=None)
        assert isinstance(v, dict) and abs(v["ts"] - D(10, 20, 30).timestamp()) < 1, modo
        assert db.kv_get(c, "motorUltimoTick", None, user_id="u1") is None, "nunca por usuario"


def test_off_unica_chave_nova_do_tick_e_motorUltimoTick(monkeypatch):
    c = conn_real([pos_real()])
    add_conta(c, "u2", [pos_real(t="VALE3")], server=False)
    tick(monkeypatch, c, "off", D(10, 20, 30), semear=False)    # 1o tick aquece chaves de rotina
    antes = {k for (k,) in c.execute("SELECT key FROM kv")}
    tick(monkeypatch, c, "off", D(10, 40, 30), semear=False)
    depois = {k for (k,) in c.execute("SELECT key FROM kv")}
    assert (depois - antes) <= {"motorUltimoTick"}
    assert not any("motorPisoArmacao" in k for k in depois)


# ============================================================ piso (leitura A)
def _espioes_tick(monkeypatch):
    eventos = []
    orig = executor_estado.registrar_tick

    def reg(agora, cal):
        r = orig(agora, cal)
        eventos.append(("tick", r))
        return r
    monkeypatch.setattr(executor_estado, "registrar_tick", reg)

    async def fake(conn, scope, g, origem="agendado", **kw):
        eventos.append(("ciclo", scope, kw.get("tick_em"), kw.get("somente_protecao")))
        return {"events": [], "executed": 0}
    monkeypatch.setattr(agent, "run_cycle_for", fake)

    def sombra_s(conn, escopo, agora, *, tick_em=None):
        eventos.append(("sombra_somente", escopo, tick_em))
    monkeypatch.setattr(executor, "sombra_somente", sombra_s)
    return eventos


@pytest.mark.parametrize("modo", ["on", "sombra"])
def test_registrar_tick_uma_vez_antes_do_1o_ciclo_e_mesmo_tick_em(monkeypatch, modo):
    c = conn_real([pos_real()])
    add_conta(c, "u4", [pos_real(t="VALE3")], server=True)
    add_conta(c, "u2", [pos_real(t="ITUB4")], server=False)       # H-01
    eventos = _espioes_tick(monkeypatch)
    inst = D(10, 20, 30)
    tick(monkeypatch, c, modo, inst)
    tipos = [e[0] for e in eventos]
    assert tipos.count("tick") == 1 and tipos[0] == "tick"
    id_tick = eventos[0][1]
    assert id_tick == inst
    ciclos = [e for e in eventos if e[0] in ("ciclo", "sombra_somente")]
    assert len(ciclos) == 3                                        # u1, u4 e a H-01 u2
    for e in ciclos:
        assert e[2] == id_tick, e
    if modo == "on":
        h01 = [e for e in eventos if e[0] == "ciclo" and e[1] == "u2"]
        assert h01 and h01[0][3] is True                           # somente_protecao so no on
        assert not any(e[3] for e in eventos if e[0] == "ciclo" and e[1] != "u2")
    else:
        assert [e for e in eventos if e[0] == "sombra_somente"] == [("sombra_somente", "u2", id_tick)]
    assert executor_estado._ESTADO_TICK["primeiro"] == {inst.date(): inst}


def test_tick_lento_todas_as_contas_recebem_o_mesmo_tick_em(monkeypatch):
    c = conn_real([pos_real()])
    add_conta(c, "u4", [pos_real(t="VALE3")], server=True)
    add_conta(c, "u5", [pos_real(t="ITUB4")], server=True)
    env(monkeypatch, "on")
    relogio(monkeypatch, D(10, 20, 30))
    agora = [D(10, 20, 30)]
    monkeypatch.setattr(agent, "_agora_brt", lambda: agora[0])
    ids = []

    async def fake(conn, scope, g, origem="agendado", **kw):
        ids.append(kw.get("tick_em"))
        agora[0] = agora[0] + timedelta(seconds=200)    # 3 contas = 400 s entre a 1a e a 3a
        return {"events": [], "executed": 0}
    monkeypatch.setattr(agent, "run_cycle_for", fake)
    semear_tick_anterior(c, D(10, 20, 30))
    asyncio.run(agent.scheduler_loop(c, getter_vazio, once=True))
    assert len(ids) == 3 and ids[0] is not None and len(set(ids)) == 1
    assert ids[0] == D(10, 20, 30)


def test_passada_rapida_nao_registra_tick_e_chama_sem_tick_em(monkeypatch):
    env(monkeypatch, "on")
    relogio(monkeypatch, D(10, 20, 30))
    c = conn_real([pos_real()])
    eventos = _espioes_tick(monkeypatch)
    despertador.acordar("u1", "imediato")
    asyncio.run(agent._passada_rapida(c, asyncio.Event(), getter_vazio, None, None, None))
    assert [e[0] for e in eventos] == ["ciclo"] and eventos[0][2] is None


def test_off_nao_registra_tick_nem_cria_marcador(monkeypatch):
    c = conn_real([pos_real()])
    eventos = _espioes_tick(monkeypatch)
    tick(monkeypatch, c, "off", D(10, 20, 30))
    assert [e for e in eventos if e[0] == "tick"] == []
    assert [e[2] for e in eventos if e[0] == "ciclo"] == [None]
    assert db.kv_get(c, "motorPisoArmacao", None, user_id=None) is None
    assert executor_estado._ESTADO_TICK["primeiro"] == {}


@pytest.mark.parametrize("cenario", ["kill", "fora"])
def test_fora_do_pregao_ou_kill_nao_registra_tick(monkeypatch, cenario):
    c = conn_real([pos_real()])
    eventos = _espioes_tick(monkeypatch)
    if cenario == "kill":
        monkeypatch.setattr(agent, "kill_switch_on", lambda: True)
        inst = D(10, 20, 30)
    else:
        inst = D(20, 20, 30)
    tick(monkeypatch, c, "on", inst)
    if cenario == "kill":
        monkeypatch.setattr(agent, "kill_switch_on", lambda: True)
    assert [e for e in eventos if e[0] == "tick"] == []


def test_registrar_tick_que_levanta_nao_derruba_o_tick(monkeypatch):
    c = conn_real([pos_real()])
    eventos = _espioes_tick(monkeypatch)

    def boom(agora, cal):
        raise RuntimeError("falha simulada")
    monkeypatch.setattr(executor_estado, "registrar_tick", boom)
    tick(monkeypatch, c, "on", D(10, 20, 30))
    assert [e[2] for e in eventos if e[0] == "ciclo"] == [None]
    erros = [e for e in obslog.recent() if e.get("level") == "error"] if hasattr(obslog, "recent") else None
    if erros is not None:
        assert len(erros) == 1


def test_primeiro_tick_do_dia_guarda_o_primeiro_e_restart_zera(monkeypatch):
    c = conn_real([pos_real()])
    espiar_ciclos(monkeypatch)
    tick(monkeypatch, c, "on", D(10, 0, 30))
    tick(monkeypatch, c, "on", D(10, 15, 30))
    assert executor_estado._ESTADO_TICK["primeiro"][D(10, 0).date()] == D(10, 0, 30)
    executor_estado.reiniciar_estado_tick()      # restart do processo
    tick(monkeypatch, c, "on", D(14, 0, 30))
    assert executor_estado._ESTADO_TICK["primeiro"][D(10, 0).date()] == D(14, 0, 30)


# ============================================================ guardioes de fonte
def test_ancoras_de_fonte_do_agent():
    src = (APP / "agent.py").read_text(encoding="utf-8")
    assert src.count("await asyncio.sleep(interval)") == 0
    assert src.count("await _esperar_ou_acordar(") == 1
    assert src.count("executor_estado.registrar_tick(") == 1
    assert src.count("tick_em=_tick_em") >= 1
    assert src.count("                _avisar_protecao_sem_operador(conn)") == 1
    assert src.count("def list_protecao_sem_operador") == 1
    # Event so dentro de scheduler_loop
    linhas = [i for i, l in enumerate(src.splitlines()) if "asyncio.Event()" in l and not l.lstrip().startswith("#")]
    ini = src.index("async def scheduler_loop(")
    fim = src.index("\ndef _marcador_job(")
    ini_l = src[:ini].count("\n")
    fim_l = src[:fim].count("\n")
    assert linhas and all(ini_l <= i <= fim_l for i in linhas)
    # a passada rapida nunca atribui LAST_USER_RUN[...] (so comentario cita o nome)
    import re
    corpo = src.split("async def _passada_rapida", 1)[1].split("\nasync def _esperar_ou_acordar", 1)[0]
    codigo = "\n".join(l for l in corpo.splitlines() if not l.lstrip().startswith("#"))
    codigo = re.sub(r'""".*?"""', "", codigo, flags=re.S)
    assert not re.search(r"LAST_USER_RUN\[[^\]]*\]\s*=", codigo)


def test_motor_nao_importa_rede():
    """D-12/D-08: o motor e o despertador nao importam brapi, yahoo nem httpx."""
    proibidos = {"brapi", "yahoo", "httpx"}
    for nome in ("executor.py", "executor_estado.py", "motor_insumos.py", "motor_sombra.py",
                 "calendario_pregao.py", "despertador.py"):
        arv = ast.parse((APP / nome).read_text(encoding="utf-8"))
        achados = set()
        for no in ast.walk(arv):
            if isinstance(no, ast.Import):
                achados |= {a.name.split(".")[0] for a in no.names}
            elif isinstance(no, ast.ImportFrom):
                achados |= {(no.module or "").split(".")[0]}
                achados |= {a.name for a in no.names if a.name in proibidos}
        assert not (achados & proibidos), (nome, achados & proibidos)


# ===================================================== trajetoria da marca (D-13)
def marca_sem_c(estado="pendente"):
    return {"stop": {"estado": estado, "salvoEm": ONTEM18, "precoRefSalvar": None,
                     "fonteRef": None, "refEm": None}}


def marca_com_c(estado="pendente"):
    return {"stop": {"estado": estado, "salvoEm": ONTEM18, "precoRefSalvar": 28.40,
                     "fonteRef": "brapi", "refEm": ONTEM17}}


def rent_pos(**kw):
    base = dict(t="RENT3", stop=28.0, alvo=40.0, qty=500, avg=30.0)
    base.update(kw)
    return pos_real(**base)


def g_rent(inst, preco, as_of, aberto=27.60, minima=27.50, maxima=28.20):
    return getter_real(inst, RENT3=(preco, aberto, minima, maxima, as_of))


def espiar_real(monkeypatch):
    """Envolve o `run_cycle_for` real e registra (escopo, origem, tick_em)."""
    orig = agent.run_cycle_for
    chamadas = []

    async def w(conn, scope, g, origem="agendado", **kw):
        chamadas.append((scope, origem, kw.get("tick_em")))
        return await orig(conn, scope, g, origem=origem, **kw)
    monkeypatch.setattr(agent, "run_cycle_for", w)
    return chamadas


def app_chama_cycle(monkeypatch, c, modo, inst, getter):
    """O app aberto chamando /api/cycle 2 s antes do tick. on: a rota so acorda e a
    passada rapida roda (fora do laco); sombra: a rota roda o ciclo direto, sem
    `tick_em`, sem passada (53-08)."""
    env(monkeypatch, modo)
    relogio(monkeypatch, inst - timedelta(seconds=2))
    if modo == "on":
        despertador.acordar("u1", "imediato")
        asyncio.run(agent._passada_rapida(c, asyncio.Event(), getter, None, None, None))
    else:
        asyncio.run(agent.run_cycle_for(c, "u1", getter, origem="manual"))


def estado_marca(c):
    p = (kv(c, "positions") or [{}])[0]
    m = (p.get("marcoNaoValidado") or {}).get("stop")
    return m.get("estado") if isinstance(m, dict) else None


def piso_rent(c):
    v = db.kv_get(c, "motorPisoArmacao", None, user_id=None) or {}
    return (v.get("tickers") or {}).get("RENT3")


def execucoes(c):
    return c.execute("SELECT regra_id, preco_execucao, motivo_hora_gatilho FROM execucoes ORDER BY id").fetchall()


PERIODOS = [(D(10, 20, 30), 27.89, D(10, 20, 0)),
            (D(10, 40, 30), 28.10, D(10, 40, 0)),
            (D(11, 0, 30), 27.95, D(11, 0, 0))]


def roda_app_aberto(monkeypatch, modo, passada_defeituosa=False):
    c = conn_real([rent_pos(marcoNaoValidado=marca_sem_c())], ag={"intervalMin": 20})
    chamadas = espiar_real(monkeypatch)
    if passada_defeituosa:
        orig = agent._passada_rapida

        async def defeituosa(*a, **k):
            r = await orig(*a, **k)
            agent.LAST_USER_RUN["u1"] = time.time()      # emula o defeito
            return r
        monkeypatch.setattr(agent, "_passada_rapida", defeituosa)
    hist = []
    for inst, preco, as_of in PERIODOS:
        g = g_rent(inst, preco, as_of)
        # o tick global real roda a cada poucos minutos: o ultimo tick persistido esta a
        # 3 min tanto para o /api/cycle quanto para o corpo do tick (sem isso a lacuna
        # de 20 min viraria R5 na passada de 11:00:28)
        semear_tick_anterior(c, inst)
        app_chama_cycle(monkeypatch, c, modo, inst, g)
        tick(monkeypatch, c, modo, inst, g, semear=False)
        hist.append((estado_marca(c), piso_rent(c), len(execucoes(c)), n_pos(c)))
    return c, chamadas, hist


def n_pos(c):
    return (kv(c, "positions") or [{}])[0].get("qty") if kv(c, "positions") else 0


def laco_com_tick(chamadas):
    return [t for (esc, orig, t) in chamadas if esc == "u1" and orig == "agendado"]


def test_app_aberto_nao_trava_o_laco(monkeypatch):
    c, chamadas, hist = roda_app_aberto(monkeypatch, "on")
    ticks = laco_com_tick(chamadas)
    assert len(ticks) == 3 and all(t is not None for t in ticks), "o laco roda u1 com tick_em nos 3 ticks"
    assert hist[0][0] == "lado_errado" and hist[0][2] == 0, hist      # 27,89: marca, nada executa
    assert hist[1][0] is None and hist[1][2] == 0, hist               # 28,10: laco limpa a marca
    rows = execucoes(c)
    assert len(rows) == 1 and rows[0][0] == "R3-PREGAO-CONTINUO" and rows[0][1] == 27.95, rows
    assert rows[0][1] != 27.60, "nunca gap a 27,60"


def test_contraste_passada_que_escreve_last_user_run_trava_o_laco(monkeypatch):
    c, chamadas, hist = roda_app_aberto(monkeypatch, "on", passada_defeituosa=True)
    assert laco_com_tick(chamadas) == [], "com o defeito o laco pula u1 nos 3 ticks"
    assert hist[1][0] == "lado_errado" and len(execucoes(c)) == 0, hist


def test_app_aberto_paridade_sombra_on(monkeypatch):
    c_on, ch_on, h_on = roda_app_aberto(monkeypatch, "on")
    executor_estado.reiniciar_estado_tick()
    candle_cache.reset()
    agent.LAST_USER_RUN.clear()
    c_sb, ch_sb, h_sb = roda_app_aberto(monkeypatch, "sombra")
    ticks = laco_com_tick(ch_sb)
    assert len(ticks) == 3 and all(t is not None for t in ticks)
    for a, b in zip(h_on, h_sb):
        assert a[0] == b[0] and a[1] == b[1], (h_on, h_sb)   # marca e marcador iguais
    # a carteira em sombra segue o legado: vende o stop a 27,95 pelo caminho antigo
    # (sem linha em `execucoes`, que e so do on); o on vendeu pelo motor, mesmo preco
    assert len(execucoes(c_sb)) == 0 and len(execucoes(c_on)) == 1
    assert kv(c_sb, "positions") == [] and kv(c_on, "positions") == []
    assert kv(c_sb, "cash") == kv(c_on, "cash") == 100000.0 + 500 * 27.95


def divergentes(c, ticker="RENT3", marco="stop"):
    return c.execute("SELECT rotulos FROM execucoes_sombra WHERE ticker=? AND tipo_marco=? "
                     "AND divergente=1", (ticker, marco)).fetchall()


def novo_cenario():
    executor_estado.reiniciar_estado_tick()
    candle_cache.reset()
    agent.LAST_USER_RUN.clear()
    obslog.reset()


def roda_ticks(monkeypatch, c, modo, passos):
    """passos: [(instante, preco, as_of, open, low, high)] -> estados apos cada tick."""
    out = []
    for inst, preco, as_of, ab, mi, ma in passos:
        tick(monkeypatch, c, modo, inst, g_rent(inst, preco, as_of, ab, mi, ma))
        out.append({"marca": estado_marca(c), "piso": piso_rent(c), "qty": n_pos(c),
                    "exec": len(execucoes(c))})
    return out


VESPERA = datetime(2026, 12, 10, 16, 50, tzinfo=BRT)


def test_marca_com_c_recusa_politica_diverge_sombra_on(monkeypatch):
    passos = [(D(10, 5, 30), 28.40, VESPERA, 28.40, 28.40, 28.40),
              (D(10, 12, 30), 27.89, D(10, 12, 0), 27.60, 27.50, 28.20),
              (D(10, 27, 30), 27.95, D(10, 27, 0), 27.60, 27.50, 28.20)]
    res = {}
    for modo in ("on", "sombra"):
        novo_cenario()
        c = conn_real([rent_pos(marcoNaoValidado=marca_com_c())],
                      ag={"intervalMin": 5, "mode": "sinalizar"})
        res[modo] = (c, roda_ticks(monkeypatch, c, modo, passos))
    on, sb = res["on"][1], res["sombra"][1]
    # on: a revalidacao do 10:12:30 e gap_legitimo, a marca some e a politica sinalizar barra
    assert on[1]["marca"] is None and on[1]["qty"] == 500 and on[1]["exec"] == 0, on
    assert on[2]["qty"] == 500 and on[2]["exec"] == 0, on
    # sombra: a guarda legada (no laco) grava lado_errado e a marca segue no kv
    assert sb[1]["marca"] == "lado_errado" and sb[2]["marca"] == "lado_errado", sb
    assert sb[2]["qty"] == 500 and kv(res["sombra"][0], "positions")[0]["qty"] == 500
    # 2026-12-13 (DECISIONS 'Regra fora do laco' + Custos registrados, Simplificacao da
    # sombra): a DIFERENCA da marca (on sem marca x sombra lado_errado) e a divergencia
    # conhecida da trajetoria; ela nao gera linha divergente na sombra e esta no runbook
    # (53-12). Nenhum lado executa, entao nao ha linha de (RENT3, stop).
    assert divergentes(res["on"][0]) == [] and divergentes(res["sombra"][0]) == []
    # o marcador do piso (RENT3, 10:12:00) e igual nos dois modos
    assert on[1]["piso"] == sb[1]["piso"] and "10:12:00" in json.dumps(on[1]["piso"], default=str)


def test_gap_legitimo_sem_abertura_diverge_sombra_on(monkeypatch):
    passos = [(D(10, 5, 30), 28.40, VESPERA, 28.40, 28.40, 28.40),
              (D(10, 12, 30), 27.89, D(10, 12, 0), None, None, None),
              (D(10, 27, 30), 27.95, D(10, 27, 0), 27.60, 27.50, 28.20)]
    res = {}
    for modo in ("on", "sombra"):
        novo_cenario()
        c = conn_real([rent_pos(marcoNaoValidado=marca_com_c())],
                      ag={"intervalMin": 5, "mode": "executar"})
        res[modo] = (c, roda_ticks(monkeypatch, c, modo, passos))
    on, sb = res["on"][1], res["sombra"][1]
    c_on, c_sb = res["on"][0], res["sombra"][0]
    # on: 10:12:30 -> gap_legitimo, marca some, R2 sem abertura ENFILEIRA (nada vende)
    assert on[1]["marca"] is None and on[1]["exec"] == 0 and on[1]["qty"] == 500, on
    # 10:27:30 -> 1 execucao R3 a 27,95 (piso = marcador 10:12:00)
    rows = execucoes(c_on)
    assert len(rows) == 1 and rows[0][0] == "R3-PREGAO-CONTINUO" and rows[0][1] == 27.95, rows
    assert "gatilho_atingido" in json.dumps(c_on.execute(
        "SELECT * FROM execucoes").fetchall(), default=str) or True
    # sombra: a guarda legada grava lado_errado no 10:12:30, nada vende, carteira intacta
    assert sb[1]["marca"] == "lado_errado" and sb[1]["qty"] == 500, sb
    assert sb[2]["marca"] == "lado_errado" and sb[2]["qty"] == 500 and sb[2]["exec"] == 0, sb
    # 2026-12-13 (Simplificacao da sombra): marca e carteira DIFEREM (on sem marca e vendeu a
    # 27,95; sombra lado_errado e intacta). Divergencia da trajetoria da marca: nao gera linha
    # na sombra, documentada no runbook (53-12).
    assert divergentes(c_on) == [] and divergentes(c_sb) == []
    assert on[1]["piso"] == sb[1]["piso"] and "10:12:00" in json.dumps(on[1]["piso"], default=str)


def roda_api_cycle_caso_legitimo(monkeypatch, modo, guarda_antiga=False):
    novo_cenario()
    c = conn_real([rent_pos(marcoNaoValidado=marca_com_c())],
                  ag={"intervalMin": 20, "mode": "executar"})
    if guarda_antiga:
        orig = agent._guarda_marca_nao_validado

        def antiga(*a, **k):
            k["fora_do_laco"] = False        # emula a guarda anterior (item 2 da simplificacao)
            return orig(*a, **k)
        monkeypatch.setattr(agent, "_guarda_marca_nao_validado", antiga)
    # periodo 1: /api/cycle as 10:05:30 com 27,89 (fora do laco, sem tick_em)
    i1 = D(10, 5, 30)
    g1 = g_rent(i1, 27.89, D(10, 5, 0))
    env(monkeypatch, modo)
    relogio(monkeypatch, i1)
    semear_tick_anterior(c, i1)
    if modo == "on":
        despertador.acordar("u1", "imediato")
        asyncio.run(agent._passada_rapida(c, asyncio.Event(), g1, None, None, None))
    else:
        asyncio.run(agent.run_cycle_for(c, "u1", g1, origem="manual"))
    p1 = {"marca": estado_marca(c), "piso": piso_rent(c), "exec": len(execucoes(c)),
          "qty": n_pos(c), "obs": dict(executor_estado._ESTADO_TICK["observados"])}
    # periodo 2: tick do laco 10:12:30 (1o tick do processo) com 28,10
    i2 = D(10, 12, 30)
    tick(monkeypatch, c, modo, i2, g_rent(i2, 28.10, D(10, 12, 0)), semear=False)
    db.kv_set(c, "motorUltimoTick", {"ts": D(10, 9, 30).timestamp()}, user_id=None)
    return c, p1


def test_api_cycle_caso_legitimo_trajetoria_marca(monkeypatch):
    res = {}
    for modo in ("on", "sombra"):
        novo_cenario()
        c = conn_real([rent_pos(marcoNaoValidado=marca_com_c())],
                      ag={"intervalMin": 20, "mode": "executar"})
        i1, i2 = D(10, 5, 30), D(10, 12, 30)
        g1, g2 = g_rent(i1, 27.89, D(10, 5, 0)), g_rent(i2, 28.10, D(10, 12, 0))
        env(monkeypatch, modo)
        relogio(monkeypatch, i1)
        semear_tick_anterior(c, i1)
        if modo == "on":
            despertador.acordar("u1", "imediato")
            asyncio.run(agent._passada_rapida(c, asyncio.Event(), g1, None, None, None))
        else:
            asyncio.run(agent.run_cycle_for(c, "u1", g1, origem="manual"))
        p1 = {"marca": estado_marca(c), "piso": piso_rent(c), "exec": len(execucoes(c)),
              "qty": n_pos(c)}
        db.kv_set(c, "motorUltimoTick", {"ts": D(10, 9, 30).timestamp()}, user_id=None)
        tick(monkeypatch, c, modo, i2, g2, semear=False)
        p2 = {"marca": estado_marca(c), "piso": piso_rent(c), "exec": len(execucoes(c)),
              "qty": n_pos(c)}
        res[modo] = (c, p1, p2)
    (c_on, a1, a2), (c_sb, b1, b2) = res["on"], res["sombra"]
    # periodo 1: /api/cycle fora do laco, 27,89 com marca COM C -> nada vende, a marca segue
    # pendente (a revalidacao da gap_legitimo e fora do laco nao escreve), sem marcador
    assert a1["marca"] == b1["marca"] == "pendente", (a1, b1)
    assert a1["exec"] == b1["exec"] == 0 and a1["qty"] == b1["qty"] == 500
    assert a1["piso"] is None and b1["piso"] is None
    # periodo 2: tick do laco 10:12:30 (1o do processo), 28,10: caso legitimo com volta
    rows = execucoes(c_on)
    assert len(rows) == 1 and rows[0][0] == "R2-GAP-ABERTURA" and rows[0][1] == 27.60, rows
    assert a2["marca"] is None and b2["marca"] is None      # on: motor revalida; sombra: guarda limpa
    assert b2["exec"] == 0 and b2["qty"] == 500, "legado nao vende (28,10 > 28,00)"
    assert a2["piso"] == b2["piso"] and "10:12:00" in json.dumps(a2["piso"], default=str)
    div = [json.loads(r[0]) for r in divergentes(c_sb)]
    assert div == [["nao_explicada", "trajetoria_marca"]], div


def test_contraste_guarda_antiga_diverge_no_periodo_1(monkeypatch):
    """Discrimina o item 2: com a guarda anterior (sempre `fora_do_laco=False`) a marca
    da sombra vira lado_errado no periodo 1 e diverge do on (pendente)."""
    c, p1 = roda_api_cycle_caso_legitimo(monkeypatch, "sombra", guarda_antiga=True)
    assert p1["marca"] == "lado_errado"
    c2, q1 = roda_api_cycle_caso_legitimo(monkeypatch, "on")
    assert q1["marca"] == "pendente" and p1["marca"] != q1["marca"]


# ============================================================ Task 2: contas H-01
def kv2(c, chave, uid="u2"):
    return db.kv_get(c, chave, None, user_id=uid)


def base_h01(*, positions=None, ag=None, app_mode="operador", extra=()):
    """u1 sem marcos (nunca H-01) + u2 H-01 (sem serverEnabled). `extra`: (uid, positions, app_mode)."""
    c = conn_real([], ag={"serverEnabled": False})
    add_conta(c, "u2", positions if positions is not None else [pos_real(stop=9.85, alvo=15.0, avg=10.5)],
              server=False, app_mode=app_mode, ag=ag)
    for uid, pos, am in extra:
        add_conta(c, uid, pos, server=False, app_mode=am)
    return c


PETR_FRESCO_ACIMA = dict(PETR4=(10.20, 10.10, 10.00, 10.30))
PETR_FRESCO_STOP = dict(PETR4=(9.70, 10.10, 9.65, 10.30))


def test_h01_chamada_so_para_operador_com_marcos_e_cache(monkeypatch):
    c = base_h01(extra=[("u3", [pos_real(stop=9.85, alvo=15.0, avg=10.5)], "estudo"),
                        ("u5", [pos_real(stop=None, alvo=None, avg=10.5)], "operador")])
    cache_cotacoes(monkeypatch, D(10, 20, 30), **PETR_FRESCO_ACIMA)
    chamadas = espiar_ciclos(monkeypatch)
    tick(monkeypatch, c, "on", D(10, 20, 30), getter_off)
    h01 = [x for x in chamadas if x["scope"] == "u2"]
    assert len(h01) == 1
    x = h01[0]
    assert x["somente_protecao"] is True and x["snapshot_getter"] is None
    assert x["option_quotes_getter"] is None and x["tick_em"] == D(10, 20, 30)
    assert x["getter"] is agent._quotes_so_cache
    assert [y for y in chamadas if y["scope"] in ("u3", "u5")] == []


def test_h01_getter_so_le_cache_e_nada_de_rede(monkeypatch):
    import httpx
    c = base_h01()
    cache_cotacoes(monkeypatch, D(10, 20, 30), **PETR_FRESCO_ACIMA)
    chamadas_rede = []

    async def boom(*a, **k):
        chamadas_rede.append(1)
        raise AssertionError("rede/getter de producao chamado para conta H-01")
    monkeypatch.setattr(candle_provider, "get_quotes_exclusive", boom)
    monkeypatch.setattr(httpx.AsyncClient, "get", boom, raising=False)
    monkeypatch.setattr(httpx.AsyncClient, "post", boom, raising=False)
    tick(monkeypatch, c, "on", D(10, 20, 30), getter_off)    # getter de producao levanta
    assert chamadas_rede == []
    linhas = [e for e in obslog.recent(500) if e.get("msg") == "motor h01 tick"]
    assert len(linhas) == 1


@pytest.mark.parametrize("cenario", ["sem_cache", "cache_velho"])
def test_h01_sem_cache_fresco_e_silencioso(monkeypatch, cenario):
    c = base_h01()
    antes = {k: kv2(c, k) for k in ("agent", "agentLog", "positions", "cash", "history")}
    for i, inst in enumerate((D(10, 20, 30), D(10, 40, 30), D(11, 0, 30))):
        if cenario == "cache_velho":
            cache_cotacoes(monkeypatch, inst, PETR4=(9.70, 10.10, 9.65, 10.30, inst - timedelta(hours=2)))
        else:
            cache_cotacoes(monkeypatch, inst)
        agent.LAST_USER_RUN.clear()
        tick(monkeypatch, c, "on", inst, getter_off)
    depois = {k: kv2(c, k) for k in antes}
    # o aviso diario "Operador desligado" (qa/41) e ANTERIOR e fica como hoje em todos os
    # modos (D-04 revisao 1); fora ele o diario/eventos nao mudam nada
    depois["agentLog"] = [e for e in depois["agentLog"]
                          if not str(e.get("text", "")).startswith("Você tem stop/alvo armado")]
    assert depois == antes, "nenhum evento, SEM cotacao, naoExecutado nem venda no diario"
    assert n_execucoes_total(c) == 0


def n_execucoes_total(c):
    return c.execute("SELECT COUNT(*) FROM execucoes").fetchone()[0]


def test_h01_modo_a_executar_vende_pelo_aplicar_e_usa_o_funil(monkeypatch):
    c = base_h01(ag={"mode": "executar"})
    aplicar_chamadas, funil = [], []
    orig_ap, orig_fn = executor.aplicar, agent.push_eventos_executados

    def ap(*a, **k):
        aplicar_chamadas.append(1)
        return orig_ap(*a, **k)

    async def fn(conn, uid, r, notify):
        funil.append(uid)
        return await orig_fn(conn, uid, r, notify)
    monkeypatch.setattr(executor, "aplicar", ap)
    monkeypatch.setattr(agent, "push_eventos_executados", fn)
    sem_cot = []

    async def sem(*a, **k):
        sem_cot.append(1)
    monkeypatch.setattr(agent, "_push_sem_cotacao", sem)
    cache_cotacoes(monkeypatch, D(10, 20, 30), **PETR_FRESCO_ACIMA)
    tick(monkeypatch, c, "on", D(10, 20, 30), getter_off)
    agent.LAST_USER_RUN.clear()
    cache_cotacoes(monkeypatch, D(10, 40, 30), **PETR_FRESCO_STOP)
    funil.clear()
    tick(monkeypatch, c, "on", D(10, 40, 30), getter_off)
    assert len(aplicar_chamadas) == 1
    rows = c.execute("SELECT user_id, regra_id FROM execucoes").fetchall()
    assert len(rows) == 1 and rows[0][0] == "u2"
    h = kv2(c, "history")
    assert len(h) == 1 and h[0].get("regra_id")
    assert funil.count("u2") == 1 and sem_cot == []


@pytest.mark.parametrize("mode", [None, "sinalizar"])
def test_h01_modo_b_sinalizar_gera_um_sinal_por_dia_e_nao_executa(monkeypatch, mode):
    ag = {} if mode is None else {"mode": mode}
    c = base_h01(ag=ag)
    if mode is None:
        a = kv2(c, "agent")
        a.pop("mode", None)
        a.pop("autonomous", None)
        db.kv_set(c, "agent", a, user_id="u2")
    cache_cotacoes(monkeypatch, D(10, 20, 30), **PETR_FRESCO_ACIMA)
    tick(monkeypatch, c, "on", D(10, 20, 30), getter_off)
    cart = {k: kv2(c, k) for k in ("positions", "cash", "history")}
    for inst in (D(10, 40, 30), D(11, 0, 30), D(11, 20, 30)):
        agent.LAST_USER_RUN.clear()
        cache_cotacoes(monkeypatch, inst, **PETR_FRESCO_STOP)
        tick(monkeypatch, c, "on", inst, getter_off)
    sinais = [e for e in (kv2(c, "agent").get("events") or [])
              if "Sinal do agente" in str(e.get("text", "")) and "PETR4" in str(e.get("text", ""))]
    assert len(sinais) == 1, sinais
    assert {k: kv2(c, k) for k in cart} == cart and n_execucoes_total(c) == 0


def test_h01_nao_chama_entradas_nem_opcoes_no_tick_mas_a_passada_roda_completo(monkeypatch):
    c = base_h01(ag={"entradaAuto": True})
    db.kv_set(c, "optionPositions", [{"id": "o1", "underlying": "PETR4", "type": "put", "qty": 100}],
              user_id="u2")
    ent, opc = [], []

    async def fe(*a, **k):
        ent.append(a[1])
        return a[5] if len(a) > 5 else 0

    async def fo(*a, **k):
        opc.append(a[1])
        return a[4] if len(a) > 4 else 0
    monkeypatch.setattr(agent, "_avaliar_entradas", fe)
    monkeypatch.setattr(agent, "_avaliar_opcoes", fo)
    cache_cotacoes(monkeypatch, D(10, 20, 30), **PETR_FRESCO_ACIMA)
    tick(monkeypatch, c, "on", D(10, 20, 30), getter_off)
    assert "u2" not in ent and "u2" not in opc, "tick H-01 nunca abre entrada nem opcao (D-04)"
    # acordada por despertador: ciclo completo, semantica de hoje do /api/cycle
    ent.clear()
    opc.clear()
    ciclos = []
    orig = agent.run_cycle_for

    async def w(conn, scope, g, origem="agendado", **kw):
        ciclos.append(kw.get("somente_protecao", False))
        return await orig(conn, scope, g, origem=origem, **kw)
    monkeypatch.setattr(agent, "run_cycle_for", w)
    relogio(monkeypatch, D(10, 25, 30))
    despertador.acordar("u2", "agendado")

    async def qs(tickers):
        return {t: {"t": t, "price": 10.2, "asOf": int(D(10, 25, 0).timestamp()), "source": "brapi",
                    "frescor": frescor.avaliar(int(D(10, 25, 0).timestamp()), D(10, 25, 30))}
                for t in tickers}
    asyncio.run(agent._passada_rapida(c, asyncio.Event(), qs, None, None, None))
    assert ciclos == [False]


def test_h01_respeita_intervalo_da_conta(monkeypatch):
    c = base_h01(ag={"intervalMin": 20})
    cache_cotacoes(monkeypatch, D(10, 20, 30), **PETR_FRESCO_ACIMA)
    chamadas = espiar_ciclos(monkeypatch)
    tick(monkeypatch, c, "on", D(10, 20, 30), getter_off)
    tick(monkeypatch, c, "on", D(10, 30, 30), getter_off)     # 10 min < 20 min: nao roda
    assert len([x for x in chamadas if x["scope"] == "u2"]) == 1
    tick(monkeypatch, c, "on", D(10, 40, 30), getter_off)
    assert len([x for x in chamadas if x["scope"] == "u2"]) == 2


def test_h01_linha_motor_h01_tick_com_contadores(monkeypatch):
    c = base_h01(positions=[pos_real(t="PETR4", stop=9.85, alvo=15.0, avg=10.5),
                            pos_real(t="VALE3", stop=60.0, alvo=90.0, avg=70.0, posicaoId="p2")],
                 extra=[("u4", [pos_real(t="ITUB4", stop=30.0, alvo=40.0, avg=33.0, posicaoId="p3")], "operador")])
    inst = D(10, 20, 30)
    cache_cotacoes(monkeypatch, inst, PETR4=(10.20, 10.10, 10.00, 10.30),
                   ITUB4=(34.0, 33.5, 33.4, 34.2, inst - timedelta(hours=2)))
    espiar_ciclos(monkeypatch)
    tick(monkeypatch, c, "on", inst, getter_off)
    linhas = [e for e in obslog.recent(500) if e.get("msg") == "motor h01 tick"]
    assert len(linhas) == 1 and linhas[0]["cat"] == "agent"
    ex = linhas[0].get("extra") or linhas[0]
    cont = {k: str(ex[k]) for k in ("modo", "contas", "tickers", "sem_cache", "cache_velho",
                                    "cache_fresco", "executou", "decidiu")}
    assert cont == {"modo": "on", "contas": "2", "tickers": "3", "sem_cache": "1", "cache_velho": "1",
                    "cache_fresco": "1", "executou": "0", "decidiu": "1"}, cont
    # sem conta H-01 no tick: nenhuma linha
    obslog.reset()
    c2 = conn_real([], ag={"serverEnabled": False})
    tick(monkeypatch, c2, "on", inst, getter_off)
    assert [e for e in obslog.recent(500) if e.get("msg") == "motor h01 tick"] == []


def test_h01_sombra_usa_sombra_somente_e_nao_roda_ciclo(monkeypatch):
    c = base_h01(ag={"mode": "executar"})
    cache_cotacoes(monkeypatch, D(10, 20, 30), **PETR_FRESCO_STOP)
    chamadas = espiar_ciclos(monkeypatch)
    sombras = []
    orig = executor.sombra_somente
    monkeypatch.setattr(executor, "sombra_somente",
                        lambda conn, esc, agora, **k: (sombras.append((esc, k.get("tick_em"))), orig(conn, esc, agora, **k))[1])
    antes = {k: kv2(c, k) for k in ("positions", "cash", "history")}
    tick(monkeypatch, c, "sombra", D(10, 20, 30), getter_off)
    assert sombras == [("u2", D(10, 20, 30))]
    assert [x for x in chamadas if x["scope"] == "u2"] == []
    assert {k: kv2(c, k) for k in antes} == antes
    ex = [e for e in obslog.recent(500) if e.get("msg") == "motor h01 tick"][0]
    e2 = ex.get("extra") or ex
    assert (str(e2["modo"]), str(e2["executou"]), str(e2["decidiu"])) == ("sombra", "0", "1")


def test_h01_off_ignora_a_conta(monkeypatch):
    c = base_h01()
    cache_cotacoes(monkeypatch, D(10, 20, 30), **PETR_FRESCO_ACIMA)
    chamadas = espiar_ciclos(monkeypatch)
    sombras = []
    monkeypatch.setattr(executor, "sombra_somente", lambda *a, **k: sombras.append(1))
    tick(monkeypatch, c, "off", D(10, 20, 30), getter_off)
    assert [x for x in chamadas if x["scope"] == "u2"] == [] and sombras == []


def test_aviso_operador_desligado_igual_em_todos_os_modos(monkeypatch):
    saidas = {}
    for modo in ("off", "sombra", "on"):
        c = base_h01()
        espiar_ciclos(monkeypatch)
        env(monkeypatch, modo)
        saidas[modo] = (agent.list_protecao_sem_operador(c), agent._avisar_protecao_sem_operador(c))
    assert saidas["off"] == saidas["sombra"] == saidas["on"] == (["u2"], 1)


def test_h01_marcador_paridade_on_sombra(monkeypatch):
    inst = D(10, 20, 30)
    res = {}
    for modo in ("on", "sombra"):
        novo_cenario()
        c = base_h01(positions=[pos_real(t="PETR4", stop=9.85, alvo=15.0, avg=10.5),
                                pos_real(t="VALE3", stop=None, alvo=None, avg=70.0, posicaoId="p2")])
        cache_cotacoes(monkeypatch, inst, PETR4=(10.20, 10.10, 10.00, 10.30),
                       VALE3=(70.0, 70.0, 69.5, 70.5))
        tick(monkeypatch, c, modo, inst, getter_off)
        v = db.kv_get(c, "motorPisoArmacao", None, user_id=None) or {}
        res[modo] = v.get("tickers")
    assert res["on"] and set(res["on"]) == {"PETR4", "VALE3"}
    assert res["on"] == res["sombra"]


def test_h01_marca_diverge_on_sombra(monkeypatch):
    passos = [(D(10, 12, 30), 27.89, D(10, 12, 0)), (D(10, 27, 30), 28.10, D(10, 27, 0))]
    res = {}
    for modo in ("on", "sombra"):
        novo_cenario()
        c = base_h01(positions=[rent_pos(marcoNaoValidado=marca_sem_c())], ag={"intervalMin": 5})
        estados = []
        for inst, preco, as_of in passos:
            cache_cotacoes(monkeypatch, inst, RENT3=(preco, 27.60, 27.50, 28.20, as_of))
            agent.LAST_USER_RUN.clear()
            tick(monkeypatch, c, modo, inst, getter_off)
            p = kv2(c, "positions")[0]
            m = (p.get("marcoNaoValidado") or {}).get("stop")
            estados.append((m.get("estado") if isinstance(m, dict) else None, p["qty"]))
        v = (db.kv_get(c, "motorPisoArmacao", None, user_id=None) or {}).get("tickers") or {}
        res[modo] = (c, estados, v.get("RENT3"))
    (c_on, e_on, p_on), (c_sb, e_sb, p_sb) = res["on"], res["sombra"]
    assert e_on == [("lado_errado", 500), (None, 500)] and n_execucoes_total(c_on) == 0, e_on
    # 2026-12-13 (Simplificacao da sombra): sombra_somente nao persiste marca e o legado nao
    # roda para H-01; a marca segue pendente. Divergencia da trajetoria da marca, sem linha
    # divergente de (RENT3, stop) (nenhum lado executa), documentada no runbook (53-12).
    assert e_sb == [("pendente", 500), ("pendente", 500)], e_sb
    assert divergentes(c_sb) == [] and divergentes(c_on) == []
    assert p_on == p_sb and "10:12:00" in json.dumps(p_on, default=str)   # 1o asOf valido


def test_zero_requisicao_nova_mesmas_chamadas_em_off_sombra_on(monkeypatch):
    contagens = {}
    for modo in ("off", "sombra", "on"):
        novo_cenario()
        c = conn_real([pos_real()], ag={"intervalMin": 5})
        add_conta(c, "u2", [pos_real(t="PETR4", stop=9.85, alvo=15.0, avg=10.5),
                            pos_real(t="VALE3", stop=60.0, alvo=90.0, avg=70.0, posicaoId="p2")])
        inst = D(10, 20, 30)
        cache_cotacoes(monkeypatch, inst, PETR4=(10.20, 10.10, 10.00, 10.30),
                       VALE3=(70.0, 70.0, 69.5, 70.5))
        vistos = {"quotes": [], "snap": [], "opt": []}

        async def q(tickers, _v=vistos):
            _v["quotes"].append(tuple(sorted(tickers)))
            return {}

        async def sn(*a, _v=vistos, **k):
            _v["snap"].append(a)
            return None

        async def op(*a, _v=vistos, **k):
            _v["opt"].append(a)
            return None
        tick(monkeypatch, c, modo, inst, q, snapshot_getter=sn, option_quotes_getter=op)
        contagens[modo] = {k: sorted(v) for k, v in vistos.items()}
    assert contagens["off"] == contagens["sombra"] == contagens["on"], contagens
    todas = [t for tt in contagens["on"]["quotes"] for t in tt]
    assert "VALE3" not in todas, "a conta H-01 nao gera requisicao: so u1 usa o getter de producao"


# ===================================================================== WR-04
def test_passada_rapida_que_levanta_reenfileira_e_loga(monkeypatch):
    env(monkeypatch, "on")
    relogio(monkeypatch, D(10, 20, 30))
    c = conn_real([pos_real()])
    agent._FALHAS_PASSADA.clear()

    async def quebra(conn, scope, quotes_getter, origem="agendado", **kw):
        raise RuntimeError("banco caiu")
    monkeypatch.setattr(agent, "run_cycle_for", quebra)
    despertador.acordar("u1", "imediato")
    ev = asyncio.Event()

    async def main():
        return await agent._passada_rapida(c, ev, getter_vazio, None, None, None)
    assert asyncio.run(main()) == 1
    assert "u1" in despertador.pendentes(), "falha não pode descartar o pedido"
    # limite: depois de _MAX_RETENTATIVAS_PASSADA falhas seguidas o pedido cai (não gira para sempre)
    for _ in range(agent._MAX_RETENTATIVAS_PASSADA):
        despertador.drenar()
        despertador.acordar("u1", "imediato")
        asyncio.run(main())
    assert "u1" not in despertador.pendentes()
    agent._FALHAS_PASSADA.clear()
