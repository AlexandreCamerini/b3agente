"""Fase 53-09, Task 3: guarda de rollback do ramo LEGADO (modo != on) para marca
"nao validado" (D-02/D-13), com o ajuste final pos-gate: a guarda grava SO a marca,
nunca carimbo; a venda retroativa na volta para on e barrada pelo piso de armacao."""
import copy
import json
from datetime import datetime, timedelta

import pytest

from app import (agent, candle_cache, db, executor, executor_estado, motor_insumos, obslog,
                 store)
from app.calendario_pregao import CalendarioPregao
from boris_engine import decidir
from boris_engine.tipos import BRT, EstadoMotor

from .test_motor_ciclo_on import (T13, ciclo, conn_real, getter_real, kv, n_execucoes, pos_real,
                                  proibir_venda_legada)

CAL = CalendarioPregao()
ONTEM17 = "2026-12-10T17:00:00-03:00"
ONTEM18 = "2026-12-10T18:00:00-03:00"
T_1040 = datetime(2026, 12, 11, 10, 40, 30, tzinfo=BRT)
A_1040 = datetime(2026, 12, 11, 10, 40, 0, tzinfo=BRT)
T_1005 = datetime(2026, 12, 11, 10, 5, 30, tzinfo=BRT)
A_1005 = datetime(2026, 12, 11, 10, 5, 0, tzinfo=BRT)
T_1100 = datetime(2026, 12, 11, 11, 0, 30, tzinfo=BRT)
A_1100 = datetime(2026, 12, 11, 11, 0, 0, tzinfo=BRT)
TEXTO_AVISO = "foi salvo sem conferir com a cotação"


@pytest.fixture(autouse=True)
def _limpo():
    candle_cache.reset()
    executor_estado.reiniciar_estado_tick()
    obslog.reset()
    yield
    candle_cache.reset()
    executor_estado.reiniciar_estado_tick()


def marca(estado="pendente", salvo="2026-12-14T12:30:00-03:00", ref=None, ref_em=None):
    return {"stop": {"estado": estado, "salvoEm": salvo, "precoRefSalvar": ref,
                     "fonteRef": "brapi" if ref is not None else None, "refEm": ref_em}}


def mglu(**kw):
    base = dict(t="MGLU3", stop=9.85, alvo=15.0, qty=100, avg=10.5)
    base.update(kw)
    return pos_real(**base)


def rent(**kw):
    base = dict(t="RENT3", stop=28.0, alvo=40.0, qty=500, avg=30.0)
    base.update(kw)
    return pos_real(**base)


def g_mglu(preco, instante=T13, as_of=None, **kw):
    as_of = as_of or instante - timedelta(seconds=30)
    return getter_real(instante, MGLU3=(preco, preco + 0.05, min(preco, 9.70), preco + 0.15, as_of))


def avisos(r):
    return [e for e in r["events"] if TEXTO_AVISO in e.get("text", "")]


def vendas(c):
    return [h for h in kv(c, "history") if "VENDA" in json.dumps(h, default=str).upper()
            or h.get("lado") == "venda" or h.get("type") == "sell"]


# ------------------------------------------------------------- rollback basico
def test_rollback_off_marca_pendente_cruzada_nao_vende_e_vira_lado_errado(monkeypatch):
    c = conn_real([mglu(stop=9.0)])   # valor novo (9.85) e o que carimba e marca
    store.set_position(c, "MGLU3", stop=9.85, has_stop=True, manual=True, user_id="u1",
                       nao_validado={"stop": {"precoRefSalvar": 9.90, "fonteRef": "brapi",
                                              "refEm": "2026-12-11T17:00:00-03:00"}})
    antes = kv(c, "positions")[0]["marcoNaoValidado"]["stop"]
    assert antes["estado"] == "pendente"
    proibir_venda_legada(monkeypatch)
    r = ciclo(monkeypatch, c, "off", T13, g_mglu(9.75))
    assert r["executed"] == 0 and vendas(c) == [] and kv(c, "positions")[0]["qty"] == 100
    assert len(avisos(r)) == 1
    depois = kv(c, "positions")[0]["marcoNaoValidado"]["stop"]
    assert depois["estado"] == "lado_errado"
    assert {k: v for k, v in depois.items() if k != "estado"} == \
        {k: v for k, v in antes.items() if k != "estado"}
    # aviso 1x por dia
    assert avisos(ciclo(monkeypatch, c, "off", T13, g_mglu(9.75))) == []


def test_ida_e_volta_on_off_on_nao_reabre_a_marca(monkeypatch):
    c = conn_real([mglu(marcoNaoValidado=marca())])
    proibir_venda_legada(monkeypatch)
    ciclo(monkeypatch, c, "off", T13, g_mglu(9.75))
    assert kv(c, "positions")[0]["marcoNaoValidado"]["stop"]["estado"] == "lado_errado"
    monkeypatch.setattr(executor, "aplicar", lambda *a, **k: pytest.fail("aplicar chamado"))
    executor_estado.reiniciar_estado_tick()
    t2 = T13 + timedelta(days=1)
    r = ciclo(monkeypatch, c, "on", t2, g_mglu(9.70, t2))
    assert r["executed"] == 0 and n_execucoes(c) == 0 and kv(c, "positions")[0]["qty"] == 100
    assert kv(c, "positions")[0]["marcoNaoValidado"]["stop"]["estado"] == "lado_errado"


@pytest.mark.parametrize("env", ["off", "sombra"])
def test_cotacao_velha_nao_muda_a_marca(monkeypatch, env):
    c = conn_real([mglu(marcoNaoValidado=marca())])
    proibir_venda_legada(monkeypatch)
    velha = T13 - timedelta(days=1)
    r = ciclo(monkeypatch, c, env, T13, g_mglu(9.75, as_of=velha))
    assert kv(c, "positions")[0]["marcoNaoValidado"]["stop"]["estado"] == "pendente"
    assert r["executed"] == 0 and vendas(c) == []


@pytest.mark.parametrize("env", ["off", "sombra"])
def test_lado_certo_limpa_a_marca_e_o_proximo_cruzamento_vende(monkeypatch, env):
    c = conn_real([mglu(marcoNaoValidado=marca())])
    carimbo = kv(c, "positions")[0]["stopCriadaEm"]
    ciclo(monkeypatch, c, env, T13, g_mglu(9.90))
    p = kv(c, "positions")[0]
    assert "marcoNaoValidado" not in p and p["stopCriadaEm"] == carimbo
    t2 = T13 + timedelta(minutes=10)
    r = ciclo(monkeypatch, c, env, t2, g_mglu(9.80, t2))
    assert r["executed"] == 1 and kv(c, "positions") == []


def test_catraca_gestao_e_trailing_nao_limpam_a_marca(monkeypatch):
    c = conn_real([mglu(marcoNaoValidado=marca())],
                  ag={"rules": {"trailing": True}, "trailingPct": 5})
    proibir_venda_legada(monkeypatch)
    r = ciclo(monkeypatch, c, "off", T13, g_mglu(9.75))
    assert r["executed"] == 0 and vendas(c) == []
    assert kv(c, "positions")[0]["marcoNaoValidado"]["stop"]["estado"] == "lado_errado"


# --------------------------------------------------------- criterio R1 da guarda
def test_guarda_usa_r1_do_motor_e_nao_o_fr_ok(monkeypatch):
    c = conn_real([mglu(marcoNaoValidado=marca())])
    proibir_venda_legada(monkeypatch)
    monkeypatch.setattr(motor_insumos, "validar_ao_salvar",
                        lambda *a, **k: {"status": "nao_validado"})
    r = ciclo(monkeypatch, c, "off", T13, g_mglu(9.75))
    assert kv(c, "positions")[0]["marcoNaoValidado"]["stop"]["estado"] == "pendente"
    assert r["executed"] == 0 and vendas(c) == [] and len(avisos(r)) == 1


def test_alvo_marcado_com_efetivo_none_nao_quebra_e_o_stop_segue(monkeypatch):
    c = conn_real([mglu(alvo=9.0, marcoNaoValidado={"alvo": marca()["stop"]})])
    r = ciclo(monkeypatch, c, "off", T13, g_mglu(9.75))
    assert r["executed"] == 1 and vendas(c)


# ----------------------------------------------------- estado de marca desconhecido
@pytest.mark.parametrize("m", [
    {"stop": {"estado": "validado", "salvoEm": "2026-12-14T12:30:00-03:00"}},
    {"stop": {"estado": None, "salvoEm": "2026-12-14T12:30:00-03:00"}},
    {"stop": {"salvoEm": "2026-12-14T12:30:00-03:00"}},
    {"stop": "x"},
], ids=["validado", "None", "sem_estado", "string"])
def test_guarda_estado_desconhecido_bloqueia(monkeypatch, m):
    c = conn_real([mglu(marcoNaoValidado=copy.deepcopy(m))])
    proibir_venda_legada(monkeypatch)
    r = ciclo(monkeypatch, c, "off", T13, g_mglu(9.75))
    assert r["executed"] == 0 and vendas(c) == [] and len(avisos(r)) == 1
    desc = [e for e in obslog.recent(200, cat="motor")
            if e["level"] == "warn" and "estado desconhecido" in e["msg"]]
    assert len(desc) == 1
    if isinstance(m["stop"], dict):   # dict: a revalidacao com lado certo limpa; string nunca
        t2 = T13 + timedelta(minutes=10)
        ciclo(monkeypatch, c, "off", t2, g_mglu(9.90, t2))
        assert "marcoNaoValidado" not in kv(c, "positions")[0]
        t3 = t2 + timedelta(minutes=10)
        monkeypatch.undo()
        r3 = ciclo(monkeypatch, c, "off", t3, g_mglu(9.80, t3))
        assert r3["executed"] == 1


# --------------------------------------------------------- ajuste final: so a marca
@pytest.mark.parametrize("m", [marca("lado_errado", ONTEM18),
                               marca("pendente", ONTEM18)], ids=["lado_errado", "pendente_sem_C"])
def test_guarda_limpa_so_a_marca(monkeypatch, m):
    c = conn_real([rent(marcoNaoValidado=copy.deepcopy(m))])
    chamadas = []
    orig = store.atualizar_marca_nao_validado
    monkeypatch.setattr(store, "atualizar_marca_nao_validado",
                        lambda *a, **k: (chamadas.append(a[2:4]), orig(*a, **k))[1])
    ciclo(monkeypatch, c, "off", T_1040, getter_real(T_1040, RENT3=(28.10, 27.60, 27.50, 28.20, A_1040)))
    p = kv(c, "positions")[0]
    assert "marcoNaoValidado" not in p and p["stopCriadaEm"] == ONTEM18
    assert chamadas == [("stop", "limpar")]
    assert db.kv_get(c, "motorPisoArmacao", None, user_id=None) is None


def test_off_para_on_restart_e_laco_parado(monkeypatch):
    # Custo aceito (DECISIONS item 4 revisado; 53-12): off nao grava marcador; com o processo
    # novo o gap da Fase 52 vale no 1o tick. Documentado, nao e bug.
    def base():
        c = conn_real([rent(marcoNaoValidado=marca("lado_errado", ONTEM18))])
        ciclo(monkeypatch, c, "off", T_1040,
              getter_real(T_1040, RENT3=(28.10, 27.60, 27.50, 28.20, A_1040)))
        assert "marcoNaoValidado" not in kv(c, "positions")[0]
        executor_estado.reiniciar_estado_tick()   # restart
        candle_cache.reset()
        return c

    cot = lambda: getter_real(T_1100, RENT3=(27.95, 27.60, 27.50, 28.20, A_1100))  # noqa: E731
    decididas = []
    real = executor.aplicar

    def esp(conn, escopo, d, o, par, *, agora):
        decididas.append((d.regra_id, d.motivo, d.execucao.preco_execucao))
        return real(conn, escopo, d, o, par, agora=agora)
    monkeypatch.setattr(executor, "aplicar", esp)

    # caso base: 1o tick do processo e o atual
    c = base()
    ciclo(monkeypatch, c, "on", T_1100, cot())
    assert decididas == [("R3-PREGAO-CONTINUO", "gap_da_abertura_executado_a_mercado", 27.60)]
    # contraste: decidir puro com o carimbo da vespera tambem vende a 27,60
    ordem = executor_estado.montar_ordens("u1", [rent()], {"rules": {"stop": True, "alvo": True}})[0][0][0]
    cotacao = motor_insumos.cotacao_do_getter(
        "RENT3", {"price": 27.95, "asOf": int(A_1100.timestamp()), "open": 27.60, "low": 27.50,
                  "high": 28.20}, T_1100, CAL)
    dec = decidir(EstadoMotor(ordens=(ordem,), ultimo_tick_em=T_1100 - timedelta(minutes=3)),
                  {"RENT3": cotacao}, T_1100, CAL)
    assert dec[0].execucao.preco_execucao == 27.60

    # v1: o processo novo registrou um tick as 10:50:30 sem ciclo de u1 -> piso = 1o tick
    decididas.clear()
    c = base()
    executor_estado.registrar_tick(datetime(2026, 12, 11, 10, 50, 30, tzinfo=BRT), CAL)
    ciclo(monkeypatch, c, "on", T_1100, cot())
    assert decididas == [("R3-PREGAO-CONTINUO", "gatilho_atingido", 27.95)]

    # v2: o tick das 10:50:30 rodou o ciclo de u1 com o getter SEM RENT3 (observado) -> nascimento
    decididas.clear()
    c = base()
    t_obs = datetime(2026, 12, 11, 10, 50, 30, tzinfo=BRT)
    ciclo(monkeypatch, c, "on", t_obs, getter_real(t_obs))
    ciclo(monkeypatch, c, "on", T_1100, cot())
    assert decididas == [("R3-PREGAO-CONTINUO", "gap_da_abertura_executado_a_mercado", 27.60)]


def test_guarda_pendente_com_c_preserva_carimbo_e_volta_vende_r2(monkeypatch):
    c = conn_real([rent(marcoNaoValidado=marca("pendente", ONTEM18, ref=28.40, ref_em=ONTEM17))])
    proibir_venda_legada(monkeypatch)
    ciclo(monkeypatch, c, "off", T_1005, getter_real(T_1005, RENT3=(28.10, 27.60, 27.50, 28.20, A_1005)))
    p = kv(c, "positions")[0]
    assert "marcoNaoValidado" not in p and p["stopCriadaEm"] == ONTEM18 and p["qty"] == 500
    executor_estado.reiniciar_estado_tick()
    candle_cache.reset()
    t2 = datetime(2026, 12, 11, 10, 12, 30, tzinfo=BRT)
    ciclo(monkeypatch, c, "on", t2, getter_real(
        t2, RENT3=(28.10, 27.60, 27.50, 28.20, datetime(2026, 12, 11, 10, 12, 0, tzinfo=BRT))))
    row = c.execute("SELECT regra_id, preco_execucao, hora_gatilho FROM execucoes").fetchone()
    assert row[0] == "R2-GAP-ABERTURA" and row[1] == 27.60 and "10:00" in row[2]
    # contraste: se a guarda rearmasse (criada_em 10:05), o motor puro nao venderia
    ordem = executor_estado.montar_ordens("u1", [rent()], {"rules": {"stop": True, "alvo": True}})[0][0][0]
    import dataclasses
    rearmada = dataclasses.replace(ordem, criada_em=datetime(2026, 12, 11, 10, 5, tzinfo=BRT))
    cotacao = motor_insumos.cotacao_do_getter(
        "RENT3", {"price": 28.10, "asOf": int(datetime(2026, 12, 11, 10, 12, 0, tzinfo=BRT).timestamp()),
                  "open": 27.60, "low": 27.50, "high": 28.20}, t2, CAL)
    dec = decidir(EstadoMotor(ordens=(rearmada,), ultimo_tick_em=t2 - timedelta(minutes=3)),
                  {"RENT3": cotacao}, t2, CAL)
    assert dec[0].acao.value == "NADA" and dec[0].motivo == "gatilho_nao_atingido"


@pytest.mark.parametrize("estado", ["pendente", "lado_errado"])
def test_guarda_fora_do_continuo_nao_muda_marca(monkeypatch, estado):
    monkeypatch.setenv("B3_DEV_MERCADO_ABERTO", "1")
    t = datetime(2026, 12, 11, 17, 58, 0, tzinfo=BRT)
    a = datetime(2026, 12, 11, 17, 54, 0, tzinfo=BRT)
    from boris_engine.tipos import Sessao
    assert CAL.sessao_em(a) is Sessao.CONTINUO and CAL.sessao_em(t) is not Sessao.CONTINUO
    for preco in (28.10, 27.89):
        c = conn_real([rent(marcoNaoValidado=marca(estado, ONTEM18))])
        antes = kv(c, "positions")
        proibir_venda_legada(monkeypatch)
        r = ciclo(monkeypatch, c, "off", t, getter_real(
            t, RENT3=(preco, 27.60, min(27.50, preco), 28.20, a)))
        depois = [{k: v for k, v in p.items() if k != "stopInicial"} for p in kv(c, "positions")]
        assert depois == antes and r["executed"] == 0   # stopInicial: ancora legada da gestao


# ------------------------------------------------ W-a: catraca preserva a marca
def _espiar_catraca(monkeypatch):
    vistos = []
    orig = store.set_position

    def esp(conn, t, *a, **k):
        res = orig(conn, t, *a, **k)
        if not k.get("manual") and k.get("stop") is not None:
            vistos.append(copy.deepcopy(db.kv_get(conn, "positions", [], user_id="u1")[0]))
        return res
    monkeypatch.setattr(store, "set_position", esp)
    return vistos


@pytest.mark.parametrize("env", ["off", "on"])
def test_catraca_que_sobe_stop_preserva_a_marca_e_nao_vende(monkeypatch, env):
    p0 = pos_real(t="MGLU3", stop=9.85, alvo=15.0, qty=100, avg=10.0,
                  marcoNaoValidado=marca(salvo="2026-12-14T12:30:00-03:00"))
    c = conn_real([p0], ag={"rules": {"trailing": True}, "trailingPct": 5})
    vistos = _espiar_catraca(monkeypatch)
    carimbo0 = p0["stopCriadaEm"]
    # 1: catraca sobe o stop (revalidacao forcada a nao concluir)
    monkeypatch.setattr(executor_estado, "revalidar_nao_validado", lambda *a, **k: "pendente")
    monkeypatch.setattr(store, "atualizar_marca_nao_validado", lambda *a, **k: False)
    proibir_venda_legada(monkeypatch)
    monkeypatch.setattr(executor, "aplicar", lambda *a, **k: pytest.fail("aplicar chamado"))
    r1 = ciclo(monkeypatch, c, env, T13, g_mglu_w(10.63, T13))
    assert vistos and vistos[0]["stop"] > 9.85
    assert vistos[0]["marcoNaoValidado"]["stop"]["estado"] == "pendente"
    assert vistos[0]["stopCriadaEm"] != carimbo0
    novo_stop = kv(c, "positions")[0]["stop"]
    # 2: cotacao fresca seguinte cruza o stop catracado -> sem venda, so aviso/bloqueio
    t2 = T13 + timedelta(minutes=10)
    r = ciclo(monkeypatch, c, env, t2, g_mglu_w(novo_stop - 0.05, t2))
    assert r["executed"] == 0 and vendas(c) == [] and n_execucoes(c) == 0
    # on avisa ja no 1o ciclo (bloqueio nao_validado_aguardando); off, so ao cruzar. 1x/dia.
    assert len(avisos(r1)) + len(avisos(r)) == 1
    assert kv(c, "positions")[0]["qty"] == 100


def g_mglu_w(preco, instante):
    return getter_real(instante, MGLU3=(preco, preco, preco - 0.05, preco + 0.05,
                                        instante - timedelta(seconds=30)))


@pytest.mark.parametrize("env", ["off", "on"])
def test_catraca_com_revalidacao_normal_limpa_a_marca_e_o_cruzamento_vende(monkeypatch, env):
    p0 = pos_real(t="MGLU3", stop=9.85, alvo=15.0, qty=100, avg=10.0,
                  marcoNaoValidado=marca(salvo="2026-12-14T12:30:00-03:00"))
    c = conn_real([p0], ag={"rules": {"trailing": True}, "trailingPct": 5})
    ciclo(monkeypatch, c, env, T13, g_mglu_w(10.63, T13))
    p = kv(c, "positions")[0]
    assert "marcoNaoValidado" not in p and p["stop"] > 9.85
    t2 = T13 + timedelta(minutes=10)
    r = ciclo(monkeypatch, c, env, t2, g_mglu_w(p["stop"] - 0.05, t2))
    assert r["executed"] == 1 and kv(c, "positions") == []
