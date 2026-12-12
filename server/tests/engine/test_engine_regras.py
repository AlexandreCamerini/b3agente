"""Regras puras R1, R2, R3, R4 e chave R8 (Fase 52, plano 03, tarefa 1).

Incidentes de origem: RENT3 11/12/2026 (vendeu a 27,16 = fechamento da véspera,
R1/R2) e MGLU3 04/12/2026 (stop de venda 9,85 com mercado 9,75, R4/R3).
"""
import hashlib
import math
from datetime import date, datetime, timedelta

import pytest

from boris_engine import (
    BRT, Acao, Cotacao, Lado, Ordem, ResultadoValidacao, Sessao, TipoOrdem,
)
from boris_engine.idempotencia import chave_idempotencia
from boris_engine.regras import (
    ResultadoRegra, avaliar_continuo, avaliar_frescor, avaliar_gap_abertura,
    validar_ordem_ao_salvar,
)

DIA = datetime(2026, 12, 11, 10, 30, tzinfo=BRT)


def cot(preco=27.94, as_of=DIA, sessao=Sessao.CONTINUO, negocio=True,
        abertura=None, ticker="RENT3"):
    return Cotacao(ticker=ticker, preco=preco, as_of=as_of, fonte="yahoo",
                   sessao=sessao, houve_negocio_no_dia=negocio, abertura=abertura)


def ordem(tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, gatilho=28.0, ticker="RENT3"):
    return Ordem(id="O1", tipo=tipo, lado=lado, ticker=ticker, qtd=100, gatilho=gatilho)


# ---------------------------------------------------------------- R1

def test_r1_ok_no_caso_feliz():
    assert avaliar_frescor(cot(), DIA + timedelta(minutes=5)) == (True, None)


@pytest.mark.parametrize("c,motivo", [
    (cot(sessao=Sessao.LEILAO), "sessao_nao_continua"),
    (cot(negocio=False), "sem_negocio_no_dia"),
    (cot(as_of=datetime(2026, 12, 11, 10, 30)), "carimbo_sem_fuso"),
    (cot(preco=float("nan")), "preco_invalido"),
    (cot(preco=float("inf")), "preco_invalido"),
    (cot(preco=0.0), "preco_invalido"),
    (cot(preco=-1.0), "preco_invalido"),
    (cot(as_of=datetime(2026, 12, 10, 17, 0, tzinfo=BRT)), "fora_do_pregao_corrente"),
])
def test_r1_um_caso_por_motivo(c, motivo):
    ok, m = avaliar_frescor(c, datetime(2026, 12, 11, 10, 31, tzinfo=BRT))
    assert (ok, m) == (False, motivo)


def test_r1_primeiro_defeito_vence_pela_ordem_de_checagem():
    c = cot(sessao=Sessao.FECHADO, negocio=False, preco=-1.0)
    assert avaliar_frescor(c, DIA) == (False, "sessao_nao_continua")
    c = cot(negocio=False, preco=-1.0)
    assert avaliar_frescor(c, DIA) == (False, "sem_negocio_no_dia")


def test_r1_idade_no_limite_900_ok_e_901_atrasada():
    assert avaliar_frescor(cot(), DIA + timedelta(seconds=900)) == (True, None)
    assert avaliar_frescor(cot(), DIA + timedelta(seconds=901)) == (False, "cotacao_atrasada")


def test_r1_limiar_e_parametro():
    assert avaliar_frescor(cot(), DIA + timedelta(seconds=61), max_idade_s=60) == (False, "cotacao_atrasada")
    assert avaliar_frescor(cot(), DIA + timedelta(seconds=60), max_idade_s=60) == (True, None)


def test_r1_carimbo_no_futuro_alem_da_tolerancia_e_recusado():
    # NOTA (revisão A8): este guardião antes travava "futuro conta idade 0"
    # (espelho de app.frescor). Revertido de propósito: erro de fuso deslocava
    # o carimbo 3 h e deixava cotação velha passar. Tolerância de 60 s.
    assert avaliar_frescor(cot(as_of=DIA + timedelta(seconds=1)), DIA) == (True, None)
    assert avaliar_frescor(cot(as_of=DIA + timedelta(seconds=60)), DIA) == (True, None)
    assert avaliar_frescor(cot(as_of=DIA + timedelta(seconds=61)), DIA) == (
        False, "cotacao_no_futuro")


def test_r1_a8_utc_rotulado_como_brt_nao_passa_como_fresca():
    # as_of 13:00 BRT na verdade 10:00 BRT mal rotulada; relógio 10:20.
    agora = DIA.replace(hour=10, minute=20)
    c = cot(as_of=agora.replace(hour=13, minute=0))
    assert avaliar_frescor(c, agora) == (False, "cotacao_no_futuro")


def test_r1_agora_ingenuo_levanta():
    with pytest.raises(ValueError):
        avaliar_frescor(cot(), datetime(2026, 12, 11, 10, 31))


def test_r1_preco_bool_ou_texto_e_invalido():
    assert avaliar_frescor(cot(preco=True), DIA) == (False, "preco_invalido")
    assert avaliar_frescor(cot(preco="27"), DIA) == (False, "preco_invalido")


PARES_PARIDADE = [
    (datetime(2026, 12, 11, 10, 30, tzinfo=BRT), datetime(2026, 12, 11, 10, 40, tzinfo=BRT), None),
    (datetime(2026, 12, 11, 10, 30, tzinfo=BRT), datetime(2026, 12, 11, 10, 46, tzinfo=BRT), None),
    (datetime(2026, 12, 10, 17, 0, tzinfo=BRT), datetime(2026, 12, 11, 10, 5, 47, tzinfo=BRT), None),
    (datetime(2026, 12, 11, 10, 31, tzinfo=BRT), datetime(2026, 12, 11, 10, 30, tzinfo=BRT), None),
    (datetime(2026, 12, 11, 9, 50, tzinfo=BRT), datetime(2026, 12, 11, 10, 1, tzinfo=BRT),
     datetime(2026, 12, 11, 10, 0, tzinfo=BRT)),
]


@pytest.mark.parametrize("as_of,agora,inicio", PARES_PARIDADE)
def test_r1_paridade_com_app_frescor(monkeypatch, as_of, agora, inicio):
    """R1 do motor e o R1 mínimo da quick 0.5 (app.frescor) concordam."""
    frescor = pytest.importorskip("app.frescor")
    monkeypatch.delenv("B3_DEV_MERCADO_ABERTO", raising=False)
    monkeypatch.delenv("B3_MOTOR_MAX_IDADE_COTACAO_S", raising=False)
    ref = frescor.avaliar(int(as_of.timestamp()), agora, max_idade_s_=900)
    ok, motivo = avaliar_frescor(cot(as_of=as_of), agora, 900, inicio_continuo=inicio)
    assert ok == ref["ok"]
    assert motivo == ref["motivo"]


def test_r1_inicio_continuo_barra_leilao_de_pre_abertura():
    """Cotação das 09:50 lida às 10:01 não é negócio do contínuo."""
    c = cot(as_of=datetime(2026, 12, 11, 9, 50, tzinfo=BRT))
    agora = datetime(2026, 12, 11, 10, 1, tzinfo=BRT)
    assert avaliar_frescor(c, agora) == (True, None)
    ini = datetime(2026, 12, 11, 10, 0, tzinfo=BRT)
    assert avaliar_frescor(c, agora, inicio_continuo=ini) == (False, "fora_do_pregao_corrente")


# ---------------------------------------------------------------- R2

def test_r2_stop_venda_executa_na_abertura_mesmo_com_ultimo_abaixo():
    r = avaliar_gap_abertura(ordem(gatilho=28.0), cot(preco=27.80, abertura=27.89))
    assert r == ResultadoRegra(Acao.EXECUTAR, "R2-GAP-ABERTURA", r.motivo, 27.89)


def test_r2_stop_venda_abertura_acima_do_gatilho_segue_para_r3():
    assert avaliar_gap_abertura(ordem(gatilho=28.0), cot(preco=27.80, abertura=28.10)) is None


def test_r2_sem_abertura_com_disparo_possivel_enfileira():
    r = avaliar_gap_abertura(ordem(gatilho=28.0), cot(preco=27.80, abertura=None))
    assert r.acao is Acao.ENFILEIRAR and r.regra_id == "R2-GAP-ABERTURA"
    assert r.motivo == "sem_abertura" and r.preco_execucao is None


def test_r2_sem_abertura_sem_disparo_possivel_segue():
    assert avaliar_gap_abertura(ordem(gatilho=28.0), cot(preco=28.5, abertura=None)) is None


def test_r2_stop_compra_executa_na_abertura():
    o = ordem(lado=Lado.COMPRA, gatilho=10.0)
    r = avaliar_gap_abertura(o, cot(preco=10.1, abertura=10.20))
    assert (r.acao, r.preco_execucao) == (Acao.EXECUTAR, 10.20)
    assert avaliar_gap_abertura(o, cot(preco=9.9, abertura=9.95)) is None


def test_r2_alvo_venda_executa_no_limite_nunca_melhor():
    r = avaliar_gap_abertura(ordem(TipoOrdem.ALVO, Lado.VENDA, 30.0), cot(preco=30.6, abertura=30.50))
    assert (r.acao, r.preco_execucao, r.regra_id) == (Acao.EXECUTAR, 30.0, "R2-GAP-ABERTURA")


def test_r2_alvo_compra_executa_no_limite():
    r = avaliar_gap_abertura(ordem(TipoOrdem.ALVO, Lado.COMPRA, 20.0), cot(preco=19.4, abertura=19.50))
    assert (r.acao, r.preco_execucao) == (Acao.EXECUTAR, 20.0)


def test_r2_trailing_se_comporta_como_stop_loss():
    r = avaliar_gap_abertura(ordem(TipoOrdem.TRAILING, Lado.VENDA, 28.0), cot(preco=27.8, abertura=27.89))
    assert (r.acao, r.preco_execucao) == (Acao.EXECUTAR, 27.89)


def test_r2_stop_gain_se_comporta_como_alvo():
    r = avaliar_gap_abertura(ordem(TipoOrdem.STOP_GAIN, Lado.VENDA, 30.0), cot(preco=30.6, abertura=30.50))
    assert (r.acao, r.preco_execucao) == (Acao.EXECUTAR, 30.0)


# ---------------------------------------------------------------- R3

@pytest.mark.parametrize("tipo,lado,gat,ultimo,esperado", [
    (TipoOrdem.STOP_LOSS, Lado.VENDA, 9.70, 9.68, 9.68),
    (TipoOrdem.STOP_LOSS, Lado.VENDA, 9.70, 9.75, None),
    (TipoOrdem.STOP_LOSS, Lado.COMPRA, 10.00, 10.05, 10.05),
    (TipoOrdem.STOP_LOSS, Lado.COMPRA, 10.00, 9.95, None),
    (TipoOrdem.ALVO, Lado.VENDA, 30.00, 30.40, 30.00),
    (TipoOrdem.ALVO, Lado.VENDA, 30.00, 29.90, None),
    (TipoOrdem.ALVO, Lado.COMPRA, 20.00, 19.80, 20.00),
    (TipoOrdem.ALVO, Lado.COMPRA, 20.00, 20.10, None),
    (TipoOrdem.TRAILING, Lado.VENDA, 9.70, 9.60, 9.60),
    (TipoOrdem.STOP_GAIN, Lado.VENDA, 30.00, 30.40, 30.00),
])
def test_r3_precos(tipo, lado, gat, ultimo, esperado):
    r = avaliar_continuo(ordem(tipo, lado, gat), cot(preco=ultimo))
    if esperado is None:
        assert (r.acao, r.regra_id, r.motivo) == (Acao.NADA, "R3-PREGAO-CONTINUO", "gatilho_nao_atingido")
        assert r.preco_execucao is None
    else:
        assert (r.acao, r.regra_id, r.preco_execucao) == (Acao.EXECUTAR, "R3-PREGAO-CONTINUO", esperado)


@pytest.mark.parametrize("ultimo", [round(9.0 + i * 0.05, 2) for i in range(0, 50)])
def test_r3_invariante_nunca_melhor_que_o_mercado(ultimo):
    # stop de venda: preço <= gatilho e <= último
    r = avaliar_continuo(ordem(TipoOrdem.STOP_LOSS, Lado.VENDA, 10.0), cot(preco=ultimo))
    if r.acao is Acao.EXECUTAR:
        assert r.preco_execucao <= 10.0 and r.preco_execucao <= ultimo
    # stop de compra: preço >= gatilho e >= último
    r = avaliar_continuo(ordem(TipoOrdem.STOP_LOSS, Lado.COMPRA, 10.0), cot(preco=ultimo))
    if r.acao is Acao.EXECUTAR:
        assert r.preco_execucao >= 10.0 and r.preco_execucao >= ultimo
    # alvo de venda: = gatilho <= último
    r = avaliar_continuo(ordem(TipoOrdem.ALVO, Lado.VENDA, 10.0), cot(preco=ultimo))
    if r.acao is Acao.EXECUTAR:
        assert r.preco_execucao == 10.0 and r.preco_execucao <= ultimo
    # alvo de compra: = gatilho >= último
    r = avaliar_continuo(ordem(TipoOrdem.ALVO, Lado.COMPRA, 10.0), cot(preco=ultimo))
    if r.acao is Acao.EXECUTAR:
        assert r.preco_execucao == 10.0 and r.preco_execucao >= ultimo


def test_r3_ordem_de_vencimento_nao_e_avaliada_aqui():
    o = Ordem(id="V", tipo=TipoOrdem.VENCIMENTO, lado=Lado.VENDA, ticker="X", qtd=1,
              gatilho=36.4)
    assert avaliar_continuo(o, cot()).acao is Acao.NADA


# ---------------------------------------------------------------- R4

def test_r4_stop_venda_acima_do_mercado_422_t2():
    """T2 base: stop de venda 9,85 com mercado 9,75 (MGLU3 04/12)."""
    as_of = datetime(2026, 12, 4, 12, 31, tzinfo=BRT)
    v = validar_ordem_ao_salvar(ordem(gatilho=9.85, ticker="MGLU3"), cot(9.75, as_of, ticker="MGLU3"), as_of + timedelta(seconds=1))
    assert isinstance(v, ResultadoValidacao)
    assert (v.ok, v.codigo, v.regra_id) == (False, 422, "R4-LADO-ERRADO")
    assert v.motivo == "stop_de_venda_acima_do_mercado"
    assert "vender a mercado" in v.sugestao
    assert v.cotacao_as_of == as_of


def test_r4_stop_venda_igual_ao_ultimo_422_e_abaixo_ok():
    assert validar_ordem_ao_salvar(ordem(gatilho=9.75), cot(9.75), DIA).codigo == 422
    v = validar_ordem_ao_salvar(ordem(gatilho=9.70), cot(9.75), DIA)
    assert (v.ok, v.codigo) == (True, None)


def test_r4_espelhos():
    v = validar_ordem_ao_salvar(ordem(lado=Lado.COMPRA, gatilho=10.0), cot(10.0), DIA)
    assert (v.ok, v.codigo, v.motivo) == (False, 422, "stop_de_compra_abaixo_do_mercado")
    assert "comprar a mercado" in v.sugestao
    assert validar_ordem_ao_salvar(ordem(lado=Lado.COMPRA, gatilho=10.1), cot(10.0), DIA).ok
    v = validar_ordem_ao_salvar(ordem(TipoOrdem.ALVO, Lado.VENDA, 30.0), cot(30.0), DIA)
    assert (v.ok, v.codigo) == (False, 422) and "vender a mercado" in v.sugestao
    assert validar_ordem_ao_salvar(ordem(TipoOrdem.ALVO, Lado.VENDA, 30.1), cot(30.0), DIA).ok
    v = validar_ordem_ao_salvar(ordem(TipoOrdem.ALVO, Lado.COMPRA, 20.0), cot(20.0), DIA)
    assert (v.ok, v.codigo) == (False, 422) and "comprar a mercado" in v.sugestao
    assert validar_ordem_ao_salvar(ordem(TipoOrdem.ALVO, Lado.COMPRA, 19.9), cot(20.0), DIA).ok


def test_r4_vencimento_ok_e_nunca_devolve_decisao():
    o = Ordem(id="V", tipo=TipoOrdem.VENCIMENTO, lado=Lado.VENDA, ticker="X", qtd=1, gatilho=36.4)
    v = validar_ordem_ao_salvar(o, cot(10.0), DIA)
    assert isinstance(v, ResultadoValidacao) and v.ok


# ---------------------------------------------------------------- R8

def test_r8_chave_sha256_estavel():
    k = chave_idempotencia("T1", date(2026, 12, 11), "R2-GAP-ABERTURA")
    esperado = hashlib.sha256("T1|2026-12-11|R2-GAP-ABERTURA".encode("utf-8")).hexdigest()
    assert k == esperado and len(k) == 64
    assert k != chave_idempotencia("T2", date(2026, 12, 11), "R2-GAP-ABERTURA")
    assert k != chave_idempotencia("T1", date(2026, 12, 12), "R2-GAP-ABERTURA")
    assert k != chave_idempotencia("T1", date(2026, 12, 11), "R3-PREGAO-CONTINUO")


# ---------------------------------------------------------------- R4 x R1 (A9)

def test_r4_a9_cotacao_velha_ou_fechada_nao_valida_stop():
    """MGLU3 04/12 12:31: stop 9,85 contra a cotação da véspera (9,90,
    FECHADO, sem negócio) dava ok e o tick seguinte executava na hora."""
    agora = datetime(2026, 12, 4, 12, 31, tzinfo=BRT)
    vespera = Cotacao(ticker="MGLU3", preco=9.90, as_of=datetime(2026, 12, 3, 18, 0, tzinfo=BRT),
                      fonte="yahoo", sessao=Sessao.FECHADO, houve_negocio_no_dia=False)
    v = validar_ordem_ao_salvar(ordem(gatilho=9.85, ticker="MGLU3"), vespera, agora)
    assert (v.ok, v.codigo) == (False, 409)
    assert v.motivo.startswith("sem_cotacao_valida_para_validar:")


@pytest.mark.parametrize("preco", [float("nan"), 0.0, None, -1.0])
def test_r4_a9_preco_invalido_nunca_e_ok(preco):
    for o in (ordem(gatilho=9.85), ordem(lado=Lado.COMPRA, gatilho=9.85)):
        v = validar_ordem_ao_salvar(o, cot(preco), DIA)
        assert (v.ok, v.codigo, v.motivo) == (
            False, 409, "sem_cotacao_valida_para_validar:preco_invalido")


def test_r4_a9_cotacao_atrasada_e_no_futuro_recusam():
    v = validar_ordem_ao_salvar(ordem(gatilho=27.0), cot(), DIA + timedelta(minutes=20))
    assert (v.ok, v.codigo) == (False, 409) and v.motivo.endswith("cotacao_atrasada")
    v = validar_ordem_ao_salvar(ordem(gatilho=27.0), cot(), DIA - timedelta(hours=3))
    assert (v.ok, v.codigo) == (False, 409) and v.motivo.endswith("cotacao_no_futuro")
