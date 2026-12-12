"""Guardião das janelas PÓS-FECHAMENTO por grade do dia (quick 261212-men, 2026-12-12).

Snapshot de fechamento, "Seu dia na bolsa" e orçamento da brapi mantêm o
deslocamento que tinham no verão em relação ao FIM DO CALL do dia (premissa em
DECISIONS.md 2026-12-12): verão (call até 17:00) 17:05/17:20/17:15; inverno
americano (call até 18:00, OC 055/2026-VNC) 18:05/18:20/18:15.
Datas fixas: nunca o relógio real (hoje já é inverno).
"""
import os
import tempfile
from datetime import date, datetime, timedelta, timezone

import pytest

from app import agent, brapi_budget, db, dia_na_bolsa as dnb, pregao, snapshot_diario as sd

BRT = timezone(timedelta(hours=-3))
INVERNO = "2026-12-14"    # segunda, inverno confirmado
VERAO = "2026-10-13"      # terça, verão confirmado
ENVELOPE = "2027-07-14"   # quarta, sem ofício


def dt(h, m, dia=INVERNO):
    y, mo, d = (int(x) for x in dia.split("-"))
    return datetime(y, mo, d, h, m, 0, tzinfo=BRT)


@pytest.fixture(autouse=True)
def _env_limpo(monkeypatch):
    for k in ("B3_SNAPSHOT_DIARIO_HHMM", "B3_DIA_NA_BOLSA_HHMM", "B3_AFTER_MARKET",
              "B3_GRADE_VIGENCIAS", "B3_DEV_MERCADO_ABERTO"):
        monkeypatch.delenv(k, raising=False)


# ------------------------------ snapshot_diario -----------------------------
@pytest.mark.parametrize("h,m,roda", [(17, 5, False), (17, 55, False), (18, 4, False),
                                      (18, 5, True), (18, 14, True), (18, 15, False)])
def test_snapshot_inverno_so_grava_em_1805_1815(h, m, roda):
    assert sd.should_run(dt(h, m), None) is roda


def test_snapshot_inverno_fecha_o_dia_a_partir_de_1815():
    assert sd.deve_fechar(dt(18, 15), None) is True
    assert sd.deve_fechar(dt(18, 14), None) is False


def test_snapshot_janela_por_estacao():
    assert sd.janela_hhmm(dt(12, 0)) == "18:05"
    assert sd.janela(dt(12, 0)) == ("18:05", "18:15")
    assert sd.janela(dt(12, 0, VERAO)) == ("17:05", "17:15")
    assert sd.janela(dt(12, 0, ENVELOPE)) == ("18:05", "18:15")
    assert sd.should_run(dt(17, 5, VERAO), None) is True
    assert sd.should_run(dt(17, 15, VERAO), None) is False


def test_snapshot_override_env_validado_contra_a_faixa_do_dia(monkeypatch):
    monkeypatch.setenv("B3_SNAPSHOT_DIARIO_HHMM", "18:10")
    assert sd.janela_hhmm(dt(12, 0)) == "18:10"
    assert sd.janela_hhmm(dt(12, 0, VERAO)) == "17:05"       # fora de [16:55, 17:15)
    monkeypatch.setenv("B3_SNAPSHOT_DIARIO_HHMM", "17:10")
    assert sd.janela_hhmm(dt(12, 0, VERAO)) == "17:10"
    assert sd.janela_hhmm(dt(12, 0)) == "18:05"              # override de verão ignorado
    assert sd.janela_hhmm(dt(12, 0, ENVELOPE)) == "18:05"    # piso do envelope = 17:55


# ------------------------------ dia_na_bolsa --------------------------------
def test_dia_na_bolsa_inverno_roda_a_partir_de_1820():
    assert dnb.should_run(dt(18, 19), None) is False
    assert dnb.should_run(dt(18, 20), None) is True
    assert dnb._hhmm(dt(12, 0)) == "18:20"
    assert dnb._hhmm(dt(12, 0, VERAO)) == "17:20"
    assert dnb.should_run(dt(17, 20, VERAO), None) is True


def test_dia_na_bolsa_override_fora_da_faixa_do_dia_cai_no_padrao(monkeypatch):
    monkeypatch.setenv("B3_DIA_NA_BOLSA_HHMM", "18:05")
    assert dnb._hhmm(dt(12, 0)) == "18:20"      # < 18:10
    monkeypatch.setenv("B3_DIA_NA_BOLSA_HHMM", "18:30")
    assert dnb._hhmm(dt(12, 0)) == "18:30"


def test_dia_na_bolsa_espera_eod_e_cortes_por_dia():
    assert dnb.espera_snapshot(date(2026, 12, 14)) == (18, 40)
    assert dnb.espera_snapshot(date(2026, 10, 13)) == (17, 40)
    assert dnb.inicio_min(date(2026, 12, 14)) == (18, 10)
    assert dnb.inicio_min(date(2026, 10, 13)) == (17, 10)
    assert dnb._eod_epoch("2026-12-14") == dt(18, 10).timestamp()
    assert dnb._eod_epoch("2026-10-13") == dt(17, 10, VERAO).timestamp()
    assert dnb.FIM == (20, 0) and dnb.PUSH_ATE_HORA == 20


def test_dia_na_bolsa_atrasado_a_partir_de_1830_no_inverno():
    assert dnb.atrasado_a_partir(date(2026, 12, 15)) == (18, 30)
    assert dnb.atrasado_a_partir(date(2026, 10, 14)) == (17, 30)


# ------------------------------ status do agente ----------------------------
def test_status_do_agente_usa_o_helper_da_janela(monkeypatch):
    monkeypatch.setattr(sd, "_agora", lambda: dt(12, 0))
    assert sd.janela() == ("18:05", "18:15")
    # 2026-12-12 (TESTES-03): era grep no fonte do agent.py — um `"ate": "17:15"`
    # fixo passava (o `[0]` mantinha o texto). Agora asserção de COMPORTAMENTO.
    c = db.connect(os.path.join(tempfile.mkdtemp(), "b3.db"))
    jan = agent.status_snapshot(c, interval_s=60)["jobs"]["janelas"]["snapshotDiario"]
    assert jan["hhmm"] == "18:05" and jan["ate"] == "18:15"
    monkeypatch.setattr(sd, "_agora", lambda: dt(12, 0, VERAO))
    jan = agent.status_snapshot(c, interval_s=60)["jobs"]["janelas"]["snapshotDiario"]
    assert jan["hhmm"] == "17:05" and jan["ate"] == "17:15"


# ------------------------------ vencimento ----------------------------------
# 2026-12-12 (TESTES-06): o guardião do corte 18:00 do vencimento mora em
# test_pregao_grade_por_data.py::test_corte_do_vencimento_segue_1800_nos_dois_regimes
# (este arquivo tinha uma cópia, removida por ser duplicata criada na mesma quick).

# ------------------------------ brapi_budget --------------------------------
@pytest.mark.parametrize("dia,h,m,esperado", [
    (INVERNO, 18, 15, True), (INVERNO, 18, 16, False), (INVERNO, 17, 30, True),
    ("2026-08-11", 17, 15, True), ("2026-08-11", 17, 16, False),
    (ENVELOPE, 18, 15, True), (ENVELOPE, 18, 16, False),
])
def test_brapi_em_pregao_ate_fim_call_mais_15(dia, h, m, esperado):
    assert brapi_budget.em_pregao(dt(h, m, dia)) is esperado


def test_brapi_janela_mensal_pega_a_maior_grade(monkeypatch):
    assert brapi_budget._janela_pregao_s() == 28500            # 10:00-17:55
    monkeypatch.setenv("B3_AFTER_MARKET", "1")
    assert brapi_budget._janela_pregao_s() == 28800            # 10:00-18:00 (after de verão)


def test_convite_do_resumo_nao_promete_hora_fixa():
    """2026-12-12 (REGRA-02/CONSUMIDORES-01): o convite e o rótulo da Config
    diziam 17:15 o ano todo; no inverno o push sai às 18:20. Sem hora fixa,
    nos dois modos e no espelho do front (paridade skill_ref <-> copy.js)."""
    import pathlib
    from app import skill_ref
    fonte = pathlib.Path(skill_ref.__file__).read_text(encoding="utf-8")
    copy_js = (pathlib.Path(skill_ref.__file__).parents[2] / "web" / "src" / "copy.js").read_text(encoding="utf-8")
    for texto in (fonte, copy_js):
        assert "resumo às 17:15" not in texto
        assert "Resumo do fechamento (17:15)" not in texto
        assert "Quer receber este resumo logo após o fechamento" in texto
