"""Guardião H-05 (Fase 53): CalendarioPregao (runtime) x CalendarioB3 (oráculo)."""
from datetime import date, datetime, time, timedelta

from boris_engine import CalendarioB3
from boris_engine.tipos import BRT, Sessao

from app import pregao
from app.calendario_pregao import CalendarioPregao

from .fonte_python import sem_comentarios

INICIO, FIM = date(2026, 3, 9), date(2027, 3, 14)
INSTANTES = [time(9, 44), time(9, 45), time(10, 0), time(16, 54), time(16, 55),
             time(17, 54), time(17, 55), time(18, 0)]


def _dias():
    d = INICIO
    while d <= FIM:
        yield d
        d += timedelta(days=1)


def test_continuo_e_eh_pregao_coincidem_com_oraculo_na_janela():
    cal, orc = CalendarioPregao(), CalendarioB3()
    difs = []
    for d in _dias():
        if cal.eh_pregao(d) != orc.eh_pregao(d):
            difs.append((d, "eh_pregao", cal.eh_pregao(d), orc.eh_pregao(d)))
            continue
        if not orc.eh_pregao(d):
            continue
        for t in INSTANTES:
            dt = datetime.combine(d, t, tzinfo=BRT)
            a = cal.sessao_em(dt) is Sessao.CONTINUO
            b = orc.sessao_em(dt) is Sessao.CONTINUO
            if a != b:
                difs.append((d, t, a, b))
    assert difs == []


def test_bordas_iguais_ao_oraculo():
    cal, orc = CalendarioPregao(), CalendarioB3()
    for d in _dias():
        if not orc.eh_pregao(d):
            assert cal.inicio_continuo(d) is None and cal.fim_call(d) is None
            continue
        assert cal.inicio_continuo(d) == orc.inicio_continuo(d)
        assert cal.fim_continuo(d) == orc.fim_continuo(d)
        assert cal.fim_call(d) == orc.fim_call(d)
        assert cal.inicio_continuo(d).tzinfo is not None


def test_quarta_de_cinzas_abre_13h():
    cal = CalendarioPregao()
    d = date(2027, 2, 10)
    assert cal.sessao_em(datetime(2027, 2, 10, 12, 59, tzinfo=BRT)) is not Sessao.CONTINUO
    assert cal.sessao_em(datetime(2027, 2, 10, 13, 0, tzinfo=BRT)) is Sessao.CONTINUO
    assert cal.inicio_continuo(d).hour == 13


def test_flags_de_dev_nao_abrem_o_motor(monkeypatch):
    monkeypatch.setenv("B3_AFTER_MARKET", "1")
    monkeypatch.setenv("B3_DEV_MERCADO_ABERTO", "1")
    cal = CalendarioPregao()
    assert cal.sessao_em(datetime(2026, 12, 12, 11, 0, tzinfo=BRT)) is Sessao.FECHADO  # sábado
    assert cal.sessao_em(datetime(2026, 12, 14, 20, 0, tzinfo=BRT)) is Sessao.FECHADO
    assert cal.sessao_em(datetime(2026, 12, 14, 11, 0, tzinfo=BRT)) is Sessao.CONTINUO


def test_nao_consulta_flags_de_dev_no_codigo():
    import pathlib
    src = sem_comentarios(pathlib.Path(__file__).parents[1].joinpath(
        "app", "calendario_pregao.py").read_text())
    assert "after_market_ligado" not in src
    assert "dev_mercado_aberto_forcado" not in src
    assert "datetime.now" not in src
