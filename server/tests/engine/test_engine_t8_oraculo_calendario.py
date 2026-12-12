"""Oráculo T8: `exchange_calendars` (BVMF) confere as DATAS de sessão e a abertura
das Cinzas contra o CalendarioB3 (D-11). Pulado sem o pacote (venv lateral).

O fechamento NÃO é comparado: o BVMF fixa 18:00 o ano todo, sem a troca de grade
do DST americano (OC 055/2026-VNC × OC 005/2026-PRE).
"""
from datetime import date, datetime, timedelta

import pytest

xc = pytest.importorskip("exchange_calendars")
pd = pytest.importorskip("pandas")

from boris_engine.calendario import CalendarioB3
from boris_engine.tipos import BRT

pytestmark = pytest.mark.filterwarnings("ignore")

# data -> motivo/ofício. Divergência nova quebra o teste; conhecida fica aqui.
DIVERGENCIAS_CONHECIDAS: dict[date, str] = {}


def _cal_xc():
    nomes = [n for n in xc.get_calendar_names(include_aliases=True)
             if any(k in n.upper() for k in ("BVMF", "B3", "XBSP", "BOVESPA"))]
    assert nomes == ["BVMF"], nomes
    return xc.get_calendar(nomes[0])


def _abertura_brt(cal, d: date) -> datetime:
    return cal.session_open(pd.Timestamp(d)).to_pydatetime().astimezone(BRT)


def test_datas_de_sessao_batem_com_bvmf():
    cal_xc = _cal_xc()
    meu = CalendarioB3()
    divergentes = {}
    d = date(2026, 1, 1)
    while d <= date(2027, 12, 10):
        if cal_xc.is_session(pd.Timestamp(d)) != meu.eh_pregao(d):
            divergentes[d] = f"bvmf={cal_xc.is_session(pd.Timestamp(d))} motor={meu.eh_pregao(d)}"
        d += timedelta(days=1)
    assert set(divergentes) == set(DIVERGENCIAS_CONHECIDAS), divergentes


@pytest.mark.parametrize("d", [date(2026, 2, 18), date(2027, 2, 10)])
def test_abertura_das_cinzas(d):
    assert _abertura_brt(_cal_xc(), d) == CalendarioB3().inicio_continuo(d)


def test_abertura_normal():
    d = date(2026, 12, 10)
    assert _abertura_brt(_cal_xc(), d) == CalendarioB3().inicio_continuo(d)
