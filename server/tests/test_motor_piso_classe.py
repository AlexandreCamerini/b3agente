"""Fase 53-11, Task 1: guardiao de CLASSE do piso de armacao (D-13 item 4 revisado, leitura (A),
ajuste final pos-gate de 2026-12-13; DECISIONS.md "Item 4 (revisado, 2026-12-13): piso de armacao").

UM teste parametrizado pelo loop real (`apoio_loop.rodar_tick` -> `agent.run_cycle_for` real, com
`executor_estado.decidir_escopo` e `boris_engine.decidir` reais, sem monkeypatch no motor): depois
do 1o tick valido do ticker no pregao (ou, para ticker que o laco nao observava, do 1o tick do laco
no processo), nenhum tick seguinte com o ultimo do lado certo e a abertura provada cruzada gera
EXECUTAR por gap (R2 ou gap tardio, inclusive como R5-ATRASO). Cada celula traz o contraste do
`decidir` puro (carimbo da vespera -> venda a 27,60), que prova que a celula testa algo.

As cotacoes sao SINTETICAS: `checar_faixa` contra a fixture real nao se aplica; o teste afirma o
preco em [low, high] do tick sintetico. Se uma celula falhar, e achado do plano dono (53-05, 53-09
ou 53-10): nunca afrouxar o teste."""
import sqlite3
from contextlib import contextmanager

import pytest

from app import db, executor_estado, store
from boris_engine.tipos import Acao
from tests.engine import apoio_loop as al
from tests.engine.apoio_loop import D, VESPERA_17, VESPERA_18

from .test_motor_ciclo_on import conn_real, kv, pos_real

TRIO = dict(open=27.60, low=27.50, high=28.20)
STOP_CRIADA = VESPERA_18
CRIADA_MIN = D(10, 0)          # nenhuma Ordem do tick-2 pode nascer com carimbo antes do contínuo


@pytest.fixture(autouse=True)
def _loop_limpo(monkeypatch):
    al.preparar_ambiente(monkeypatch)
    yield
    al.zerar_processo()


# ------------------------------------------------------------------ builders
def pos_rent(**kw):
    base = dict(t="RENT3", stop=28.0, alvo=40.0, qty=500, avg=29.0, posicaoId="p-rent",
                stopCriadaEm=STOP_CRIADA, alvoCriadaEm=STOP_CRIADA)
    base.update(kw)
    return pos_real(**base)


def novo_conn(*, pos=None, ag=None, app_mode="operador", option_positions=None):
    return conn_real([pos or pos_rent()], ag=ag, app_mode=app_mode, option_positions=option_positions)


def ag_set(c, uid="u1", **kw):
    ag = dict(db.kv_get(c, "agent", {}, user_id=uid))
    ag.update(kw)
    db.kv_set(c, "agent", ag, user_id=uid)


def pos_set(c, uid="u1", **kw):
    ps = db.kv_get(c, "positions", [], user_id=uid)
    ps[0].update(kw)
    db.kv_set(c, "positions", ps, user_id=uid)


def add_conta(c, uid, positions, *, app_mode="operador", server=False):
    store.ensure_defaults(c, user_id=uid)
    store.set_config(c, {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"},
                         "appMode": app_mode}, user_id=uid)
    db.kv_set(c, "positions", positions, user_id=uid)
    db.kv_set(c, "cash", 100000.0, user_id=uid)
    db.kv_set(c, "history", [], user_id=uid)
    db.kv_set(c, "agent", {"serverEnabled": server, "autonomous": True, "mode": "executar",
                           "maxOpsDia": 5}, user_id=uid)
    db.kv_set(c, "agentLog", [], user_id=uid)


def spec(price, as_of, trio=True):
    return dict(price=price, as_of=as_of, **(TRIO if trio else {}))


def getter_rent(inst, price, as_of, trio=True):
    return al.getter_de_ticks(inst, {"RENT3": spec(price, as_of, trio)})


def marca(estado, com_c=False):
    return {"stop": {"estado": estado, "salvoEm": STOP_CRIADA,
                     "precoRefSalvar": 28.40 if com_c else None,
                     "fonteRef": "brapi" if com_c else None,
                     "refEm": VESPERA_17 if com_c else None}}


def estado_marca(c, uid="u1"):
    m = ((db.kv_get(c, "positions", [], user_id=uid) or [{}])[0].get("marcoNaoValidado") or {}).get("stop")
    return m.get("estado") if isinstance(m, dict) else None


def vendeu(c, uid="u1"):
    return al.n_execucoes(c, uid) + al.n_vendas_history(c, uid)


def criada_em_ordem_rent(ctxs):
    out = []
    for ctx in ctxs:
        for o, _p, marco in ctx.ordens.values():
            if o.ticker == "RENT3" and marco == "stop":
                out.append(o.criada_em)
    return out


def afirmar_tick2_sem_gap(c, ctxs, antes, *, q2, inst2, ultimo2, regra_gap, motivo_gap, uid="u1"):
    """Asserção comum do tick-2: nenhuma execucao nova, history sem VENDA nova, nenhuma Decisao
    EXECUTAR por gap (R2 nem gap tardio, nem como R5), Ordem com criada_em >= 11/12 10:00; e o
    CONTRASTE do decidir puro com o carimbo GRAVADO (venda a 27,60)."""
    assert vendeu(c, uid) == antes, "nenhuma execucao nova no tick-2"
    for d in al.decisoes_de(ctxs):
        if d.acao is Acao.EXECUTAR:
            assert d.regra_id != "R2-GAP-ABERTURA", d
            assert d.motivo != "gap_da_abertura_executado_a_mercado", d
    for ce in criada_em_ordem_rent(ctxs):
        assert ce >= CRIADA_MIN, f"Ordem de RENT3 nasceu com criada_em {ce} antes do continuo"
    # contraste: sem o piso (carimbo da vespera) o motor puro VENDERIA por gap a 27,60
    [d] = al.decidir_puro("RENT3", 500, 28.0, D(18, 0, dia=10), q2, inst2, ultimo2)
    assert d.acao is Acao.EXECUTAR and d.regra_id == regra_gap and d.motivo == motivo_gap, d
    assert d.execucao.preco_execucao == 27.60


def precondicao_abertura(inst, q):
    from app import motor_insumos
    cot = motor_insumos.cotacao_do_getter("RENT3", q, inst, al.CAL)
    assert cot is not None and cot.abertura is not None, "tick-2 sem abertura provada: celula nao prova nada"


# ------------------------------------------------------------------ celulas
def _t1_padrao(c, mp):
    inst = D(10, 5, 30)
    al.semear_ultimo_tick(c, D(10, 2, 30))
    return al.rodar_tick(c, inst, getter_rent(inst, 27.89, D(10, 5)), mp)


def _t1_sem_prova(c, mp):
    """Tick-1 as 10:03:30 (1o tick), 28,10 asOf 10:03:00, SEM open/low/high (abertura sem prova)."""
    inst = D(10, 3, 30)
    al.semear_ultimo_tick(c, D(10, 0, 30))
    return al.rodar_tick(c, inst, getter_rent(inst, 28.10, D(10, 3), trio=False), mp)


CELULAS = {}


def celula(nome):
    def reg(fn):
        CELULAS[nome] = fn
        return fn
    return reg


@celula("sinalizar")
def _c_sinalizar(c, mp, variante="mode"):
    ag_set(c, mode="sinalizar") if variante == "mode" else store.set_config(c, {"appMode": "estudo"},
                                                                          user_id="u1")
    return dict(tick1=_t1_padrao, entre=lambda c: (ag_set(c, mode="executar"),
                                                   store.set_config(c, {"appMode": "operador"}, user_id="u1")))


@celula("sinalizar_estudo")
def _c_sinalizar_estudo(c, mp):
    return _c_sinalizar(c, mp, variante="estudo")


@celula("teto_diario")
def _c_teto_diario(c, mp):
    ag_set(c, maxOpsDia=3, opsToday=3, opsDate="2026-12-11")
    return dict(tick1=_t1_padrao, entre=lambda c: ag_set(c, maxOpsDia=10))


@celula("teto_operacao")
def _c_teto_operacao(c, mp):
    ag_set(c, maxValorOp=1000.0)           # < 500 x 27,60
    return dict(tick1=_t1_padrao, entre=lambda c: ag_set(c, maxValorOp=0.0))


CALL = {"id": "RENTC350", "underlying": "RENT3", "optionType": "call", "strike": 35.0,
        "expiration": "2027-03-19", "qty": 500, "avg": 0.8, "stop": None, "alvo": None,
        "abertaEm": "2026-12-09 12:00", "side": "vendida", "lastro": {"t": "RENT3", "qty": 500},
        "ivEntrada": None, "deltaEntrada": None, "hv21Entrada": None}


@celula("lastro")
def _c_lastro(c, mp):
    pos_set(c, qtyTravada=500)
    db.kv_set(c, "optionPositions", [dict(CALL)], user_id="u1")

    def entre(c):          # call encerrada: lastro liberado
        db.kv_set(c, "optionPositions", [], user_id="u1")
        pos_set(c, qtyTravada=0)
    return dict(tick1=_t1_padrao, entre=entre)


@celula("lado_errado")
def _c_lado_errado(c, mp):
    pos_set(c, marcoNaoValidado=marca("pendente"))

    def depois1(c):
        assert estado_marca(c) == "lado_errado"
    return dict(tick1=_t1_padrao, depois1=depois1)


@celula("rearme")
def _c_rearme(c, mp):
    pos_set(c, marcoNaoValidado=marca("lado_errado"))

    def tick1(c, mp):          # 28,10 asOf 10:05:00: lado certo -> a marca sai no tick de nascimento
        inst = D(10, 5, 30)
        al.semear_ultimo_tick(c, D(10, 2, 30))
        return al.rodar_tick(c, inst, getter_rent(inst, 28.10, D(10, 5)), mp)

    def depois1(c):
        assert estado_marca(c) is None, "piso de rearme: a marca sai no tick de nascimento sem executar"
    return dict(tick1=tick1, depois1=depois1)


@celula("r5_atraso")
def _c_r5(c, mp):
    # CUSTO ACEITO (revisao de 2026-12-13; DECISIONS 'Regra fora do laco, 2026-12-13', Custos
    # registrados): a 1a cotacao valida SEM prova de abertura consome o tick de nascimento do
    # marcador. Se a abertura do dia tinha cruzado o stop, o gap legitimo se perde no pregao e
    # sobra so a R3. Vinculo com a medicao D-08 (Gate 53-13 item 9 (c), condicao do criterio para
    # `on`): sem prova de abertura nao se vende por gap, e o tick de nascimento ja foi gasto.
    def depois1(c):
        assert "10:03:00" in repr(db.kv_get(c, "motorPisoArmacao", None, user_id=None)), \
            "marcador de RENT3 nasce com o asOf da 1a cotacao valida"
    return dict(tick1=_t1_sem_prova, depois1=depois1, tick2=(D(11, 30, 30), 28.10, D(11, 30), D(10, 3, 30)),
                regra_gap="R5-ATRASO", motivo_gap="gap_da_abertura_executado_a_mercado")


@celula("restart_com_marcador")
def _c_restart(c, mp):
    def entre(c):
        al.reiniciar_processo()          # restart: processo zerado, kv `motorPisoArmacao` fica
    return dict(tick1=_t1_sem_prova, entre=entre)


@celula("recusa_transitoria")
def _c_recusa(c, mp):
    original = db.transacao
    chamadas = {"n": 0}

    @contextmanager
    def trancada(conn):
        chamadas["n"] += 1
        raise sqlite3.OperationalError("database is locked")
        yield conn
    mp.setattr(db, "transacao", trancada)

    def depois1(c):
        assert chamadas["n"] >= 1, "o executor tentou aplicar e levou banco_ocupado"

    def entre(c):
        mp.setattr(db, "transacao", original)
    return dict(tick1=_t1_padrao, depois1=depois1, entre=entre)


PADRAO_T2 = (D(10, 15, 30), 28.10, D(10, 15), D(10, 12, 30))


@pytest.mark.parametrize("nome", ["sinalizar", "sinalizar_estudo", "teto_diario", "teto_operacao",
                                  "lastro", "lado_errado", "rearme", "r5_atraso",
                                  "recusa_transitoria", "restart_com_marcador"])
def test_nenhum_gap_depois_do_primeiro_tick_valido(monkeypatch, nome):
    c = novo_conn()
    ctxs = al.espiar_decisoes(monkeypatch)
    plano = CELULAS[nome](c, monkeypatch)
    plano["tick1"](c, monkeypatch)
    assert vendeu(c) == 0, "o tick-1 nao executa (a celula recusa ou impede)"
    if "depois1" in plano:
        plano["depois1"](c)
    if "entre" in plano:
        plano["entre"](c)
    n_ctx1 = len(ctxs)
    antes = vendeu(c)
    inst2, price2, as_of2, ultimo2 = plano.get("tick2", PADRAO_T2)
    al.semear_ultimo_tick(c, ultimo2)
    q2 = al.cotacao_de_tick("RENT3", inst2, **spec(price2, as_of2))
    precondicao_abertura(inst2, q2)
    al.rodar_tick(c, inst2, getter_rent(inst2, price2, as_of2), monkeypatch)
    if nome == "lado_errado":
        assert estado_marca(c) is None, "o tick-2 limpa a marca (lado certo) e nao executa"
    afirmar_tick2_sem_gap(c, ctxs[n_ctx1:], antes, q2=q2, inst2=inst2, ultimo2=ultimo2,
                          regra_gap=plano.get("regra_gap", "R2-GAP-ABERTURA"),
                          motivo_gap=plano.get("motivo_gap", "gatilho_cruzado_na_abertura"))
    # preco do tick sintetico dentro de [low, high]
    assert TRIO["low"] <= 27.60 <= TRIO["high"]


def test_nenhum_gap_depois_do_primeiro_tick_valido_conta_inelegivel_ate_14h(monkeypatch):
    """Celula `conta_inelegivel_ate_14h`: RENT3 so na conta u2 (Modo Estudo, fora do laco); u1 so
    com PETR4. O laco registra ticks as 10:05:30 e 13:57:30 (so u1 roda: RENT3 NAO e observado).
    As 14:00:30 u2 vira Modo Operador e o ciclo H-01 dela roda nesse tick (so protecao, cotacao de
    cache). Esse e o tick-2 -> nada executa: sem marcador de RENT3 e RENT3 nao observado antes, o
    piso e o 1o tick do processo (10:05:30). Leitura (A): a celula continua sem gap."""
    c = conn_real([pos_real(t="PETR4", stop=30.0, alvo=50.0, qty=100, avg=40.0)])
    add_conta(c, "u2", [pos_rent()], app_mode="estudo", server=False)
    ctxs = al.espiar_decisoes(monkeypatch)
    g_petr = al.getter_de_ticks(D(10, 5, 30), {"PETR4": dict(price=40.0, as_of=D(10, 5), open=40.0,
                                                           low=39.9, high=40.1)})
    al.semear_ultimo_tick(c, D(10, 2, 30))
    al.rodar_tick(c, D(10, 5, 30), g_petr, monkeypatch)
    g_petr2 = al.getter_de_ticks(D(13, 57, 30), {"PETR4": dict(price=40.0, as_of=D(13, 57), open=40.0,
                                                             low=39.9, high=40.1)})
    al.rodar_tick(c, D(13, 57, 30), g_petr2, monkeypatch)
    assert al.n_execucoes(c) == 0
    store.set_config(c, {"appMode": "operador"}, user_id="u2")        # vira elegivel as 14:00
    n_ctx1 = len(ctxs)
    inst2, price2, as_of2 = D(14, 0, 30), 28.10, D(14, 0)
    ultimo2 = D(13, 57, 30)
    al.semear_ultimo_tick(c, ultimo2)
    q2 = al.cotacao_de_tick("RENT3", inst2, **spec(price2, as_of2))
    precondicao_abertura(inst2, q2)
    al.rodar_tick(c, inst2, getter_rent(inst2, price2, as_of2), monkeypatch, escopo="u2",
                  somente_protecao=True)
    assert [x for x in ctxs[n_ctx1:]], "o ciclo H-01 de u2 decidiu no tick-2"
    afirmar_tick2_sem_gap(c, ctxs[n_ctx1:], 0, q2=q2, inst2=inst2, ultimo2=ultimo2,
                          regra_gap="R3-PREGAO-CONTINUO",
                          motivo_gap="gap_da_abertura_executado_a_mercado", uid="u2")


# ------------------------------------------------------------------ contrastes (precisam VENDER)
def test_laco_parado_restart_14h_gap_tardio_sai(monkeypatch):
    """Laco parado: nenhum tick no processo antes; o ciclo das 14:00:30 e o 1o tick, 28,10 asOf
    14:00:00, abertura 27,60 provada, motorUltimoTick ausente -> gap tardio a 27,60."""
    c = novo_conn()
    ctxs = al.espiar_decisoes(monkeypatch)
    inst = D(14, 0, 30)
    q = al.cotacao_de_tick("RENT3", inst, **spec(28.10, D(14, 0)))
    al.rodar_tick(c, inst, getter_rent(inst, 28.10, D(14, 0)), monkeypatch)
    rows = c.execute("SELECT regra_id, preco_execucao FROM execucoes").fetchall()
    assert rows == [("R3-PREGAO-CONTINUO", 27.60)], rows
    [d] = [x for x in al.decisoes_de(ctxs, "RENT3") if x.acao is Acao.EXECUTAR]
    assert d.motivo == "gap_da_abertura_executado_a_mercado"
    [p] = al.decidir_puro("RENT3", 500, 28.0, D(18, 0, dia=10), q, inst, None)
    assert (p.acao, p.regra_id, p.motivo, p.execucao.preco_execucao) == (
        d.acao, d.regra_id, d.motivo, 27.60)
    assert TRIO["low"] <= 27.60 <= TRIO["high"]


def test_ticker_observado_sem_cotacao_valida_ate_10h12_vende_r2(monkeypatch):
    """Leitura (A), revisao final 2026-12-13: contraste que PRECISA vender, fora do parametrizado.
    RENT3 observado no tick 10:05:30 (1o do processo) a 27,16 asOf da vespera (sem cotacao
    valida); o tick de nascimento 10:12:30 (price 27,89 asOf 10:12:00, trio) -> R2 a 27,60 com
    hora_gatilho 10:00, igual ao puro com o carimbo GRAVADO. Contraste no mesmo teste: com o tick
    das 10:05:30 em `avaliar=False` (RENT3 NAO observado) sai R3-PREGAO-CONTINUO a 27,89."""
    def cenario(avaliar):
        al.zerar_processo()
        c = novo_conn()
        ctxs = al.espiar_decisoes(monkeypatch)
        i1 = D(10, 5, 30)
        al.semear_ultimo_tick(c, D(10, 2, 30))
        g1 = al.getter_de_ticks(i1, {"RENT3": dict(price=27.16, as_of=D(17, 0, dia=10))})
        al.rodar_tick(c, i1, g1, monkeypatch, avaliar=avaliar)
        assert al.n_execucoes(c) == 0
        i2 = D(10, 12, 30)
        al.semear_ultimo_tick(c, D(10, 9, 30))
        al.rodar_tick(c, i2, getter_rent(i2, 27.89, D(10, 12)), monkeypatch)
        return c, ctxs, i2

    c, ctxs, i2 = cenario(avaliar=True)
    rows = c.execute("SELECT regra_id, preco_execucao, hora_gatilho FROM execucoes").fetchall()
    assert [(r[0], r[1]) for r in rows] == [("R2-GAP-ABERTURA", 27.60)], rows
    assert al.aware(rows[0][2]) == D(10, 0)
    [d] = [x for x in al.decisoes_de(ctxs, "RENT3") if x.acao is Acao.EXECUTAR]
    assert d.motivo == "gatilho_cruzado_na_abertura"
    q = al.cotacao_de_tick("RENT3", i2, **spec(27.89, D(10, 12)))
    [p] = al.decidir_puro("RENT3", 500, 28.0, D(18, 0, dia=10), q, i2, D(10, 9, 30))
    assert (p.regra_id, p.motivo, p.execucao.preco_execucao) == ("R2-GAP-ABERTURA",
                                                                 "gatilho_cruzado_na_abertura", 27.60)
    c2, ctxs2, _ = cenario(avaliar=False)
    rows2 = c2.execute("SELECT regra_id, preco_execucao FROM execucoes").fetchall()
    assert rows2 == [("R3-PREGAO-CONTINUO", 27.89)], rows2


def test_intervalmin_conta_nao_devida_no_nascimento_so_r3(monkeypatch):
    """Custo da leitura (A) literal com a D-12 (revisao rodada 1, sem reabrir decisao): u1 e u3
    avaliam no 10:05:30 (RENT3 observado, sem cotacao valida); no 10:12:30 so u1 e devida (u3 tem
    intervalMin maior) e vende por R2; u3 so volta no 10:27:30 e fica SO com a R3 (NADA), porque o
    marcador nasceu no 10:12 com o asOf 10:12:00."""
    c = novo_conn()
    add_conta(c, "u3", [pos_rent()], app_mode="operador", server=True)
    ctxs = al.espiar_decisoes(monkeypatch)
    i1 = D(10, 5, 30)
    al.semear_ultimo_tick(c, D(10, 2, 30))
    g1 = al.getter_de_ticks(i1, {"RENT3": dict(price=27.16, as_of=D(17, 0, dia=10))})
    al.rodar_tick(c, i1, g1, monkeypatch, escopo="u1")
    al.rodar_tick(c, i1, g1, monkeypatch, escopo="u3")
    i2 = D(10, 12, 30)
    al.semear_ultimo_tick(c, D(10, 9, 30))
    al.rodar_tick(c, i2, getter_rent(i2, 27.89, D(10, 12)), monkeypatch, escopo="u1")   # u3 nao e devida
    assert [(r[0], r[1]) for r in c.execute(
        "SELECT regra_id, preco_execucao FROM execucoes WHERE user_id = 'u1'").fetchall()] == [
        ("R2-GAP-ABERTURA", 27.60)]
    assert al.n_execucoes(c, "u3") == 0
    i3 = D(10, 27, 30)
    al.semear_ultimo_tick(c, D(10, 24, 30))
    n3 = len(ctxs)
    g3 = getter_rent(i3, 28.10, D(10, 27))
    al.rodar_tick(c, i3, g3, monkeypatch, escopo="u3")
    assert al.n_execucoes(c, "u3") == 0, "u3 nao vende por gap no tick seguinte ao nascimento"
    [ctx3] = ctxs[n3:]
    ds = [d for d in al.decisoes_de([ctx3], "RENT3") if ":stop:" in d.ordem_id]
    assert [(d.acao, d.regra_id) for d in ds] == [(Acao.NADA, "R3-PREGAO-CONTINUO")], ds
    assert ctx3.pisos["RENT3"] == D(10, 12).isoformat()
    # contraste: o puro com o carimbo GRAVADO venderia por gap neste tick
    q3 = al.cotacao_de_tick("RENT3", i3, **spec(28.10, D(10, 27)))
    [p] = al.decidir_puro("RENT3", 500, 28.0, D(18, 0, dia=10), q3, i3, D(10, 24, 30))
    assert p.acao is Acao.EXECUTAR and p.execucao.preco_execucao == 27.60, p


def test_caso_3_no_primeiro_tick_vende_r2(monkeypatch):
    """Marca stop pendente COM C (salvoEm vespera 18:00, precoRefSalvar 28,40, refEm 17:00): o 1o
    tick 10:12:30 a 28,10 asOf 10:12:00, trio de abertura -> 1 execucao R2 a 27,60,
    stopCriadaEm inalterado, igual ao decidir puro."""
    c = novo_conn(pos=pos_rent(marcoNaoValidado=marca("pendente", com_c=True)))
    ctxs = al.espiar_decisoes(monkeypatch)
    inst = D(10, 12, 30)
    al.semear_ultimo_tick(c, D(10, 9, 30))
    al.rodar_tick(c, inst, getter_rent(inst, 28.10, D(10, 12)), monkeypatch)
    rows = c.execute("SELECT regra_id, preco_execucao FROM execucoes").fetchall()
    assert rows == [("R2-GAP-ABERTURA", 27.60)], rows
    [d] = [x for x in al.decisoes_de(ctxs, "RENT3") if x.acao is Acao.EXECUTAR]
    assert d.motivo == "gatilho_cruzado_na_abertura"
    assert kv(c, "positions") == [], "posicao vendida"
    # stopCriadaEm nunca muda por limpeza de marca: o contexto montou a Ordem com o carimbo gravado
    assert [ce for ce in criada_em_ordem_rent(ctxs)] == [D(18, 0, dia=10)]
    q = al.cotacao_de_tick("RENT3", inst, **spec(28.10, D(10, 12)))
    [p] = al.decidir_puro("RENT3", 500, 28.0, D(18, 0, dia=10), q, inst, D(10, 9, 30))
    assert (p.regra_id, p.motivo, p.execucao.preco_execucao) == (d.regra_id, d.motivo, 27.60)
