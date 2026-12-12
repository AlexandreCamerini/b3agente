"""T7 sem oráculo (Fase 52, plano 05): replay do motor sobre os candles 5m reais.

Roda nas duas venvs (não depende do Nautilus). Cada barra vira 4 ticks
O -> H -> L -> C; o motor para na primeira EXECUTAR. A comparação contra o
NautilusTrader está em test_engine_t7_oraculo.py (importorskip).
"""
from datetime import date

from tests.engine.apoio_replay import (
    TICKERS, Cenario, _por_dia, cenarios, replay_motor, replay_motor_detalhe,
)

R2 = "R2-GAP-ABERTURA"


def _todos():
    return [c for t in TICKERS for c in cenarios(t)]


def test_ha_cenarios_toque_e_gap_nos_quatro_tickers():
    todos = _todos()
    assert {c.ticker for c in todos} == set(TICKERS)
    assert any(c.tipo == "gap" for c in todos)
    assert any(c.tipo == "toque" for c in todos)
    assert all(c.dia.month == 12 and 1 <= c.dia.day <= 11 for c in todos)


def test_gap_executa_na_abertura_pela_r2():
    gaps = [c for c in _todos() if c.tipo == "gap"]
    assert gaps
    for c in gaps:
        r = replay_motor_detalhe(c)
        assert r is not None, c
        idx, preco, regra = r
        assert replay_motor(c) == (idx, preco)
        assert idx == 0 and regra == R2
        assert preco == c.barras[0].abertura


def test_toque_nunca_executa_acima_do_gatilho():
    toques = [c for c in _todos() if c.tipo == "toque"]
    disparados = 0
    for c in toques:
        r = replay_motor(c)
        if r is None:
            continue
        disparados += 1
        assert r[1] <= c.gatilho
    assert disparados >= 1, "anti-vácuo: nenhum toque disparou"


def test_t1_literal_rent3_11_12_abre_a_27_89_e_executa_a_27_89():
    """Revisão T-02: o teste de gap acima compara o motor com o próprio campo
    que recebeu (circular). Aqui o valor literal do incidente é fixo: RENT3
    11/12 abre a 27,89 (candle 10:10 da fixture) e o stop 28,00, armado na
    véspera, executa a 27,89 na barra 0 pela R2, nunca a 27,16 (fechamento
    da véspera). Roda sem o Nautilus."""
    dias = _por_dia("RENT3")
    ant, dia = dias[date(2026, 12, 10)], dias[date(2026, 12, 11)]
    assert dia[0].abertura == 27.89  # a barra 17:00 de 27,16 tem volume 0 e é filtrada
    c = Cenario(ticker="RENT3", dia=date(2026, 12, 11), tipo="gap", gatilho=28.00,
                fechamento_anterior=ant[-1].fechamento, barras_anteriores=ant[-2:], barras=dia)
    assert replay_motor_detalhe(c) == (0, 27.89, R2)
