"""Calendário de runtime do motor (Fase 53, H-05).

`app.pregao` é a fonte de verdade do calendário em produção (grade por ofício,
Quarta de Cinzas, feriados, env de vigência). `boris_engine/calendario.py`
(`CalendarioB3`) é só ORÁCULO DE TESTE: o guardião
`tests/test_motor_calendario_h05.py` trava as duas implementações entre si.

Esta classe satisfaz o Protocol `boris_engine.tipos.Calendario` delegando a
`pregao.grade(d)` / `pregao.is_trading_day(d)`.

R-15: NÃO consulta as flags B3_AFTER_MARKET nem B3_DEV_MERCADO_ABERTO.
After-market e mercado forçado são flags de dev/simulação do app; o motor só
enxerga a sessão real. Por isso staging não exercita `on` fora do horário real.

PRE x LEILAO: a grade de `pregao` não distingue; segue-se o `CalendarioB3`
(cancelamento = abertura-30 min até abertura-15 min -> PRE; abertura-15 min
até a abertura -> LEILAO). Para o motor só importa CONTINUO ou não. AFTER nunca
é devolvida (after-market não é sessão do motor).
"""
from datetime import date, datetime, time, timedelta

from boris_engine.tipos import Sessao

from . import pregao


def _hm(d: date, hm) -> datetime:
    return datetime.combine(d, time(hm[0], hm[1]), tzinfo=pregao.BRT)


class CalendarioPregao:
    def eh_pregao(self, d: date) -> bool:
        return bool(pregao.is_trading_day(d))

    def inicio_continuo(self, d: date) -> datetime | None:
        if not self.eh_pregao(d):
            return None
        return _hm(d, pregao.grade(d).abertura)

    def fim_continuo(self, d: date) -> datetime | None:
        if not self.eh_pregao(d):
            return None
        return _hm(d, pregao.grade(d).fechamento)

    def fim_call(self, d: date) -> datetime | None:
        if not self.eh_pregao(d):
            return None
        return _hm(d, pregao.grade(d).fim_call)

    def sessao_em(self, dt: datetime) -> Sessao:
        if dt.tzinfo is None:
            raise ValueError("sessao_em exige datetime com fuso (tzinfo)")
        dt = dt.astimezone(pregao.BRT)
        d = dt.date()
        if not self.eh_pregao(d):
            return Sessao.FECHADO
        ab = self.inicio_continuo(d)
        fe = self.fim_continuo(d)
        fc = self.fim_call(d)
        if ab <= dt < fe:
            return Sessao.CONTINUO
        if fe <= dt < fc:
            return Sessao.CALL
        if ab - timedelta(minutes=15) <= dt < ab:
            return Sessao.LEILAO
        if ab - timedelta(minutes=30) <= dt < ab - timedelta(minutes=15):
            return Sessao.PRE
        return Sessao.FECHADO
