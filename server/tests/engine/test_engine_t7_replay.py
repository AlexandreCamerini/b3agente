"""T7 sem oráculo (Fase 52, plano 05): replay do motor sobre os candles 5m reais.

Roda nas duas venvs (não depende do Nautilus). Cada barra vira 4 ticks
O -> H -> L -> C; o motor para na primeira EXECUTAR. A comparação contra o
NautilusTrader está em test_engine_t7_oraculo.py (importorskip).
"""
from tests.engine.apoio_replay import TICKERS, cenarios, replay_motor, replay_motor_detalhe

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
