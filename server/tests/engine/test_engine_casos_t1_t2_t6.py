"""Casos de referência T1, T2 e T6 com os preços reais do incidente (Fase 52, plano 03).

Fixtures: tests/engine/fixtures/candles5m (Yahoo 5m, `timestamp` = INÍCIO da
barra, OHLC arredondado a 0,01). Toda Execucao passa por `checar_faixa` (D-15).
"""
from datetime import date, datetime, timedelta

import pytest

from boris_engine import (
    BRT, Acao, CalendarioB3, Cotacao, EstadoMotor, Execucao, Lado, Ordem, Sessao,
    TipoOrdem, VERSAO_MOTOR,
)
from boris_engine.decidir import decidir
from boris_engine.regras import validar_ordem_ao_salvar
from tests.engine.apoio_fixtures import (
    candle_em, candles_do_dia, carregar_candles, checar_faixa, primeiro_candle_do_dia,
)

CAL = CalendarioB3()


def dt(d, h, m, s=0, mes=12):
    return datetime(2026, mes, d, h, m, s, tzinfo=BRT)


def cot(ticker, preco, as_of, fonte="brapi", abertura=None, negocio=True,
        sessao=Sessao.CONTINUO, minima=None, maxima=None):
    return Cotacao(ticker=ticker, preco=preco, as_of=as_of, fonte=fonte, sessao=sessao,
                   houve_negocio_no_dia=negocio, abertura=abertura,
                   minima=minima, maxima=maxima)


def estado(ordem, chaves=frozenset(), ultimo_tick_em=None):
    return EstadoMotor(ordens=(ordem,), chaves_executadas=frozenset(chaves),
                       ultimo_tick_em=ultimo_tick_em)


# ------------------------------------------------------------ apoio (loader/checador)

def test_loader_pula_barras_vazias_e_arredonda():
    candles = carregar_candles("RENT3")
    assert all(c.minima <= c.abertura <= c.maxima and c.minima <= c.fechamento <= c.maxima
               for c in candles)
    assert all(round(c.abertura, 2) == c.abertura for c in candles)
    assert all(c.inicio.tzinfo is not None for c in candles)
    assert [c.inicio for c in candles] == sorted(c.inicio for c in candles)
    assert carregar_candles("RENT3") is carregar_candles("RENT3")  # lru_cache


def test_loader_rent3_11_12_primeira_barra_valida_e_10_10():
    c = primeiro_candle_do_dia("RENT3", date(2026, 12, 11))
    assert c.inicio == dt(11, 10, 10)
    assert (c.abertura, c.maxima, c.minima, c.fechamento) == (27.89, 28.16, 27.78, 27.94)
    assert candle_em("RENT3", dt(11, 10, 5)) is None
    assert candle_em("RENT3", dt(11, 10, 12)).inicio == dt(11, 10, 10)
    assert candle_em("RENT3", dt(11, 10, 15)).fechamento == 27.80
    assert candles_do_dia("RENT3", date(2026, 12, 11))[0] == c


def _exec(regra, preco, hora, ordem_id="X"):
    return Execucao(ordem_id=ordem_id, preco_gatilho=preco, hora_gatilho=hora,
                    preco_execucao=preco, hora_execucao=hora, cotacao_as_of=hora,
                    fonte="t", regra_id=regra, versao_motor=VERSAO_MOTOR, atrasada=False,
                    chave_idempotencia="k")


def test_checador_nao_e_vacuo_rent3_27_16_falha():
    with pytest.raises(AssertionError, match="RENT3"):
        checar_faixa(_exec("R3-PREGAO-CONTINUO", 27.16, dt(11, 10, 12)), "RENT3")


def test_checador_nao_e_vacuo_mglu3_9_85_falha():
    with pytest.raises(AssertionError, match="MGLU3"):
        checar_faixa(_exec("R3-PREGAO-CONTINUO", 9.85, dt(4, 12, 31)), "MGLU3")


def test_checador_sem_candle_falha_explicitamente():
    with pytest.raises(AssertionError, match="sem candle"):
        checar_faixa(_exec("R3-PREGAO-CONTINUO", 27.9, dt(11, 10, 5)), "RENT3")


def test_checador_r2_usa_o_candle_da_hora_de_execucao():
    # NOTA (revisão A10): antes a R2 era comparada com o 1º candle do dia.
    # Agora vale o candle da hora de execução: 10:12 -> barra 10:10 [27,78; 28,16].
    checar_faixa(_exec("R2-GAP-ABERTURA", 27.89, dt(11, 10, 12)), "RENT3")
    with pytest.raises(AssertionError):
        checar_faixa(_exec("R2-GAP-ABERTURA", 27.16, dt(11, 10, 12)), "RENT3")


def test_checador_a10_r2_horas_depois_da_abertura_nao_passa():
    """RENT3 11/12 14:01: 27,89 está fora do candle 14:00 [27,68; 27,74]."""
    with pytest.raises(AssertionError, match="fora da faixa"):
        checar_faixa(_exec("R2-GAP-ABERTURA", 27.89, dt(11, 14, 1)), "RENT3")


# ------------------------------------------------------------ T1 (RENT3 11/12)

ORDEM_T1 = Ordem(id="T1", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="RENT3",
                 qtd=500, gatilho=28.00, criada_em=dt(9, 15, 0))


@pytest.mark.parametrize("negocio,motivo", [
    (True, "fora_do_pregao_corrente"),
    (False, "sem_negocio_no_dia"),
])
def test_t1_tick_a_cotacao_da_vespera_enfileira(negocio, motivo):
    """T1: 11/12 10:05:47, cotação 27,16 de 10/12 17:00 (fechamento oficial da
    véspera, incidente RENT3). Nunca pode virar execução a 27,16."""
    c = cot("RENT3", 27.16, dt(10, 17, 0), fonte="yahoo", negocio=negocio)
    ds = decidir(estado(ORDEM_T1), {"RENT3": c}, dt(11, 10, 5, 47), CAL)
    assert [(d.acao, d.regra_id, d.motivo) for d in ds] == [(Acao.ENFILEIRAR, "R1-FRESCOR", motivo)]
    assert all(d.execucao is None for d in ds)


def test_t1_tick_b_executa_na_abertura_real_27_89():
    """T1: 11/12 10:12, último 27,94 (fechamento da barra 10:10 da fixture,
    as_of 10:11 sintético), abertura real 27,89 (O da barra 10:10)."""
    abertura = primeiro_candle_do_dia("RENT3", date(2026, 12, 11)).abertura
    c0 = primeiro_candle_do_dia("RENT3", date(2026, 12, 11))
    c = cot("RENT3", 27.94, dt(11, 10, 11), abertura=abertura,
            minima=c0.minima, maxima=c0.maxima)
    ds = decidir(estado(ORDEM_T1, ultimo_tick_em=dt(11, 10, 5, 47)), {"RENT3": c},
                 dt(11, 10, 12), CAL)
    [d] = ds
    assert (d.acao, d.regra_id) == (Acao.EXECUTAR, "R2-GAP-ABERTURA")
    e = d.execucao
    assert e.preco_execucao == 27.89 and e.hora_gatilho == dt(11, 10, 0)
    assert e.atrasada is False
    checar_faixa(e, "RENT3")
    assert e.preco_execucao != 27.16


def test_t1_variante_ultimo_27_80_ainda_executa_a_abertura():
    """Precedência R2: relogio 10:16, último 27,80 (fechamento da barra 10:15)."""
    abertura = primeiro_candle_do_dia("RENT3", date(2026, 12, 11)).abertura
    c = cot("RENT3", 27.80, dt(11, 10, 15, 30), abertura=abertura, minima=27.78, maxima=28.16)
    [d] = decidir(estado(ORDEM_T1, ultimo_tick_em=dt(11, 10, 12)), {"RENT3": c},
                  dt(11, 10, 16), CAL)
    assert (d.acao, d.regra_id, d.execucao.preco_execucao) == (Acao.EXECUTAR, "R2-GAP-ABERTURA", 27.89)
    checar_faixa(d.execucao, "RENT3")


def test_t1_nenhuma_decisao_com_27_16():
    abertura = 27.89
    for relogio, ult, as_of in [(dt(11, 10, 5, 47), 27.16, dt(10, 17, 0)),
                                (dt(11, 10, 12), 27.94, dt(11, 10, 11)),
                                (dt(11, 10, 16), 27.80, dt(11, 10, 15, 30))]:
        c = cot("RENT3", ult, as_of, abertura=abertura, minima=27.78, maxima=28.16)
        for d in decidir(estado(ORDEM_T1), {"RENT3": c}, relogio, CAL):
            assert d.execucao is None or d.execucao.preco_execucao != 27.16


# ------------------------------------------------------------ T2 (MGLU3 04/12)

def test_t2_salvar_stop_venda_9_85_com_mercado_9_75_da_422():
    """T2: MGLU3 04/12 12:31, stop de venda 3.000 a 9,85 com mercado 9,75."""
    o = Ordem(id="T2", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="MGLU3",
              qtd=3000, gatilho=9.85)
    c = cot("MGLU3", 9.75, dt(4, 12, 31))
    v = validar_ordem_ao_salvar(o, c, dt(4, 12, 31, 30))
    assert (v.ok, v.codigo) == (False, 422)
    assert "vender a mercado" in v.sugestao


def test_t2_contraste_stop_salvo_executaria_9_75_nunca_9_85():
    o = Ordem(id="T2", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="MGLU3",
              qtd=3000, gatilho=9.85, criada_em=dt(4, 12, 31))
    c = cot("MGLU3", 9.75, dt(4, 12, 31, 30))
    [d] = decidir(estado(o), {"MGLU3": c}, dt(4, 12, 32), CAL)
    assert (d.acao, d.regra_id, d.execucao.preco_execucao) == (Acao.EXECUTAR, "R3-PREGAO-CONTINUO", 9.75)
    assert d.execucao.preco_execucao != 9.85
    checar_faixa(d.execucao, "MGLU3")  # barra 12:30: 9,70–9,79


ORDEM_T2 = Ordem(id="T2V", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="MGLU3",
                 qtd=3000, gatilho=9.70, criada_em=dt(4, 11, 0))


def test_t2_variante_stop_9_70_executa_a_9_68():
    # premissa lida da fixture: nenhuma barra entre 11:00 e 11:45 tocou 9,70.
    antes = [c for c in candles_do_dia("MGLU3", date(2026, 12, 4))
             if dt(4, 11, 0) <= c.inicio <= dt(4, 11, 45)]
    assert antes and all(c.minima > 9.70 for c in antes)
    c = cot("MGLU3", 9.68, dt(4, 11, 51), abertura=10.01)
    [d] = decidir(estado(ORDEM_T2), {"MGLU3": c}, dt(4, 11, 52), CAL)
    assert (d.acao, d.regra_id) == (Acao.EXECUTAR, "R3-PREGAO-CONTINUO")
    p = d.execucao.preco_execucao
    assert p == 9.68  # último negócio (abaixo do gatilho 9,70)
    checar_faixa(d.execucao, "MGLU3")  # barra 11:50: 9,68–9,77


@pytest.mark.parametrize("ultimo,esperado", [
    (9.69, 9.69),   # entre a mínima da barra (9,68) e o gatilho: executa no ÚLTIMO
    (9.68, 9.68),   # na mínima da barra
    (9.70, 9.70),   # exatamente no gatilho
    (9.72, None),   # acima do gatilho: não dispara
])
def test_t2_a_variante_nunca_acima_de_min_gatilho_ultimo(ultimo, esperado):
    """Revisão T-01: o caso único 9,68 não distinguia 'executa no último' de
    'executa no gatilho'. Aqui o preço é sempre min(gatilho, último) e nunca
    acima do último negócio."""
    c = cot("MGLU3", ultimo, dt(4, 11, 51), abertura=10.01)
    [d] = decidir(estado(ORDEM_T2), {"MGLU3": c}, dt(4, 11, 52), CAL)
    if esperado is None:
        assert d.acao is Acao.NADA and d.execucao is None
        return
    p = d.execucao.preco_execucao
    assert p == esperado == min(9.70, ultimo)
    assert p <= ultimo and p <= 9.70
    checar_faixa(d.execucao, "MGLU3")  # barra 11:50: 9,68–9,77


# ------------------------------------------------------------ T6 (idempotência)

def test_t6_mesmo_tick_duas_vezes_um_unico_executar():
    c = cot("MGLU3", 9.68, dt(4, 11, 51), abertura=10.01)
    [d1] = decidir(estado(ORDEM_T2), {"MGLU3": c}, dt(4, 11, 52), CAL)
    [d1b] = decidir(estado(ORDEM_T2), {"MGLU3": c}, dt(4, 11, 52), CAL)
    assert d1 == d1b and d1.chave_idempotencia == d1b.chave_idempotencia
    # executor simulado: grava a chave e reprocessa o mesmo tick
    [d2] = decidir(estado(ORDEM_T2, chaves={d1.chave_idempotencia}), {"MGLU3": c},
                   dt(4, 11, 52), CAL)
    assert (d2.acao, d2.regra_id, d2.motivo) == (Acao.NADA, "R8-IDEMPOTENCIA", "ja_executada")
    assert d2.chave_idempotencia == d1.chave_idempotencia
    assert sum(d.acao is Acao.EXECUTAR for d in (d1, d2)) == 1


def test_t6_chave_nao_depende_do_timestamp_do_tick():
    c1 = cot("MGLU3", 9.68, dt(4, 11, 51), abertura=10.01)
    c2 = cot("MGLU3", 9.68, dt(4, 11, 51, 40), abertura=10.01)
    [a] = decidir(estado(ORDEM_T2), {"MGLU3": c1}, dt(4, 11, 52), CAL)
    [b] = decidir(estado(ORDEM_T2), {"MGLU3": c2}, dt(4, 11, 53), CAL)
    assert a.chave_idempotencia == b.chave_idempotencia
