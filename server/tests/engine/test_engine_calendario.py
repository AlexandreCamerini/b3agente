"""Calendário B3 do motor (Fase 52, plano 02, D-11, T8).

Guardião de feriados: o teste importa `app.pregao` (permitido); o pacote nunca.
"""
import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

from boris_engine.calendario import (
    GRADE_INVERNO_EUA,
    GRADE_VERAO_EUA,
    CalendarioB3,
    feriados_b3,
    pascoa,
    vencimento_mensal,
)
from boris_engine.tipos import BRT, Calendario, Sessao

FIX = Path(__file__).parent / "fixtures" / "candles5m"


def test_pascoa():
    assert pascoa(2026) == date(2026, 4, 5)
    assert pascoa(2027) == date(2027, 3, 28)


@pytest.mark.parametrize("ano", range(2020, 2036))
def test_feriados_identicos_ao_app_pregao(ano, monkeypatch):
    monkeypatch.delenv("B3_FERIADOS_EXTRA", raising=False)
    from app import pregao
    assert feriados_b3(ano) == frozenset(pregao.feriados(ano))


def test_feriados_2026_conteudo():
    f = feriados_b3(2026)
    for d in [(2, 16), (2, 17), (4, 3), (6, 4), (11, 20), (12, 24), (12, 25), (12, 31)]:
        assert date(2026, *d) in f
    assert date(2026, 2, 18) not in f


def test_eh_pregao_basico():
    cal = CalendarioB3()
    assert cal.eh_pregao(date(2026, 12, 12)) is False  # sábado
    assert cal.eh_pregao(date(2026, 12, 11)) is True
    cal2 = CalendarioB3(feriados_extra=frozenset({date(2026, 12, 14)}))
    assert cal2.eh_pregao(date(2026, 12, 14)) is False
    assert 14 not in {d.day for d in cal.feriados(2026) if d.month == 12}


def _datas_fixture():
    out = set()
    for tk in ("RENT3", "MGLU3", "VIVT3", "WEGE3"):
        r = json.loads((FIX / f"{tk}.json").read_text())["chart"]["result"][0]
        for ts in r["timestamp"]:
            out.add(datetime.fromtimestamp(ts, BRT).date())
    return out


def test_cruzamento_com_fixture():
    cal = CalendarioB3()
    datas = _datas_fixture()
    assert datas
    for d in datas:
        assert cal.eh_pregao(d), d
    uteis = [date(2026, 11, 12) + timedelta(days=i) for i in range(30)]
    uteis = [d for d in uteis if d <= date(2026, 12, 11) and d.weekday() < 5]
    sem_candle = [d for d in uteis if d not in datas]
    assert sem_candle == [date(2026, 11, 20)]
    assert not cal.eh_pregao(date(2026, 11, 20))


def _dt(y, m, d, hh, mm, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=BRT)


P, L, C, K, A, F = (Sessao.PRE, Sessao.LEILAO, Sessao.CONTINUO, Sessao.CALL,
                    Sessao.AFTER, Sessao.FECHADO)

CASOS = [
    # inverno 10/12/2026
    (_dt(2026, 12, 10, 9, 29), F), (_dt(2026, 12, 10, 9, 40), P),
    (_dt(2026, 12, 10, 9, 50), L), (_dt(2026, 12, 10, 10, 0), C),
    (_dt(2026, 12, 10, 16, 55), C), (_dt(2026, 12, 10, 17, 30), C),
    (_dt(2026, 12, 10, 17, 54, 59), C), (_dt(2026, 12, 10, 17, 55), K),
    (_dt(2026, 12, 10, 18, 0), F), (_dt(2026, 12, 10, 19, 30), F),
    # verão 10/06/2026
    (_dt(2026, 6, 10, 16, 54), C), (_dt(2026, 6, 10, 16, 55), K),
    (_dt(2026, 6, 10, 17, 0), F), (_dt(2026, 6, 10, 17, 30), A),
    (_dt(2026, 6, 10, 17, 59), A), (_dt(2026, 6, 10, 18, 0), F),
    # troca de grade
    (_dt(2026, 3, 6, 17, 30), C), (_dt(2026, 3, 9, 17, 30), A),
    (_dt(2026, 10, 30, 17, 30), A), (_dt(2026, 11, 3, 17, 30), C),
    # Cinzas (T8)
    (_dt(2026, 2, 18, 11, 0), F), (_dt(2026, 2, 18, 12, 35), P),
    (_dt(2026, 2, 18, 12, 50), L), (_dt(2026, 2, 18, 13, 0), C),
    (_dt(2026, 2, 18, 17, 54), C), (_dt(2026, 2, 18, 17, 55), K),
    (_dt(2026, 2, 18, 18, 0), F), (_dt(2027, 2, 10, 13, 0), C),
    # feriados / fim de semana
    (_dt(2026, 12, 25, 11, 0), F), (_dt(2026, 12, 24, 11, 0), F),
    (_dt(2026, 12, 31, 11, 0), F), (_dt(2026, 2, 16, 11, 0), F),
    (_dt(2026, 11, 20, 11, 0), F), (_dt(2026, 12, 12, 11, 0), F),
    # vencimento mensal (inverno) e semanal
    (_dt(2026, 12, 18, 19, 30), A), (_dt(2026, 12, 18, 19, 45), F),
    (_dt(2026, 12, 11, 19, 30), F),
    # overrides
    (_dt(2026, 12, 10, 10, 0), C),
]


@pytest.mark.parametrize("dt,esperada", CASOS)
def test_sessao_em(dt, esperada):
    assert CalendarioB3().sessao_em(dt) == esperada


def test_inicio_fim_continuo():
    cal = CalendarioB3()
    assert cal.inicio_continuo(date(2026, 12, 10)) == _dt(2026, 12, 10, 10, 0)
    assert cal.fim_continuo(date(2026, 12, 10)) == _dt(2026, 12, 10, 17, 55)
    assert cal.fim_continuo(date(2026, 6, 10)) == _dt(2026, 6, 10, 16, 55)
    assert cal.inicio_continuo(date(2026, 2, 18)) == _dt(2026, 2, 18, 13, 0)


@pytest.mark.parametrize("d", [date(2026, 12, 25), date(2026, 12, 24),
                               date(2026, 12, 31), date(2026, 2, 16),
                               date(2026, 11, 20)])
def test_feriado_sem_grade(d):
    cal = CalendarioB3()
    assert cal.inicio_continuo(d) is None
    assert cal.fim_continuo(d) is None
    assert cal.grade(d) is None


def test_vencimento_mensal():
    cal = CalendarioB3()
    assert vencimento_mensal(2026, 12, cal.eh_pregao) == date(2026, 12, 18)
    cal2 = CalendarioB3(feriados_extra=frozenset({date(2026, 12, 18)}))
    assert vencimento_mensal(2026, 12, cal2.eh_pregao) == date(2026, 12, 17)


def test_overrides_fechamento_especial():
    cal = CalendarioB3(fechamentos_especiais={date(2026, 12, 15): time(13, 0)})
    assert cal.sessao_em(_dt(2026, 12, 15, 12, 59)) == C
    assert cal.sessao_em(_dt(2026, 12, 15, 13, 0)) == K
    assert cal.sessao_em(_dt(2026, 12, 15, 13, 5)) == F
    assert cal.fim_continuo(date(2026, 12, 15)) == _dt(2026, 12, 15, 13, 0)


def test_override_grade_por_periodo():
    cal = CalendarioB3(grades_por_periodo=(
        (date(2026, 12, 1), date(2026, 12, 31), GRADE_VERAO_EUA),))
    assert cal.sessao_em(_dt(2026, 12, 10, 17, 30)) == A
    assert GRADE_INVERNO_EUA != GRADE_VERAO_EUA


def test_fuso_e_ingenuo():
    cal = CalendarioB3()
    assert cal.sessao_em(datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)) == C
    with pytest.raises(ValueError):
        cal.sessao_em(datetime(2026, 12, 10, 11, 0))


def test_satisfaz_protocol():
    cal = CalendarioB3()
    for m in ("eh_pregao", "sessao_em", "inicio_continuo", "fim_continuo"):
        assert callable(getattr(cal, m))
    assert Calendario is not None
