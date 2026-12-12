"""T7 com oráculo NautilusTrader (Fase 52, plano 05). Pulado sem nautilus_trader."""
import pytest

pytest.importorskip("nautilus_trader")

from tests.engine.oraculo_t7 import TOL, comparar_todos  # noqa: E402


@pytest.fixture(scope="module")
def tabela():
    return comparar_todos()


def test_mesmo_conjunto_disparado_na_mesma_barra(tabela):
    for r in tabela:
        assert (r["motor"] is None) == (r["oraculo"] is None), r
        if r["motor"] is not None:
            assert r["motor"][0] == r["oraculo"][0], r


def test_gap_coincide_dentro_de_um_tick(tabela):
    gaps = [r for r in tabela if r["tipo"] == "gap" and r["motor"] is not None]
    assert gaps, "anti-vácuo: nenhum gap comparado"
    for r in gaps:
        assert abs(r["motor"][1] - r["oraculo"][1]) <= TOL + 1e-9, r


def test_toque_motor_nunca_melhor_que_oraculo(tabela):
    toques = [r for r in tabela if r["tipo"] == "toque" and r["motor"] is not None]
    assert toques, "anti-vácuo: nenhum toque comparado"
    for r in toques:
        assert r["motor"][1] <= r["oraculo"][1] + TOL + 1e-9, r


def test_toda_divergencia_tem_justificativa(tabela):
    for r in tabela:
        if r["diferenca"] is not None and abs(r["diferenca"]) > TOL + 1e-9:
            assert r["justificativa"].strip(), r
