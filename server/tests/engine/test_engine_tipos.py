"""Contrato de dados do Motor de Decisão (Fase 52, plano 01, D-03)."""
from dataclasses import MISSING, FrozenInstanceError, fields
from datetime import date, datetime, timedelta, timezone

import pytest

import boris_engine
from boris_engine import (
    REGRAS, VERSAO_MOTOR, Acao, Candle5m, Cotacao, Decisao, EstadoMotor,
    Evento, Execucao, Lado, Ordem, PosicaoOpcao, ResultadoValidacao,
    SaudeLaco, Sessao, TipoOrdem,
)

T0 = datetime(2026, 12, 11, 10, 0, tzinfo=timezone(timedelta(hours=-3)))


def _ordem(**kw):
    base = dict(id="o1", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA,
                ticker="RENT3", qtd=100, gatilho=27.5)
    base.update(kw)
    return Ordem(**base)


def _opcao(**kw):
    base = dict(id="p1", ticker="VIVTL364W1", subjacente="VIVT3",
                tipo_opcao="CALL", posicao="VENDIDA", qtd=100, strike=36.4,
                vencimento=date(2026, 12, 4))
    base.update(kw)
    return PosicaoOpcao(**base)


def _nomes(enum):
    return [m.name for m in enum]


def test_importa_do_pacote():
    assert VERSAO_MOTOR == "1.0.0"
    assert boris_engine.BRT.utcoffset(None) == timedelta(hours=-3)


def test_enums_exatos():
    assert [m.value for m in Sessao] == [
        "pre", "leilao", "continuo", "call", "after", "fechado"]
    assert _nomes(Acao) == ["EXECUTAR", "ENFILEIRAR", "REJEITAR", "NADA"]
    assert _nomes(TipoOrdem) == [
        "STOP_LOSS", "STOP_GAIN", "TRAILING", "ALVO", "VENCIMENTO"]
    assert _nomes(Lado) == ["COMPRA", "VENDA"]
    assert _nomes(Evento) == ["VENCIMENTO_SEM_EXERCICIO", "ATRIBUICAO"]


def test_imutabilidade():
    c = Cotacao("RENT3", 27.0, T0, "brapi", Sessao.CONTINUO, True)
    with pytest.raises(FrozenInstanceError):
        c.preco = 1.0
    with pytest.raises(FrozenInstanceError):
        _ordem().qtd = 5
    with pytest.raises(FrozenInstanceError):
        EstadoMotor().ordens = ()


@pytest.mark.parametrize("kw", [
    dict(id=""), dict(qtd=0), dict(qtd=-1), dict(qtd=1.5), dict(qtd=True),
    dict(gatilho=0), dict(gatilho=-1.0), dict(gatilho=float("nan")),
    dict(gatilho=float("inf")),
])
def test_ordem_invalida(kw):
    with pytest.raises(ValueError):
        _ordem(**kw)


@pytest.mark.parametrize("kw", [
    dict(tipo_opcao="X"), dict(posicao="Y"), dict(qtd=0), dict(strike=0),
])
def test_posicao_opcao_invalida(kw):
    with pytest.raises(ValueError):
        _opcao(**kw)


def test_cotacao_nao_valida_preco():
    c = Cotacao("X", -1, T0, "f", Sessao.CONTINUO, False)
    assert c.preco == -1
    assert (c.abertura, c.minima, c.maxima) == (None, None, None)


def test_decisao_defaults():
    d = Decisao("o1", Acao.NADA, "R1-FRESCOR", "m")
    assert d.versao_motor == VERSAO_MOTOR
    for campo in ("grupo", "evento", "ticker", "lado", "qtd",
                  "chave_idempotencia", "execucao"):
        assert getattr(d, campo) is None


def test_execucao_campos():
    nomes = {f.name for f in fields(Execucao)}
    assert {"ordem_id", "preco_gatilho", "hora_gatilho", "preco_execucao",
            "hora_execucao", "cotacao_as_of", "fonte", "regra_id",
            "versao_motor", "atrasada", "chave_idempotencia"} <= nomes
    assert "motivo_hora_gatilho" in nomes


def test_cotacao_campos_obrigatorios():
    por_nome = {f.name: f for f in fields(Cotacao)}
    for n in ("sessao", "houve_negocio_no_dia"):
        assert por_nome[n].default is MISSING  # obrigatório
    for n in ("abertura", "minima", "maxima"):
        assert por_nome[n].default is None


def test_regras():
    chaves = ["R1_FRESCOR", "R2_GAP", "R3_CONTINUO", "R4_LADO", "R5_ATRASO",
              "R6_PERNA", "R7_VENCIMENTO", "R8_IDEMPOTENCIA", "R9_WATCHDOG"]
    assert len(REGRAS) == 9
    for c in chaves:
        assert getattr(boris_engine, c) in REGRAS


def test_demais_tipos_existem():
    assert Candle5m(T0, 1, 2, 0.5, 1.5).inicio == T0
    assert EstadoMotor().chaves_executadas == frozenset()
    assert ResultadoValidacao and SaudeLaco
