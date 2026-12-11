"""Guardiões da medição oficial da EXECUÇÃO (ADR-016 Adendo 8, quick 261211-rcb).

O que travam:
  1. o número: braço D-14 (gestão padrão do Operador) com fill real, custo 0,2%
     e trailing pela máxima, 15 anos, 64 tickers do DEFAULT_UNIVERSE —
     −0,068R ± 0,005 (medido −0,069 com o arredondamento de `agent.nivel_gestao`);
  2. o viés de antecipação: o nível de trailing calculado numa barra NÃO age na
     mínima dessa mesma barra (signal_replay e scripts/backtest_operador.py);
  3. paridade do nível D-14 com `agent.nivel_gestao` e das constantes com agent;
  4. fonte única (ADR-017): A10 com fill no gatilho e sem custo == `avaliar`.

A fixture (`scripts/fixtures/reconciliacao-15y/`) congela os SINAIS de
`backtest_sinal.py --anos 15 --rng 15y` (2026-12-11, lado alta) e as séries
sanitizadas completas — mede a mecânica de execução, não o motor. Mudança no
motor não mexe aqui; mudança na execução, sim. Fica fora de `server/` (o deploy
do Railway publica só `server/`). Regerar: `backtest_reconciliado.py --gerar-fixture`.
"""
import importlib.util
import os

import pytest

from app import agent, signal_replay as sr

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _script(nome):
    spec = importlib.util.spec_from_file_location(nome, os.path.join(RAIZ, "scripts", f"{nome}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def reconciliado():
    return _script("backtest_reconciliado")


@pytest.fixture(scope="module")
def fixture_15y(reconciliado):
    # Sem skip: fixture ausente tem de quebrar o guardião, não silenciá-lo.
    return reconciliado.carregar_fixture()


# --------------------------------------------------------------------------- #
# 1) O número
# --------------------------------------------------------------------------- #

def test_guardiao_d14_fill_real_custo_maxima_15_anos(reconciliado, fixture_15y):
    sinais, dados = fixture_15y
    assert len(dados) == 64
    res, _ = reconciliado.rodar(sinais, dados, "real", "real", "maxima", 0.002, bracos=("D14",))
    m = sr.metricas_execucao(res["D14"])
    assert m["n"] == 18957
    assert abs(m["expR"] - (-0.068)) <= 0.005, m
    assert m["t"] < -6.0  # negativo e significativo — não é ruído


# --------------------------------------------------------------------------- #
# 2) Viés de antecipação do trailing
# --------------------------------------------------------------------------- #

def _caso_trailing():
    """Plano a mercado: entrada 100, stop 90 (R = 10), alvo2 200 (inalcançável).
    Barra 1 (entrada): abre 100, máxima 115 (anda 1,5R), close 114, MÍNIMA 99.
    Barra 2: mínima 112. ATR = 1. Nível novo calculado na barra 1:
    máxima − 2 = 113 (ou close − 2 = 112). Se ele agir na mínima da barra 1
    (99), o trade sai na barra 1 — com um preço que só existiu depois."""
    pre = [{"date": f"d{i}", "open": 100, "high": 100, "low": 100, "close": 100} for i in range(1)]
    b1 = {"date": "b1", "open": 100, "high": 115, "low": 99, "close": 114}
    b2 = {"date": "b2", "open": 114, "high": 114.5, "low": 111.5, "close": 112}
    resto = [{"date": f"r{i}", "open": 112, "high": 112, "low": 112, "close": 112} for i in range(60)]
    cs = pre + [b1, b2] + resto
    atr = [1.0] * len(cs)
    sinal = {"t": 0, "lado": "alta", "tipo": "a mercado", "entrada": 100.0, "stop": 90.0,
             "alvo1": 110.0, "alvo2": 200.0, "data": "d0", "ticker": "TEST3", "setup": "x"}
    return sinal, cs, atr


@pytest.mark.parametrize("braco", ["B", "C", "D14"])
@pytest.mark.parametrize("trail", ["seguinte", "maxima"])
def test_nivel_de_trailing_nao_age_na_minima_da_propria_barra(braco, trail):
    sinal, cs, atr = _caso_trailing()
    if braco == "C":
        sinal = {**sinal, "alvo1": 200.0}  # isola o trailing do alvo dinâmico
    ex = sr.simular_execucao(sinal, cs, atr, braco, "gatilho", "nivel", trail)
    assert ex["barra"] == 2, ex                  # sobreviveu à mínima 99 da barra 1
    assert ex["motivo"] == "trailing"
    esperado = 113.0 if trail == "maxima" else 112.0
    assert ex["px"] == pytest.approx(esperado)


def test_modo_mesma_reproduz_o_vies_so_para_medicao():
    sinal, cs, atr = _caso_trailing()
    ex = sr.simular_execucao(sinal, cs, atr, "B", "gatilho", "nivel", "mesma")
    assert ex["barra"] == 1 and ex["motivo"] == "trailing"  # saiu com o nível do próprio close


def test_backtest_operador_nao_antecipa_trailing():
    bo = _script("backtest_operador")
    sinal, cs, atr = _caso_trailing()
    sinal = {**sinal, "alvo1": None}
    # Corrigido: nível do close da barra 1 (112) só vale na barra 2 (mínima 111,5).
    r = bo.simular(sinal, cs, atr, "trailing")
    assert r == pytest.approx((112.0 - 100.0) / 10.0)
    # Neste caso os dois coincidem no R (a barra 2 também perfura 112); a
    # diferença aparece quando a barra 2 NÃO perfura o nível:
    cs2 = [dict(c) for c in cs]
    cs2[2] = {"date": "b2", "open": 114, "high": 130, "low": 113, "close": 129}
    for i in range(3, len(cs2)):
        cs2[i] = {"date": f"r{i}", "open": 129, "high": 129, "low": 129, "close": 129}
    corrigido = bo.simular(sinal, cs2, atr, "trailing")
    viesado = bo.simular(sinal, cs2, atr, "trailing", antecipar_trailing=True)
    assert viesado == pytest.approx(1.2)          # parado na barra 1 pela própria mínima
    assert corrigido == pytest.approx((129.0 - 100.0) / 10.0)  # segurou até o fim


# --------------------------------------------------------------------------- #
# 3) Paridade com agent
# --------------------------------------------------------------------------- #

def test_constantes_espelham_agent():
    assert sr.ATR_MULT_TRAILING == agent.ATR_MULT_DEFAULT
    assert sr.GESTAO_BREAKEVEN_R == agent.GESTAO_BREAKEVEN_R
    assert sr.ALVO_ATR_MULT == agent.ALVO_ATR_MULT
    assert sr.MAX_ALVO_EXTENSOES == agent.MAX_ALVO_EXTENSOES
    assert sr.RR_MINIMO == agent.RR_MINIMO


@pytest.mark.parametrize("avg", [20.0, 20.37])
@pytest.mark.parametrize("stop_ini", [18.5, 19.99, 20.0, 21.0])
@pytest.mark.parametrize("price", [19.0, 20.5, 21.5, 22.0, 23.7, 30.0])
@pytest.mark.parametrize("atr", [None, 0.0, 0.4, 1.3])
def test_nivel_d14_igual_agent_nivel_gestao(avg, stop_ini, price, atr):
    pos = {"avg": avg, "stop": stop_ini, "stopInicial": stop_ini}
    esperado, _ = agent.nivel_gestao(pos, price, {"atr": atr})
    assert sr.nivel_gestao_d14(avg, stop_ini, price, atr) == esperado


# --------------------------------------------------------------------------- #
# 4) Fonte única: A10 (gatilho/nível, sem custo) == avaliar
# --------------------------------------------------------------------------- #

def test_a10_equivale_a_avaliar_na_amostra_comum(fixture_15y):
    sinais, dados = fixture_15y
    comparados = 0
    for s in sinais[::7]:                         # amostra determinística (~3,3 mil)
        cs, atr = dados[s["ticker"]]
        if len(cs) < s["t"] + 1 + sr.TETO_EXECUCAO:
            continue                              # fora da amostra comum
        ex = sr.simular_execucao(s, cs, atr, "A10", "gatilho", "nivel", "seguinte")
        av = sr.avaliar(s, cs, "alvo1", 10)
        if ex is None:
            assert av["resultado"] == "sem_gatilho", (s, av)
            continue
        assert av["r"] == pytest.approx(sr.r_da_execucao(ex, 0.0), abs=1e-3), (s, ex, av)
        comparados += 1
    assert comparados > 1500


def test_parametro_invalido_falha_alto():
    sinal, cs, atr = _caso_trailing()
    with pytest.raises(ValueError):
        sr.simular_execucao(sinal, cs, atr, "D14", "real", "real", "fechamento15m")


def test_lado_vendido_fica_fora():
    sinal, cs, atr = _caso_trailing()
    assert sr.simular_execucao({**sinal, "lado": "baixa"}, cs, atr, "A60") is None
