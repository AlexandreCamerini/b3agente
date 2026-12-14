"""Fase 53-11, Task 1: replay dos incidentes T1/T2/T3 pelo LOOP REAL (`agent.run_cycle_for` com
motor e executor de estado reais), em `on` e em `sombra`.

Contrato de comparacao (leitura (A), confirmada pelo Alex em 2026-12-13): o replay T1 com o laco
vivo compara com o `decidir` puro sobre o carimbo GRAVADO (stopCriadaEm, a vespera) e com a
expectativa da Fase 52 (`test_t1_tick_b_executa_na_abertura_real_27_89`), NUNCA com o `criada_em`
efetivo. So a variante "nao observado" compara com o efetivo.

Numeros dos casos: literais de tests/engine/test_engine_casos_t1_t2_t6.py e
test_engine_casos_t3_t4_t5.py. Se um numero divergir do motor puro, e achado do plano dono; o
teste NAO se ajusta."""
from datetime import date

import pytest

from app import db
from boris_engine.tipos import BRT, Acao
from tests.engine.apoio_fixtures import checar_faixa, primeiro_candle_do_dia
from tests.engine import apoio_loop as al
from tests.engine.apoio_loop import D, VESPERA_18

from .test_motor_ciclo_on import conn_real, kv, pos_real


@pytest.fixture(autouse=True)
def _loop_limpo(monkeypatch):
    al.preparar_ambiente(monkeypatch)
    yield
    al.zerar_processo()


def _c_rent():
    return conn_real([pos_real(t="RENT3", stop=28.0, alvo=40.0, qty=500, avg=30.0)])


def _c1_candle():
    c0 = primeiro_candle_do_dia("RENT3", date(2026, 12, 11))
    assert c0 is not None
    return c0


def _tick_a(c, monkeypatch, *, registrar=True, avaliar=True, modo="on", sem_frescor=False):
    """T1 tick A: 11/12 10:05:47, 27,16 com asOf 10/12 17:00 (fechamento da vespera)."""
    inst = D(10, 5, 47)
    al.semear_ultimo_tick(c, D(10, 0))
    g = al.getter_de_ticks(inst, {"RENT3": dict(price=27.16, as_of=D(17, 0, dia=10))},
                           sem_frescor=sem_frescor)
    return al.rodar_tick(c, inst, g, monkeypatch, registrar=registrar, avaliar=avaliar, modo=modo)


def _spec_b():
    c0 = _c1_candle()
    return dict(price=27.94, as_of=D(10, 11), open=c0.abertura, low=c0.minima, high=c0.maxima)


def _tick_b(c, monkeypatch, *, modo="on"):
    """T1 tick B: 11/12 10:12, ultimo 27,94 (asOf 10:11), abertura real 27,89 provada."""
    inst = D(10, 12)
    g = al.getter_de_ticks(inst, {"RENT3": _spec_b()})
    return al.rodar_tick(c, inst, g, monkeypatch, modo=modo)


def _puro_b(criada_em, ultimo_tick):
    inst = D(10, 12)
    q = al.cotacao_de_tick("RENT3", inst, **_spec_b())
    return al.decidir_puro("RENT3", 500, 28.0, criada_em, q, inst, ultimo_tick)


def _linha(c):
    return c.execute("SELECT regra_id, preco_execucao, hora_gatilho, motivo_hora_gatilho, qtd "
                     "FROM execucoes ORDER BY id").fetchall()


# ===================================================================== T1
def test_t1_laco_vivo_r2_a_27_89_igual_ao_puro_sobre_o_carimbo_gravado(monkeypatch):
    c = _c_rent()
    _tick_a(c, monkeypatch)                                   # tick A avalia u1: RENT3 observado
    assert al.n_execucoes(c) == 0, "27,16 da vespera nunca vira execucao"
    assert al.n_vendas_history(c) == 0
    _tick_b(c, monkeypatch)
    rows = _linha(c)
    assert len(rows) == 1, rows
    regra, preco, hora_gat, motivo, qtd = rows[0]
    assert (regra, preco, qtd) == ("R2-GAP-ABERTURA", 27.89, 500), rows
    assert al.aware(hora_gat) == D(10, 0)
    for e in al.execucoes_como_objetos(c):
        checar_faixa(e, "RENT3")                                # zero violacoes de faixa
    # contraste: puro com o carimbo GRAVADO (stopCriadaEm = vespera 18:00) e ultimo tick 10:05:47
    [d] = _puro_b(D(18, 0, dia=10), D(10, 5, 47))
    assert d.acao is Acao.EXECUTAR and d.regra_id == "R2-GAP-ABERTURA"
    assert d.execucao.preco_execucao == 27.89 == preco
    assert d.execucao.hora_gatilho == D(10, 0)
    assert kv(c, "positions") == [], "posicao vendida"


def test_t1_primeiro_tick_do_processo_r2_a_27_89(monkeypatch):
    """Variante: o tick das 10:05:47 so semeia `motorUltimoTick` e NAO registra tick (processo
    novo as 10:12): o 10:12 e o 1o tick do processo e sai a mesma R2 a 27,89."""
    c = _c_rent()
    al.semear_ultimo_tick(c, D(10, 5, 47))
    _tick_b(c, monkeypatch)
    rows = _linha(c)
    assert [(r[0], r[1]) for r in rows] == [("R2-GAP-ABERTURA", 27.89)], rows
    for e in al.execucoes_como_objetos(c):
        checar_faixa(e, "RENT3")
    [d] = _puro_b(D(18, 0, dia=10), D(10, 5, 47))
    assert (d.regra_id, d.execucao.preco_execucao) == ("R2-GAP-ABERTURA", 27.89)


def test_t1_nao_observado_contraste_literal_da_a_vende_r3_a_27_94(monkeypatch):
    """Contraste literal da leitura (A): o tick das 10:05:47 so e REGISTRADO (`avaliar=False`):
    RENT3 nao e observado, o piso e 10:05:47 e a R2 nao cabe; sai R3 a 27,94, igual ao
    `decidir` puro com o `criada_em` EFETIVO 10:05:47 (unico caso comparado com o efetivo)."""
    c = _c_rent()
    _tick_a(c, monkeypatch, avaliar=False)
    assert al.n_execucoes(c) == 0
    _tick_b(c, monkeypatch)
    rows = _linha(c)
    assert len(rows) == 1, rows
    regra, preco, hora_gat, motivo, qtd = rows[0]
    assert (regra, preco) == ("R3-PREGAO-CONTINUO", 27.94), rows
    assert al.aware(hora_gat) == D(10, 11)
    for e in al.execucoes_como_objetos(c):
        checar_faixa(e, "RENT3")
    [d] = _puro_b(D(10, 5, 47), D(10, 5, 47))                  # criada_em EFETIVO
    assert (d.acao, d.regra_id, d.execucao.preco_execucao) == (Acao.EXECUTAR, "R3-PREGAO-CONTINUO", 27.94)
    assert d.motivo == "gatilho_atingido"
    # e o carimbo gravado daria R2 (a diferenca entre (A) e o piso do 1o tick)
    [dg] = _puro_b(D(18, 0, dia=10), D(10, 5, 47))
    assert dg.regra_id == "R2-GAP-ABERTURA"


# ===================================================================== T2
def test_t2_mglu3_stop_9_70_executa_a_9_68_dentro_da_faixa(monkeypatch):
    stop_em = "2026-12-04T11:00:00-03:00"
    c = conn_real([pos_real(t="MGLU3", stop=9.70, alvo=14.0, qty=3000, avg=11.0,
                            stopCriadaEm=stop_em, alvoCriadaEm=stop_em)])
    inst = D(11, 52, dia=4)
    al.semear_ultimo_tick(c, D(11, 48, dia=4))                  # ultimo tick 4 min antes
    spec = dict(price=9.68, as_of=D(11, 51, dia=4))
    al.rodar_tick(c, inst, al.getter_de_ticks(inst, {"MGLU3": spec}), monkeypatch)
    rows = _linha(c)
    assert len(rows) == 1, rows
    assert (rows[0][0], rows[0][1], rows[0][4]) == ("R3-PREGAO-CONTINUO", 9.68, 3000), rows
    for e in al.execucoes_como_objetos(c):
        checar_faixa(e, "MGLU3")                                  # barra 11:50: 9,68-9,77
    q = al.cotacao_de_tick("MGLU3", inst, **spec)
    [d] = al.decidir_puro("MGLU3", 3000, 9.70, D(11, 0, dia=4), q, inst, D(11, 48, dia=4))
    assert (d.acao, d.regra_id, d.execucao.preco_execucao) == (Acao.EXECUTAR, "R3-PREGAO-CONTINUO", 9.68)


# ===================================================================== T3
def test_t3_retomada_r5_atrasada_sem_candles_precos_34_40_e_48_05(monkeypatch):
    s = "2026-12-09T18:00:00-03:00"
    c = conn_real([pos_real(t="VIVT3", stop=34.50, alvo=60.0, qty=100, avg=40.0, posicaoId="pv",
                            stopCriadaEm=s, alvoCriadaEm=s),
                   pos_real(t="WEGE3", stop=48.10, alvo=80.0, qty=100, avg=55.0, posicaoId="pw",
                            stopCriadaEm=s, alvoCriadaEm=s)])
    # NOTA: `dt(10, 12, 42)` dos testes de engine e dia 10, 12:42:00 (deploy do incidente as 12:41),
    # nao 10:12:42 como diz o texto do plano 53-11; o valor do motor puro e o de 12:42.
    inst = D(12, 42, dia=10)
    al.semear_ultimo_tick(c, D(10, 0, dia=10))                  # motorUltimoTick 10:00
    as_of = D(12, 41, dia=10)
    # `cot(..., abertura=...)` dos testes de engine: so a abertura, sem o trio low/high
    specs = {"VIVT3": dict(price=34.40, as_of=as_of, open=34.70, low=None, high=None),
             "WEGE3": dict(price=48.05, as_of=as_of, open=48.34, low=None, high=None)}
    al.rodar_tick(c, inst, al.getter_de_ticks(inst, specs), monkeypatch)
    rows = c.execute("SELECT ticker, regra_id, preco_execucao, hora_gatilho, motivo_hora_gatilho, atrasada "
                     "FROM execucoes ORDER BY ticker").fetchall()
    assert [(r[0], r[1], r[2]) for r in rows] == [("VIVT3", "R5-ATRASO", 34.40),
                                                  ("WEGE3", "R5-ATRASO", 48.05)], rows
    for r in rows:
        assert r[3] is None and r[4] == "sem_candles" and r[5] == 1, r
    for e in al.execucoes_como_objetos(c):
        checar_faixa(e, "VIVT3" if e.preco_execucao < 40 else "WEGE3")
    # contraste: `decidir` puro com o carimbo gravado (09/12 18:00) e o ultimo tick das 10:00
    for t, gat, preco in (("VIVT3", 34.50, 34.40), ("WEGE3", 48.10, 48.05)):
        q = al.cotacao_de_tick(t, inst, **specs[t])
        [d] = al.decidir_puro(t, 100, gat, D(18, 0, dia=9), q, inst, D(10, 0, dia=10))
        assert (d.acao, d.regra_id, d.execucao.preco_execucao) == (Acao.EXECUTAR, "R5-ATRASO", preco)
        assert d.execucao.hora_gatilho is None and d.execucao.motivo_hora_gatilho == "sem_candles"


# ===================================================================== sombra
def test_t1_sombra_legado_vende_27_16_e_motor_enfileira_com_linha_divergente(monkeypatch):
    """Sombra, getter SEM a chave `frescor` (pre-quick 0.5): o legado nao ve o atraso e vende a
    27,16 (o incidente); o motor ENFILEIRA (cotacao da vespera) e a divergencia fica rotulada
    em `execucoes_sombra`. `execucoes` (so do on) fica vazia."""
    c = _c_rent()
    _tick_a(c, monkeypatch, modo="sombra", sem_frescor=True)
    assert al.n_execucoes(c) == 0
    hist = [h for h in db.kv_get(c, "history", [], user_id="u1") if h.get("type") == "VENDA"]
    assert len(hist) == 1 and hist[0]["price"] == 27.16, hist
    rows = c.execute("SELECT acao_motor, regra_motor, executou_legado, preco_legado, divergente, rotulos "
                     "FROM execucoes_sombra WHERE ticker = 'RENT3' AND tipo_marco = 'stop'").fetchall()
    assert len(rows) == 1, rows
    acao, regra, exec_leg, preco_leg, div, rotulos = rows[0]
    assert acao == "ENFILEIRAR" and regra == "R1-FRESCOR", rows
    assert exec_leg == 1 and preco_leg == 27.16 and div == 1, rows
    assert rotulos and rotulos != "[]", "divergencia sem rotulo"
