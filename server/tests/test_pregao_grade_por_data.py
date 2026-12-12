"""Guardião da grade horária da B3 POR DATA (quick 261212-men, 2026-12-12).

FATO (OC 055/2026-VNC, vigente desde 03/11/2026): no horário de inverno
americano o contínuo vai até 17:55, o call até 18:00 e não há after-market
diário. No verão (OC 005/2026-PRE, 09/03–02/11/2026): contínuo até 16:55,
call até 17:00, after 17:30–18:00. Antes disto `pregao.FECHAMENTO` era uma
constante de verão e o agente ficou 1h sem vigiar stop/alvo desde 03/11.

Escolha: tabela datada de vigências confirmadas por ofício + envelope seguro
fora delas (DECISIONS.md 2026-12-12). Datas fixas nos testes — nunca o relógio
real, porque a estação do dia em que a suíte roda mudaria o resultado.
"""
import importlib
import os
import sys
import tempfile
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import agent, pregao

BRT = pregao.BRT


@pytest.fixture(autouse=True)
def _env_limpo(monkeypatch):
    for k in ("B3_AFTER_MARKET", "B3_DEV_MERCADO_ABERTO", "B3_GRADE_VIGENCIAS"):
        monkeypatch.delenv(k, raising=False)


def em(a, m, d, h, mi):
    return datetime(a, m, d, h, mi, tzinfo=BRT)


@pytest.mark.parametrize("quando,esperado", [
    (em(2026, 12, 14, 17, 30), True),
    (em(2026, 12, 14, 17, 54), True),
    (em(2026, 12, 14, 17, 55), False),
    (em(2026, 7, 15, 16, 54), True),
    (em(2026, 7, 15, 17, 0), False),
    (em(2026, 11, 3, 17, 30), True),    # terça: já é inverno
    (em(2026, 3, 9, 17, 30), False),    # segunda: já é verão
    (em(2026, 3, 9, 16, 54), True),
])
def test_in_market_hours_pela_grade_do_dia(quando, esperado):
    assert pregao.in_market_hours(quando) is esperado


def test_finados_e_feriado_em_2026():
    assert pregao.is_trading_day(date(2026, 11, 2)) is False
    assert pregao.in_market_hours(em(2026, 11, 2, 11, 0)) is False


def test_grade_inverno_e_verao():
    g = pregao.grade(date(2026, 12, 14))
    assert g.abertura == (10, 0) and g.fechamento == (17, 55)
    assert g.fim_call == (18, 0) and g.after is None
    assert g.regime == "inverno_eua" and "055/2026" in g.fonte
    v = pregao.grade(date(2026, 7, 15))
    assert v.fechamento == (16, 55) and v.fim_call == (17, 0)
    assert v.after == ((17, 30), (18, 0)) and v.regime == "verao_eua"


@pytest.mark.parametrize("d,regime", [
    (date(2026, 11, 2), "verao_eua"), (date(2026, 11, 3), "inverno_eua"),
    (date(2026, 3, 8), "a_confirmar"), (date(2026, 3, 9), "verao_eua"),
    (date(2027, 3, 14), "inverno_eua"), (date(2027, 3, 15), "a_confirmar"),
])
def test_fronteiras_das_vigencias(d, regime):
    assert pregao.grade(d).regime == regime


@pytest.mark.parametrize("d", [date(2027, 7, 14), date(2025, 12, 10)])
def test_envelope_seguro_fora_de_vigencia(d):
    g = pregao.grade(d)
    assert g.fechamento == (16, 55) and g.fim_call == (18, 0)
    assert g.after is None and g.regime == "a_confirmar"


def test_envelope_executa_so_ate_1655():
    assert pregao.in_market_hours(em(2027, 7, 14, 16, 54)) is True
    assert pregao.in_market_hours(em(2027, 7, 14, 16, 55)) is False


def test_after_market_so_onde_a_grade_tem_after(monkeypatch):
    monkeypatch.setenv("B3_AFTER_MARKET", "1")
    assert pregao.in_market_hours(em(2026, 7, 15, 17, 45)) is True
    assert pregao.in_market_hours(em(2026, 12, 14, 17, 56)) is False
    assert pregao.in_market_hours(em(2026, 12, 14, 18, 10)) is False
    assert pregao.in_market_hours(em(2027, 7, 14, 17, 45)) is False


def test_env_vigencias_valida_e_tem_precedencia(monkeypatch):
    monkeypatch.setenv("B3_GRADE_VIGENCIAS", "2027-03-15:2027-11-07=verao")
    assert pregao.grade(date(2027, 7, 14)).regime == "verao_eua"
    monkeypatch.setenv("B3_GRADE_VIGENCIAS", "2026-12-01:2026-12-31=verao")
    assert pregao.grade(date(2026, 12, 14)).regime == "verao_eua"


@pytest.mark.parametrize("lixo", [
    "lixo", "2027-13-01:2027-12-01=verao", "2027-03-15:2027-11-07=outono", "",
])
def test_env_vigencias_malformada_e_ignorada(monkeypatch, lixo):
    monkeypatch.setenv("B3_GRADE_VIGENCIAS", lixo)
    assert pregao.grade(date(2027, 7, 14)).regime == "a_confirmar"
    assert pregao.grade(date(2026, 12, 14)).regime == "inverno_eua"


def test_datetime_aware_em_utc_converte_para_brt():
    # 20:30 UTC = 17:30 BRT
    assert pregao.in_market_hours(datetime(2026, 12, 14, 20, 30, tzinfo=timezone.utc)) is True
    # 20:55 UTC = 17:55 BRT
    assert pregao.in_market_hours(datetime(2026, 12, 14, 20, 55, tzinfo=timezone.utc)) is False
    # naive segue como BRT (comportamento de antes)
    assert pregao.in_market_hours(datetime(2026, 12, 14, 17, 30)) is True


def test_apos_fim_call():
    assert pregao.apos_fim_call(date(2026, 12, 14), 5) == (18, 5)
    assert pregao.apos_fim_call(date(2026, 10, 13), 5) == (17, 5)
    assert pregao.apos_fim_call(date(2026, 12, 14), -5) == (17, 55)


def test_corte_do_vencimento_segue_1800_nos_dois_regimes():
    # Revisto 2026-12-12 (decisão do Alex, "passa para 19:00"): o corte deixou de
    # ser 18:00 fixo e virou fim do call + 60 min (`pregao.corte_vencimento(d)`).
    # No inverno, 18:00 coincidia com o fim do call e o candle diário do Yahoo
    # (~15 min de atraso) podia estar parcial. O nome do teste fica como histórico;
    # verão segue 18:00, inverno passa a 19:00. `CORTE_VENCIMENTO_DIA` = legado (verão).
    assert pregao.CORTE_VENCIMENTO_DIA == (18, 0)
    assert agent.vencimento_liquidavel("2026-12-18", em(2026, 12, 18, 17, 59)) is False
    assert agent.vencimento_liquidavel("2026-12-18", em(2026, 12, 18, 18, 0)) is False
    assert agent.vencimento_liquidavel("2026-12-18", em(2026, 12, 18, 18, 59)) is False
    assert agent.vencimento_liquidavel("2026-12-18", em(2026, 12, 18, 19, 0)) is True
    assert agent.vencimento_liquidavel("2026-10-16", em(2026, 10, 16, 17, 59)) is False
    assert agent.vencimento_liquidavel("2026-10-16", em(2026, 10, 16, 18, 0)) is True


def test_corte_vencimento_e_fim_do_call_mais_60():
    """Decisão do Alex 2026-12-12: corte do vencimento no dia = fim do call + 60."""
    assert pregao.corte_vencimento(date(2026, 12, 18)) == (19, 0)   # inverno (OC 055/2026)
    assert pregao.corte_vencimento(date(2026, 10, 16)) == (18, 0)   # verão (OC 005/2026)
    assert pregao.corte_vencimento(date(2027, 7, 16)) >= (19, 0)    # envelope a_confirmar: nunca antes de 19:00
    # vencimento passado liquida a qualquer hora; futuro nunca
    assert agent.vencimento_liquidavel("2026-12-18", em(2026, 12, 19, 10, 0)) is True
    assert agent.vencimento_liquidavel("2026-12-19", em(2026, 12, 18, 23, 0)) is False
    assert agent.vencimento_liquidavel("2026-10-16", em(2026, 10, 16, 18, 0)) is True


def test_market_status_devolve_fechamento_da_grade_do_dia(monkeypatch):
    monkeypatch.setenv("B3_DB_PATH", os.path.join(tempfile.mkdtemp(prefix="b3_grade_"), "b3.db"))
    monkeypatch.delenv("B3_GATED_HOSTS", raising=False)
    original = sys.modules.get("app.main")
    sys.modules.pop("app.main", None)
    try:
        main = importlib.import_module("app.main")
        monkeypatch.setattr(pregao, "agora_brt", lambda: em(2026, 12, 14, 15, 0))
        body = TestClient(main.app).get("/api/market/status").json()
    finally:
        if original is not None:
            sys.modules["app.main"] = original
        else:
            sys.modules.pop("app.main", None)
    assert body["fechamento"] == "17:55" and body["abertura"] == "10:00"
    assert body["regime"] == "inverno_eua"
    assert body["aberto"] is True and body["diaDePregao"] is True


# --- 2026-12-12 (quick 261212-men, REGRA-04): Quarta-feira de Cinzas ----------
# O contínuo só abre às 13:00 (OC 003/2026-VNC e OC 057/2026-VNC). Páscoa 2027 =
# 28/03, então Cinzas = 10/02/2027 (dentro da vigência de inverno).

def test_quarta_de_cinzas_abre_as_13h():
    from datetime import date, datetime
    from app import pregao
    cinzas = date(2027, 2, 10)
    assert pregao.grade(cinzas).abertura == (13, 0)
    assert pregao.grade(cinzas).fechamento == (17, 55)
    assert pregao.grade(cinzas).regime == "inverno_eua"
    em = lambda h, m: datetime(2027, 2, 10, h, m, tzinfo=pregao.BRT)  # noqa: E731
    assert pregao.in_market_hours(em(10, 30)) is False
    assert pregao.in_market_hours(em(12, 59)) is False
    assert pregao.in_market_hours(em(13, 0)) is True
    # o dia seguinte volta à abertura normal
    assert pregao.grade(date(2027, 2, 11)).abertura == (10, 0)


# --- 2026-12-12 (quick 261212-men, REGRA-03): vigência expirada não é silêncio --
# A tabela _VIGENCIAS termina em 14/03/2027. Sem linha nova, o inverno 2027/28
# cairia no envelope (16:55) com a B3 aberta até 17:55 — o incidente que esta
# quick corrige. O sinal precisa existir: obslog 1x/dia de pregão + /api/health.

def test_grade_a_confirmar_avisa_uma_vez_por_dia_de_pregao(monkeypatch):
    from app import obslog
    monkeypatch.setattr(pregao, "_AVISO_GRADE_DIA", None)
    obslog.reset()
    qua = date(2027, 11, 10)                       # sem vigência cadastrada
    assert pregao.grade(qua).regime == "a_confirmar"
    assert pregao.avisar_grade_a_confirmar(qua) is True
    assert pregao.avisar_grade_a_confirmar(qua) is False      # 1x por dia
    msgs = [r for r in obslog.recent(50) if "grade" in str(r).lower()]
    assert len(msgs) == 1 and "a_confirmar" in str(msgs[0])
    # outro dia de pregão avisa de novo; fim de semana e grade confirmada não
    assert pregao.avisar_grade_a_confirmar(date(2027, 11, 11)) is True
    assert pregao.avisar_grade_a_confirmar(date(2027, 11, 13)) is False  # sábado
    assert pregao.avisar_grade_a_confirmar(date(2026, 12, 14)) is False  # inverno confirmado


def test_health_expoe_grade_a_confirmar(monkeypatch):
    from app import main
    monkeypatch.setattr(pregao, "agora_brt",
                        lambda: datetime(2027, 11, 10, 17, 30, tzinfo=BRT))
    r = TestClient(main.app).get("/api/health").json()
    assert r["gradeAConfirmar"] is True
    monkeypatch.setattr(pregao, "agora_brt",
                        lambda: datetime(2026, 12, 14, 17, 30, tzinfo=BRT))
    assert TestClient(main.app).get("/api/health").json()["gradeAConfirmar"] is False


def test_harness_de_relogio_fixa_tambem_a_grade_do_status(monkeypatch):
    """2026-12-12 (TESTES-05): `abrir_pregao` (14/10/2026, verão) tem de dar
    fechamento 16:55/verao_eua em /api/market/status, em qualquer época."""
    from tests.relogio_pregao import abrir_pregao
    from app import main
    abrir_pregao(monkeypatch)
    import asyncio
    st = asyncio.run(main.market_status())
    assert st["fechamento"] == "16:55" and st["regime"] == "verao_eua"
    assert st["diaDePregao"] is True and st["aberto"] is True
