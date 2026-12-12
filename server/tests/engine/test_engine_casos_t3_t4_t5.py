"""Casos de referência T3, T4 e T5 (Fase 52, plano 04). Toda Execucao com
candle passa por `checar_faixa` (D-15).

T3 — lacuna do incidente 1: laço parado de 10:00 a 12:41 de 10/12/2026 (deploy
do PR #64 às 12:41); na retomada os stops acumulados executam juntos. Os
gatilhos reais dos stops de VIVT3 e WEGE3 NÃO constam em nenhuma fonte lida:
34,50 e 48,10 são SINTÉTICOS, escolhidos para cruzar dentro da lacuna (VIVT3 na
barra 11:40, WEGE3 na barra 10:15 da fixture).
"""
from datetime import date, datetime

from boris_engine import (
    BRT, Acao, CalendarioB3, Cotacao, EstadoMotor, Lado, Ordem, Sessao, TipoOrdem,
)
from boris_engine.decidir import decidir
from tests.engine.apoio_fixtures import candles_do_dia, checar_faixa

CAL = CalendarioB3()


def dt(d, h, m, s=0, mes=12):
    return datetime(2026, mes, d, h, m, s, tzinfo=BRT)


def cot(ticker, preco, as_of, fonte="brapi", abertura=None, negocio=True,
        sessao=Sessao.CONTINUO):
    return Cotacao(ticker=ticker, preco=preco, as_of=as_of, fonte=fonte, sessao=sessao,
                   houve_negocio_no_dia=negocio, abertura=abertura)


# ------------------------------------------------------------ T3

O_VIVT = Ordem(id="T3-VIVT3", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="VIVT3",
               qtd=100, gatilho=34.50, criada_em=dt(9, 18, 0))
O_WEGE = Ordem(id="T3-WEGE3", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="WEGE3",
               qtd=100, gatilho=48.10, criada_em=dt(9, 18, 0))


def candles_lacuna():
    return {t: tuple(c for c in candles_do_dia(t, date(2026, 12, 10)) if c.inicio < dt(10, 12, 42))
            for t in ("VIVT3", "WEGE3")}


def estado_t3(com_candles=True, chaves=frozenset()):
    return EstadoMotor(ordens=(O_VIVT, O_WEGE), chaves_executadas=frozenset(chaves),
                       ultimo_tick_em=dt(10, 10, 0, 0),
                       candles5m=candles_lacuna() if com_candles else {})


def cotacoes_retomada():
    as_of = dt(10, 12, 41)
    return {"VIVT3": cot("VIVT3", 34.40, as_of, abertura=34.70),
            "WEGE3": cot("WEGE3", 48.05, as_of, abertura=48.34)}


def test_t3_retomada_executa_os_dois_atrasados_com_hora_reconstruida():
    ds = decidir(estado_t3(), cotacoes_retomada(), dt(10, 12, 42), CAL)
    assert [d.acao for d in ds] == [Acao.EXECUTAR, Acao.EXECUTAR]
    por = {d.ordem_id: d for d in ds}
    v, w = por["T3-VIVT3"], por["T3-WEGE3"]
    for d in (v, w):
        assert d.regra_id == "R5-ATRASO" and d.execucao.regra_id == "R5-ATRASO"
        assert d.execucao.atrasada is True
        assert d.execucao.motivo_hora_gatilho is None
    assert (v.execucao.preco_execucao, w.execucao.preco_execucao) == (34.40, 48.05)
    assert v.execucao.hora_gatilho == dt(10, 11, 40)
    assert w.execucao.hora_gatilho == dt(10, 10, 15)
    assert v.chave_idempotencia != w.chave_idempotencia
    checar_faixa(v.execucao, "VIVT3")
    checar_faixa(w.execucao, "WEGE3")


def test_t3_sem_candles_mesmos_precos_e_hora_gatilho_none_com_motivo():
    ds = decidir(estado_t3(com_candles=False), cotacoes_retomada(), dt(10, 12, 42), CAL)
    assert [d.execucao.preco_execucao for d in ds] == [34.40, 48.05]
    for d in ds:
        assert d.execucao.atrasada is True and d.regra_id == "R5-ATRASO"
        assert d.execucao.hora_gatilho is None
        assert d.execucao.motivo_hora_gatilho == "sem_candles"


def test_t3_candles_sem_cruzamento_motivo_proprio():
    est = EstadoMotor(ordens=(O_VIVT,), ultimo_tick_em=dt(10, 10, 0, 0),
                      candles5m={"VIVT3": tuple(c for c in candles_do_dia("VIVT3", date(2026, 12, 10))
                                                if c.inicio < dt(10, 11, 0))})
    [d] = decidir(est, {"VIVT3": cotacoes_retomada()["VIVT3"]}, dt(10, 12, 42), CAL)
    assert d.execucao.hora_gatilho is None
    assert d.execucao.motivo_hora_gatilho == "gatilho_nao_encontrado_nos_candles"


def test_t3_reprocessar_com_chaves_gravadas_vira_nada():
    ds = decidir(estado_t3(), cotacoes_retomada(), dt(10, 12, 42), CAL)
    ds2 = decidir(estado_t3(chaves={d.chave_idempotencia for d in ds}),
                  cotacoes_retomada(), dt(10, 12, 43), CAL)
    assert [(d.acao, d.regra_id) for d in ds2] == [(Acao.NADA, "R8-IDEMPOTENCIA")] * 2


def test_t3_controle_as_10_00_nenhum_dispara():
    as_of = dt(10, 10, 0, 0)
    cs = {"VIVT3": cot("VIVT3", 34.70, as_of, abertura=34.70),
          "WEGE3": cot("WEGE3", 48.21, as_of, abertura=48.34)}
    est = EstadoMotor(ordens=(O_VIVT, O_WEGE), ultimo_tick_em=dt(10, 10, 0, 0))
    ds = decidir(est, cs, dt(10, 10, 0, 30), CAL)
    assert [d.acao for d in ds] == [Acao.NADA, Acao.NADA]
    assert all(d.execucao is None for d in ds)


def test_t3_sem_historico_de_tick_nao_marca_atrasada():
    """Sem `ultimo_tick_em` não há prova de tick perdido: R3 comum."""
    est = EstadoMotor(ordens=(O_VIVT,))
    [d] = decidir(est, {"VIVT3": cotacoes_retomada()["VIVT3"]}, dt(10, 12, 42), CAL)
    assert (d.regra_id, d.execucao.atrasada) == ("R3-PREGAO-CONTINUO", False)
