"""Calendário B3 do motor: feriados, grade horária POR DATA e sessão de um instante.

POR QUE EXISTE (D-11, Fase 52): R1, R5, R7 e o watchdog precisam saber se o
pregão contínuo está aberto agora e quando começou hoje. O pacote não pode
importar `app` (guardião de pureza), então o calendário vive aqui, sem env e
sem relógio global; tudo que é ad hoc entra por parâmetro do construtor.

FERIADOS espelham `app.pregao.feriados` POR DESENHO (fixos + Páscoa−48/−47/−2/+60
+ 24/12 e 31/12 em dia útil); o guardião em `test_engine_calendario.py` trava a
paridade de 2020 a 2035. A lista oficial é o Anexo 1 dos ofícios OC 003/2026-VNC
(2026) e OC 057/2026-VNC (2027). Feriado ad hoc entra por `feriados_extra` (a B3
se reserva o direito de alterar o calendário).

GRADE muda duas vezes por ano com o horário de verão dos EUA (OC 055/2026-VNC
× OC 005/2026-PRE): verão <=> `inicio_dst_eua(ano) < d < fim_dst_eua(ano)`
(primeiro pregão depois do domingo de troca). A grade de verão de 2027 repete a
de 2026 `[a confirmar]` (ofício ainda não publicado).

DIVERGÊNCIA REGISTRADA (não resolvida aqui; vai ao ADR-028 e à Fase 2):
`app.pregao.FECHAMENTO = (16, 55)` é a grade de verão fixa o ano todo; no
inverno americano o contínuo vai até 17:55 (OC 055/2026-VNC).
DADO OBSERVADO: as fixtures Yahoo 5m de nov–dez/2026 terminam o volume às 16:55
(e às vezes uma barra sintética 17:00 de volume 0), e o `currentTradingPeriod.regular`
do Yahoo diz 10:00–17:00 (desatualizado). Os carimbos de fechamento de MGLU3 em
11/12 (brapi 21:00Z = 18:00 BRT; Yahoo ~18:05 BRT) corroboram o OC 055: a série 5m
do Yahoo está truncada na janela `regular` dele. O default aqui é o OC 055.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Mapping

from .tipos import BRT, Sessao

_FIXOS = (
    (1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25),
)


def pascoa(ano: int) -> date:
    """Domingo de Páscoa (algoritmo anônimo/Meeus), igual a `app.pregao._pascoa`."""
    a = ano % 19
    b, c = divmod(ano, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    lo = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * lo) // 451
    mes, dia = divmod(h + lo - 7 * m + 114, 31)
    return date(ano, mes, dia + 1)


def feriados_b3(ano: int) -> frozenset[date]:
    """Feriados em que a B3 não abre (sem env). Anexo 1 de OC 003/2026-VNC e OC 057/2026-VNC."""
    p = pascoa(ano)
    moveis = {p - timedelta(days=48), p - timedelta(days=47),
              p - timedelta(days=2), p + timedelta(days=60)}
    fixos = {date(ano, m, d) for (m, d) in _FIXOS}
    fim_de_ano = {d for d in (date(ano, 12, 24), date(ano, 12, 31)) if d.weekday() < 5}
    return frozenset(fixos | moveis | fim_de_ano)


def _enesimo_domingo(ano: int, mes: int, n: int) -> date:
    d = date(ano, mes, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)  # primeiro domingo
    return d + timedelta(weeks=n - 1)


def inicio_dst_eua(ano: int) -> date:
    """2º domingo de março."""
    return _enesimo_domingo(ano, 3, 2)


def fim_dst_eua(ano: int) -> date:
    """1º domingo de novembro."""
    return _enesimo_domingo(ano, 11, 1)


def vencimento_mensal(ano: int, mes: int, eh_pregao) -> date:
    """3ª sexta-feira; sem pregão nela, o pregão útil imediatamente anterior
    (52-RESEARCH-B3 §3.1). Semanais [a confirmar]: sem janela especial."""
    d = date(ano, mes, 1)
    d += timedelta(days=(4 - d.weekday()) % 7)  # primeira sexta
    d += timedelta(weeks=2)
    while not eh_pregao(d):
        d -= timedelta(days=1)
    return d


@dataclass(frozen=True)
class Grade:
    pre_inicio: time
    leilao_inicio: time
    continuo_inicio: time
    continuo_fim: time
    call_fim: time
    afters: tuple[tuple[time, time], ...] = ()


# Inverno americano (vigente desde 03/11/2026): OC 055/2026-VNC, Anexos 2 e 3.
# Cancelamento 09:30–09:45, pré-abertura/call de abertura 09:45–10:00,
# contínuo 10:00–17:55, call de fechamento 17:55–18:00, sem after-market.
GRADE_INVERNO_EUA = Grade(
    pre_inicio=time(9, 30),
    leilao_inicio=time(9, 45),
    continuo_inicio=time(10, 0),
    continuo_fim=time(17, 55),
    call_fim=time(18, 0),
)

# Verão americano (09/03 a 02/11/2026): OC 005/2026-PRE, Anexos 3 e 4.
# Pré-abertura 09:45–10:00, contínuo 10:00–16:55, call 16:55–17:00,
# after-market 17:30–18:00. Início do cancelamento 09:30 [a confirmar]: o OC 005
# lido só cita a pré-abertura 09:45.
GRADE_VERAO_EUA = Grade(
    pre_inicio=time(9, 30),
    leilao_inicio=time(9, 45),
    continuo_inicio=time(10, 0),
    continuo_fim=time(16, 55),
    call_fim=time(17, 0),
    afters=((time(17, 30), time(18, 0)),),
)

# Janela after do dia de vencimento de opções: inverno 19:25–19:40
# (OC 055/2026-VNC); verão 18:25–18:40 (OC 005/2026-PRE). No verão ela convive
# com o after diário 17:30–18:00 — a interação exata é [a confirmar].
_AFTER_VENC_INVERNO = (time(19, 25), time(19, 40))
_AFTER_VENC_VERAO = (time(18, 25), time(18, 40))

# Quarta-feira de Cinzas (Páscoa−46): cancelamento 12:30–12:45, call de
# abertura 12:45–13:00, contínuo a partir de 13:00 (OC 003/2026-VNC e
# OC 057/2026-VNC; 18/02/2026 e 10/02/2027).
_CINZAS = (time(12, 30), time(12, 45), time(13, 0))


def _somar(t: time, minutos: int) -> time:
    base = datetime(2000, 1, 1, t.hour, t.minute) + timedelta(minutes=minutos)
    return base.time()


class CalendarioB3:
    """Calendário de sessões da B3 (mercado à vista). Satisfaz `tipos.Calendario`.

    Intervalos semiabertos [início, fim). `grades_por_periodo` (inclusive nas
    duas pontas) tem precedência sobre a regra DST; `fechamentos_especiais[d] = t`
    encerra o contínuo em `t` e o call em `t + 5 min`.
    """

    def __init__(
        self,
        *,
        feriados_extra: frozenset[date] = frozenset(),
        fechamentos_especiais: Mapping[date, time] | None = None,
        grades_por_periodo: tuple[tuple[date, date, Grade], ...] = (),
    ):
        self._extra = frozenset(feriados_extra)
        self._fech = dict(fechamentos_especiais or {})
        self._periodos = tuple(grades_por_periodo)
        self._cache: dict[int, frozenset[date]] = {}

    def feriados(self, ano: int) -> frozenset[date]:
        if ano not in self._cache:
            self._cache[ano] = feriados_b3(ano) | {d for d in self._extra if d.year == ano}
        return self._cache[ano]

    def eh_pregao(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.feriados(d.year)

    def grade(self, d: date) -> Grade | None:
        if not self.eh_pregao(d):
            return None
        g = None
        for ini, fim, gp in self._periodos:
            if ini <= d <= fim:
                g = gp
                break
        if g is None:
            verao = inicio_dst_eua(d.year) < d < fim_dst_eua(d.year)
            g = GRADE_VERAO_EUA if verao else GRADE_INVERNO_EUA
        if d == pascoa(d.year) - timedelta(days=46):
            g = Grade(_CINZAS[0], _CINZAS[1], _CINZAS[2], g.continuo_fim, g.call_fim, g.afters)
        if vencimento_mensal(d.year, d.month, self.eh_pregao) == d:
            venc = _AFTER_VENC_VERAO if g.afters else _AFTER_VENC_INVERNO
            g = Grade(g.pre_inicio, g.leilao_inicio, g.continuo_inicio,
                      g.continuo_fim, g.call_fim, g.afters + (venc,))
        if d in self._fech:
            t = self._fech[d]
            g = Grade(g.pre_inicio, g.leilao_inicio, g.continuo_inicio,
                      t, _somar(t, 5), g.afters)
        return g

    def sessao_em(self, dt: datetime) -> Sessao:
        if dt.tzinfo is None:
            raise ValueError("sessao_em exige datetime com fuso (tzinfo)")
        dt = dt.astimezone(BRT)
        g = self.grade(dt.date())
        if g is None:
            return Sessao.FECHADO
        t = dt.time()
        if g.pre_inicio <= t < g.leilao_inicio:
            return Sessao.PRE
        if g.leilao_inicio <= t < g.continuo_inicio:
            return Sessao.LEILAO
        if g.continuo_inicio <= t < g.continuo_fim:
            return Sessao.CONTINUO
        if g.continuo_fim <= t < g.call_fim:
            return Sessao.CALL
        for ini, fim in g.afters:
            if ini <= t < fim:
                return Sessao.AFTER
        return Sessao.FECHADO

    def inicio_continuo(self, d: date) -> datetime | None:
        g = self.grade(d)
        return None if g is None else datetime.combine(d, g.continuo_inicio, tzinfo=BRT)

    def fim_continuo(self, d: date) -> datetime | None:
        g = self.grade(d)
        return None if g is None else datetime.combine(d, g.continuo_fim, tzinfo=BRT)

    def fim_call(self, d: date) -> datetime | None:
        """Fim do call de fechamento (A11): o preço de fechamento oficial só
        existe depois dele."""
        g = self.grade(d)
        return None if g is None else datetime.combine(d, g.call_fim, tzinfo=BRT)
