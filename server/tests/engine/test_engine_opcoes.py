"""Unitários de R6 (avaliar_perna_vinculada) e R7 (avaliar_vencimento), plano 04."""
from datetime import date, datetime, time

import pytest

from boris_engine import (
    BRT, Acao, CalendarioB3, Cotacao, Evento, Lado, Ordem, PosicaoOpcao, Sessao, TipoOrdem,
)
from boris_engine.opcoes import ResultadoPerna, avaliar_perna_vinculada, avaliar_vencimento

CAL = CalendarioB3()


def dt(d, h, m, s=0, mes=12):
    return datetime(2026, mes, d, h, m, s, tzinfo=BRT)


def cot(ticker, preco, as_of, sessao=Sessao.CONTINUO, negocio=True):
    return Cotacao(ticker, preco, as_of, "brapi", sessao, negocio)


def pos(tipo="CALL", posicao="VENDIDA", strike=36.40, venc=date(2026, 12, 4)):
    return PosicaoOpcao("P1", "VIVTL364W1", "VIVT3", tipo, posicao, 100, strike, venc)


def stop(lado=Lado.VENDA, ticker="VIVT3", perna="P1"):
    return Ordem("O1", TipoOrdem.STOP_LOSS, lado, ticker, 100, 34.5, perna_vinculada_id=perna)


INICIO = dt(2, 10, 0)
AGORA = dt(2, 12, 0)
FRESCA = cot("VIVTL364W1", 0.05, dt(2, 11, 59))


def perna(ordem=None, p="auto", c=FRESCA, agora=AGORA):
    return avaliar_perna_vinculada(ordem or stop(), pos() if p == "auto" else p, c, agora,
                                   max_idade_s=900, inicio_continuo=INICIO)


# ---------------------------------------------------------------- R6

def test_perna_ok_devolve_preco_da_call():
    r = perna()
    assert r == ResultadoPerna(True, None, 0.05)


@pytest.mark.parametrize("o,p", [
    (stop(perna=None), pos()),                       # sem vínculo
    (stop(lado=Lado.COMPRA), pos()),                 # só venda da ação
    (stop(), pos(tipo="PUT")),                       # put não é descoberta de ação
    (stop(), pos(posicao="COMPRADA")),               # call comprada não obriga recompra
    (stop(ticker="WEGE3"), pos()),                   # outro subjacente
])
def test_link_irrelevante_nao_aplica(o, p):
    r = avaliar_perna_vinculada(o, p, FRESCA, AGORA, max_idade_s=900, inicio_continuo=INICIO)
    assert r.aplica is False and r.bloqueio_motivo is None and r.preco_recompra is None


def test_vinculo_sem_posicao_bloqueia():
    r = perna(p=None)
    assert (r.aplica, r.bloqueio_motivo) == (True, "perna_vinculada_ausente")


def test_sem_cotacao_da_call_bloqueia():
    r = perna(c=None)
    assert r.aplica and r.bloqueio_motivo == "perna_vinculada_sem_cotacao_valida:sem_cotacao"
    assert r.preco_recompra is None


@pytest.mark.parametrize("c,motivo", [
    (cot("VIVTL364W1", 0.05, dt(2, 11, 0)), "cotacao_atrasada"),
    (cot("VIVTL364W1", 0.05, dt(2, 11, 59), negocio=False), "sem_negocio_no_dia"),
    (cot("VIVTL364W1", 0.05, dt(1, 17, 0)), "fora_do_pregao_corrente"),
    (cot("VIVTL364W1", 0.0, dt(2, 11, 59)), "preco_invalido"),
    (cot("VIVTL364W1", 0.05, dt(2, 11, 59), sessao=Sessao.CALL), "sessao_nao_continua"),
])
def test_call_reprovada_na_r1_bloqueia(c, motivo):
    r = perna(c=c)
    assert r.bloqueio_motivo == f"perna_vinculada_sem_cotacao_valida:{motivo}"


# ---------------------------------------------------------------- R7

def ordem_v():
    return Ordem("V1", TipoOrdem.VENCIMENTO, Lado.COMPRA, "VIVTL364W1", 100, 36.40,
                 perna_vinculada_id="P1")


def venc(p, c, agora, **kw):
    return avaliar_vencimento(ordem_v(), p, c, agora, CAL, **kw)


def fechamento(preco, as_of=dt(4, 18, 0)):
    return cot("VIVT3", preco, as_of, sessao=Sessao.FECHADO)


def test_posicao_ausente_rejeita():
    r = venc(None, fechamento(34), dt(4, 18, 0))
    assert (r.acao, r.motivo) == (Acao.REJEITAR, "posicao_opcao_ausente")


def test_antes_do_dia():
    assert venc(pos(), fechamento(34), dt(3, 18, 0)).motivo == "antes_do_vencimento"
    assert venc(pos(), fechamento(34), dt(3, 18, 0)).acao is Acao.NADA


def test_corte_parametrizavel():
    r = venc(pos(), fechamento(34, dt(4, 17, 56)), dt(4, 17, 56), corte=time(17, 55))
    assert r.evento is Evento.VENCIMENTO_SEM_EXERCICIO
    assert venc(pos(), fechamento(34), dt(4, 17, 59, 59)).motivo == "antes_do_fim_do_pregao"


@pytest.mark.parametrize("c", [
    None,
    cot("VIVT3", 34, dt(4, 16, 0)),                      # antes do fim do contínuo
    cot("VIVT3", 34, dt(3, 18, 0)),                      # outro dia
    cot("VIVT3", 34, datetime(2026, 12, 4, 18, 0)),      # sem fuso
    cot("VIVT3", 34, dt(4, 18, 30)),                     # no futuro
])
def test_sem_fechamento_do_dia(c):
    r = venc(pos(), c, dt(4, 18, 0))
    assert (r.acao, r.motivo) == (Acao.ENFILEIRAR, "sem_fechamento_do_dia")


def test_fechamento_invalido():
    r = venc(pos(), fechamento(0.0), dt(4, 18, 0))
    assert (r.acao, r.motivo) == (Acao.ENFILEIRAR, "fechamento_invalido")


@pytest.mark.parametrize("tipo,posicao,fech,evento,acao", [
    ("CALL", "VENDIDA", 36.41, Evento.ATRIBUICAO, Acao.EXECUTAR),
    ("CALL", "VENDIDA", 36.40, Evento.VENCIMENTO_SEM_EXERCICIO, Acao.EXECUTAR),
    ("CALL", "VENDIDA", 30.0, Evento.VENCIMENTO_SEM_EXERCICIO, Acao.EXECUTAR),
    ("PUT", "VENDIDA", 36.39, Evento.ATRIBUICAO, Acao.EXECUTAR),
    ("PUT", "VENDIDA", 36.40, Evento.VENCIMENTO_SEM_EXERCICIO, Acao.EXECUTAR),
    ("PUT", "VENDIDA", 40.0, Evento.VENCIMENTO_SEM_EXERCICIO, Acao.EXECUTAR),
    ("CALL", "COMPRADA", 30.0, Evento.VENCIMENTO_SEM_EXERCICIO, Acao.EXECUTAR),
    ("CALL", "COMPRADA", 40.0, None, Acao.ENFILEIRAR),
    ("PUT", "COMPRADA", 30.0, None, Acao.ENFILEIRAR),
])
def test_matriz_de_exercicio(tipo, posicao, fech, evento, acao):
    r = venc(pos(tipo, posicao), fechamento(fech), dt(4, 18, 0))
    assert (r.acao, r.evento) == (acao, evento)
    assert r.preco_referencia == fech
    if acao is Acao.ENFILEIRAR:
        assert r.motivo == "exercicio_do_titular_aguarda_juiz"
