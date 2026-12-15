"""Frescor da cotação (quick 261211-psj, 2026-12-11): módulo puro."""
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app import frescor, pregao

BRT = pregao.BRT
FIX = Path(__file__).parent / "engine" / "fixtures" / "quotes_raw"


def _ep(*a):
    return int(datetime(*a, tzinfo=BRT).timestamp())


@pytest.mark.parametrize("v,esperado", [
    ("2026-12-11T21:00:00.000Z", 1797022800),
    (1797023149, 1797023149),
    ("1797023149", 1797023149),
    (None, None), ("", None), (True, None),
    ("2026-12-11T21:00:00", None), ("lixo", None), (0, None), (-5, None),
    # Revisão adversarial 261211-psj: epoch em ms / absurdo não é carimbo (fail-closed).
    (1797023149000, None), ("1797023149000", None), (1e20, None), (float("nan"), None),
])
def test_carimbo_epoch(v, esperado):
    assert frescor.carimbo_epoch(v) == esperado


def test_sem_carimbo():
    r = frescor.avaliar(None, datetime(2026, 12, 11, 10, 5, tzinfo=BRT))
    assert r["ok"] is False and r["motivo"] == "sem_carimbo"
    assert r["idadeS"] is None and r["asOf"] is None


def test_rent3_fechamento_da_vespera():
    r = frescor.avaliar(_ep(2026, 12, 10, 17, 7), datetime(2026, 12, 11, 10, 5, 47, tzinfo=BRT))
    assert r["ok"] is False and r["motivo"] == "fora_do_pregao_corrente"


def test_pre_abertura_mesmo_dia():
    r = frescor.avaliar(_ep(2026, 12, 11, 9, 58), datetime(2026, 12, 11, 10, 3, tzinfo=BRT))
    assert r["motivo"] == "fora_do_pregao_corrente" and r["ok"] is False


def test_atrasada():
    # REVERSÃO DELIBERADA (2026-12-15, Alex): o limite subiu de 900 para 1200 s
    # (atraso nominal 15 min + 5 min); este guardião usava 961 s. Agora 1201 s.
    r = frescor.avaliar(_ep(2026, 12, 11, 10, 0), datetime(2026, 12, 11, 10, 20, 1, tzinfo=BRT))
    assert r["ok"] is False and r["motivo"] == "cotacao_atrasada" and r["idadeS"] == 1201


def test_yahoo_atraso_nominal_passa():
    # Medição de produção 15/12: Yahoo chega com 900–925 s.
    for seg in (900, 905, 925, 1199, 1200):
        r = frescor.avaliar(_ep(2026, 12, 15, 10, 0), datetime(2026, 12, 15, 10, 0, tzinfo=BRT) + timedelta(seconds=seg))
        assert r["ok"] is True and r["idadeS"] == seg, seg
    r = frescor.avaliar(_ep(2026, 12, 15, 10, 0), datetime(2026, 12, 15, 10, 0, 1, tzinfo=BRT) + timedelta(seconds=1200))
    assert r["ok"] is False and r["motivo"] == "cotacao_atrasada"


def test_brapi_congelado_continua_barrado():
    r = frescor.avaliar(_ep(2026, 12, 15, 10, 54, 30), datetime(2026, 12, 15, 10, 54, 30, tzinfo=BRT) + timedelta(seconds=2512))
    assert r["ok"] is False and r["motivo"] == "cotacao_atrasada" and r["idadeS"] == 2512


def test_limite_padrao_e_soma_das_constantes():
    assert frescor.MAX_IDADE_PADRAO_S == frescor.ATRASO_NOMINAL_S + frescor.TOLERANCIA_S == 1200


def test_fresca():
    r = frescor.avaliar(_ep(2026, 12, 11, 10, 10), datetime(2026, 12, 11, 10, 12, tzinfo=BRT))
    assert r["ok"] is True and r["motivo"] is None and r["idadeS"] == 120
    assert r["asOf"].endswith("-03:00")


def test_fixture_brapi_real():
    from app import brapi
    d = json.loads((FIX / "brapi_MGLU3_pos_fechamento_2026-12-11.json").read_text())
    as_of = frescor.carimbo_epoch(d["results"][0]["regularMarketTime"])
    r = frescor.avaliar(as_of, datetime(2026, 12, 11, 18, 5, tzinfo=BRT))
    assert r["ok"] is True and r["idadeS"] == 300


def test_futuro_conta_idade_zero():
    r = frescor.avaliar(_ep(2026, 12, 11, 10, 30), datetime(2026, 12, 11, 10, 20, tzinfo=BRT))
    assert r["ok"] is True and r["idadeS"] == 0


def test_agora_sem_fuso_e_brt():
    r = frescor.avaliar(_ep(2026, 12, 11, 10, 10), datetime(2026, 12, 11, 10, 12))
    assert r["ok"] is True and r["idadeS"] == 120


def test_max_idade_env(monkeypatch):
    monkeypatch.delenv("B3_MOTOR_MAX_IDADE_COTACAO_S", raising=False)
    # REVERSÃO DELIBERADA (2026-12-15): default 900 -> 1200 (ver docstring de frescor.py).
    assert frescor.max_idade_s() == 1200
    monkeypatch.setenv("B3_MOTOR_MAX_IDADE_COTACAO_S", "60")
    assert frescor.max_idade_s() == 60
    for v in ("0", "-5", "abc"):
        monkeypatch.setenv("B3_MOTOR_MAX_IDADE_COTACAO_S", v)
        assert frescor.max_idade_s() == 1200


def test_parametro_max_idade():
    r = frescor.avaliar(_ep(2026, 12, 11, 10, 10), datetime(2026, 12, 11, 10, 12, tzinfo=BRT), 60)
    assert r["ok"] is False and r["motivo"] == "cotacao_atrasada"


def test_flag_dev_libera_veredito(monkeypatch):
    """261211-psj (2026-12-11): staging com B3_DEV_MERCADO_ABERTO não barra tudo."""
    monkeypatch.setenv("B3_DEV_MERCADO_ABERTO", "1")
    r = frescor.avaliar(_ep(2026, 12, 10, 17, 7), datetime(2026, 12, 11, 10, 5, tzinfo=BRT))
    assert r["ok"] is True and r["motivo"] == "pregao_forcado_por_flag"
    # sem carimbo continua barrado: a flag não inventa dado
    assert frescor.avaliar(None, datetime(2026, 12, 11, 10, 5, tzinfo=BRT))["ok"] is False
    # atraso real no mesmo dia continua barrado
    assert frescor.avaliar(_ep(2026, 12, 11, 10, 0), datetime(2026, 12, 11, 12, 0, tzinfo=BRT))["ok"] is False


def test_after_market_nao_reabre_o_incidente_rent3(monkeypatch):
    """B3_AFTER_MARKET é toggle de produção: NÃO pode liberar o carimbo da véspera."""
    monkeypatch.setenv("B3_AFTER_MARKET", "1")
    r = frescor.avaliar(_ep(2026, 12, 10, 17, 7), datetime(2026, 12, 11, 10, 5, 47, tzinfo=BRT))
    assert r["ok"] is False and r["motivo"] == "fora_do_pregao_corrente"


@pytest.mark.parametrize("motivo", ["sem_carimbo", "fora_do_pregao_corrente", "cotacao_atrasada"])
@pytest.mark.parametrize("fonte", [None, "brapi"])
def test_frase_limpa(motivo, fonte):
    fr = frescor.avaliar(None if motivo == "sem_carimbo" else _ep(2026, 12, 10, 17, 7)
                         if motivo == "fora_do_pregao_corrente" else _ep(2026, 12, 11, 10, 0),
                         datetime(2026, 12, 11, 10, 20, tzinfo=BRT))
    txt = frescor.frase(fr, fonte)
    assert "None" not in txt and "{" not in txt and "}" not in txt
    if fonte is None:
        assert "fonte não informada" in txt
    if motivo == "fora_do_pregao_corrente":
        assert "10/12 17:07" in txt


def test_avaliar_nunca_levanta_com_carimbo_absurdo():
    # Revisão adversarial 261211-psj: antes, ValueError/OverflowError derrubava o lote.
    agora = datetime(2026, 12, 11, 10, 5, tzinfo=BRT)
    for v in (1797023149000, 10 ** 20, 2 ** 70):
        r = frescor.avaliar(v, agora)
        assert r["ok"] is False and r["motivo"] == "sem_carimbo"


def test_frase_atrasada_arredonda_idade_para_cima():
    t = frescor.frase({"motivo": "cotacao_atrasada", "idadeS": 1215, "maxIdadeS": 1200}, "yahoo")
    assert "21 min" in t and "20 min" in t and "tem 20 min" not in t
