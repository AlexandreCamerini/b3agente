"""Calendário e janela de negociação da B3 — fonte ÚNICA de "a bolsa está
aberta agora?".

POR QUE EXISTE (2026-08-17, pedido do Alex): `agent.in_market_hours` era
`seg–sex, 10 <= hora < 18` e o próprio docstring assumia ser "aproximada".
Custava requisição à toa em duas janelas, contra a tabela oficial de horários
do mercado a vista:

  • 16:55 → 18:00 — o pregão contínuo fecha às 16:55. O que vem depois é call
    de fechamento (16:55–17:00), zona morta e after-market. Com o laço a 300s
    e a passada intraday varrendo 65 ativos, era ~13 passadas/dia jogadas fora.
  • FERIADOS — só sábado e domingo eram excluídos. Um feriado com o portão
    aberto o dia inteiro são ~83 passadas × 65 ativos, e a B3 tem 10 a 12 por
    ano.

AFTER-MARKET (17:30–18:00) FICA DE FORA, decisão explícita do Alex: as regras
lá são outras (só ativos que negociaram no pregão regular, oscilação limitada
a ±2% do fechamento) e a fonte de cotação pode não refletir aquilo — simular
execução ali ensinaria um comportamento que não generaliza. `B3_AFTER_MARKET=1`
liga, para quem quiser assumir a diferença.

Os feriados MÓVEIS são derivados da Páscoa, então o calendário vale para
qualquer ano sem manutenção anual e sem dependência nova. O que a B3 anuncia
caso a caso (24/12 e 31/12, luto oficial, etc.) entra em `_EXCECOES` ou na env
`B3_FERIADOS_EXTRA`.

GRADE POR DATA (2026-12-12, quick 261212-men): a grade horária NÃO é fixa — a
B3 a troca junto com o horário de verão dos EUA (OC 055/2026-VNC, vigente desde
03/11/2026: contínuo 10:00–17:55, call até 18:00, sem after-market diário; OC
005/2026-PRE, verão 09/03–02/11/2026: contínuo até 16:55, call até 17:00,
after 17:30–18:00). `grade(d)` é a fonte única: tabela datada de vigências
confirmadas por ofício + envelope seguro fora delas (DECISIONS.md 2026-12-12).
As constantes `ABERTURA`/`FECHAMENTO`/`AFTER_*` ficam só por compatibilidade
(grade de VERÃO); código novo lê `grade(d)`.
"""
import os
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple, Optional

BRT = timezone(timedelta(hours=-3))

# LEGADO (2026-12-12): grade de VERÃO americano (OC 005/2026-PRE). Mantidas
# exportadas só por compatibilidade; NÃO usar em código novo — ler `grade(d)`.
ABERTURA = (10, 0)      # início da negociação contínua
FECHAMENTO = (16, 55)   # fim da negociação contínua (o call de fechamento não negocia)
AFTER_INICIO = (17, 30)
AFTER_FIM = (18, 0)

# Corte do vencimento de opção no PRÓPRIO dia. LEGADO (valor de verão): a regra
# vigente é `corte_vencimento(d)` = fim do call + 60 min (decisão do Alex,
# DECISIONS.md 2026-12-12, "passa para 19:00"). Antes era 18:00 fixo, que no
# inverno coincidia com o fim do call e podia ler o candle diário ainda parcial.
CORTE_VENCIMENTO_DIA = (18, 0)
CORTE_VENCIMENTO_DESLOC_MIN = 60


class Grade(NamedTuple):
    """Grade do mercado à vista num dia. `fechamento` = fim do contínuo."""
    abertura: tuple
    fechamento: tuple
    fim_call: tuple
    after: Optional[tuple]   # ((h, m), (h, m)) ou None
    regime: str
    fonte: str


GRADE_VERAO_EUA = Grade((10, 0), (16, 55), (17, 0), ((17, 30), (18, 0)),
                        "verao_eua", "OC 005/2026-PRE")
GRADE_INVERNO_EUA = Grade((10, 0), (17, 55), (18, 0), None,
                          "inverno_eua", "OC 055/2026-VNC")
# Envelope seguro fora de qualquer vigência confirmada: executa só até 16:55
# (interseção das duas grades: nunca com a B3 em call) e as janelas
# pós-fechamento usam o fim de call mais tardio (18:00). Sem after-market.
GRADE_A_CONFIRMAR = Grade((10, 0), (16, 55), (18, 0), None,
                          "a_confirmar", "sem ofício para a data (envelope seguro)")

# Vigências CONFIRMADAS por ofício, [início, fim] inclusivos.
#  • verão americano 2026: OC 005/2026-PRE (09/03 a 02/11/2026).
#  • inverno 2026/27: OC 055/2026-VNC (publicado 29/10/2026, vigente desde
#    03/11/2026). O ofício não tem data de fim; 14/03/2027 é o domingo de início
#    do DST americano de 2027 (2º domingo de março) — a troca vale do dia útil
#    seguinte. A regra DST só fecha a vigência aberta, nunca estende a grade.
# Ofício novo -> nova linha aqui ou env `B3_GRADE_VIGENCIAS`.
_VIGENCIAS = (
    (date(2026, 3, 9), date(2026, 11, 2), GRADE_VERAO_EUA),
    (date(2026, 11, 3), date(2027, 3, 14), GRADE_INVERNO_EUA),
)
_REGIMES_ENV = {"verao": GRADE_VERAO_EUA, "inverno": GRADE_INVERNO_EUA}

# Feriados nacionais de data fixa em que a B3 não abre.
_FIXOS = {
    (1, 1),    # Confraternização Universal
    (4, 21),   # Tiradentes
    (5, 1),    # Dia do Trabalho
    (9, 7),    # Independência
    (10, 12),  # Nossa Senhora Aparecida
    (11, 2),   # Finados
    (11, 15),  # Proclamação da República
    (11, 20),  # Consciência Negra (nacional desde 2024)
    (12, 25),  # Natal
}

# Datas que NÃO saem de regra — a B3 anuncia por ofício. Manter à mão, por ano.
# 24/12 e 31/12: sem pregão quando caem em dia útil (prática consolidada).
_EXCECOES = set()


def _pascoa(ano: int) -> date:
    """Domingo de Páscoa (algoritmo anônimo/Meeus). Base dos feriados móveis."""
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


def _extra_da_env() -> set:
    """`B3_FERIADOS_EXTRA=2026-12-24,2026-12-31` — fecha um dia sem deploy."""
    out = set()
    for pedaco in (os.environ.get("B3_FERIADOS_EXTRA") or "").split(","):
        pedaco = pedaco.strip()
        if not pedaco:
            continue
        try:
            a, m, d = pedaco.split("-")
            out.add(date(int(a), int(m), int(d)))
        except (ValueError, TypeError):
            continue  # entrada malformada nunca derruba o laço
    return out


def _vigencias_da_env() -> list:
    """`B3_GRADE_VIGENCIAS=2027-03-15:2027-11-07=verao,...` (início e fim
    inclusivos; regime `verao`|`inverno`). Item malformado é ignorado — nunca
    derruba o laço. Tem precedência sobre `_VIGENCIAS`."""
    out = []
    for pedaco in (os.environ.get("B3_GRADE_VIGENCIAS") or "").split(","):
        pedaco = pedaco.strip()
        if not pedaco:
            continue
        try:
            datas, regime = pedaco.split("=")
            ini, fim = datas.split(":")
            g = _REGIMES_ENV[regime.strip().lower()]
            di = date(*(int(x) for x in ini.strip().split("-")))
            df = date(*(int(x) for x in fim.strip().split("-")))
        except (ValueError, TypeError, KeyError):
            continue
        out.append((di, df, g._replace(fonte="env B3_GRADE_VIGENCIAS")))
    return out


def agora_brt() -> datetime:
    """Ponto de relógio patchável (testes fixam a data sem tocar o resto)."""
    return datetime.now(BRT)


def _grade_base(d: date) -> Grade:
    for ini, fim, g in _vigencias_da_env():
        if ini <= d <= fim:
            return g
    for ini, fim, g in _VIGENCIAS:
        if ini <= d <= fim:
            return g
    return GRADE_A_CONFIRMAR


def grade(d: date = None) -> Grade:
    """Grade horária da B3 na data `d`: env, depois tabela, depois envelope.

    Quarta-feira de Cinzas (Páscoa − 46): o contínuo só abre às 13:00 (OC
    003/2026-VNC e OC 057/2026-VNC; 2026-12-12, REGRA-04). O resto da grade
    do dia não muda."""
    d = d or agora_brt().date()
    g = _grade_base(d)
    if d == _pascoa(d.year) - timedelta(days=46):
        g = g._replace(abertura=(13, 0))
    return g


_AVISO_GRADE_DIA = None   # último dia de pregão em que o aviso saiu


def avisar_grade_a_confirmar(d: date = None) -> bool:
    """REGRA-03 (2026-12-12): `_VIGENCIAS` expira em silêncio — passada a última
    linha, `grade()` cai no envelope (contínuo até 16:55) e, no inverno
    seguinte, o agente voltaria a parar a vigia de stop/alvo com a B3 aberta.
    Registra no `obslog` (nível warn) UMA vez por dia de pregão em que a grade
    do dia é `a_confirmar`. True só quando emitiu. Nunca levanta."""
    global _AVISO_GRADE_DIA
    try:
        d = d or agora_brt().date()
        if not is_trading_day(d) or grade(d).regime != "a_confirmar":
            return False
        if _AVISO_GRADE_DIA == d:
            return False
        _AVISO_GRADE_DIA = d
        from . import obslog  # import local: sem ciclo
        obslog.log("pregao", "grade horária da B3 a_confirmar em %s: sem vigência em "
                   "_VIGENCIAS (envelope seguro: executa só até 16:55). Cadastre a "
                   "vigência do ofício ou B3_GRADE_VIGENCIAS." % d.isoformat(),
                   level="warn")
        return True
    except Exception:  # noqa: BLE001 — aviso nunca derruba o laço
        return False


def grade_a_confirmar_hoje() -> bool:
    try:
        return grade(agora_brt().date()).regime == "a_confirmar"
    except Exception:  # noqa: BLE001
        return False


def apos_fim_call(d: date, minutos: int) -> tuple:
    """(h, m) = fim do call do dia `d` + `minutos` (pode ser negativo)."""
    h, m = grade(d).fim_call
    t = h * 60 + m + minutos
    return (t // 60, t % 60)


def corte_vencimento(d: date) -> tuple:
    """(h, m) a partir do qual a opção que vence em `d` liquida NO PRÓPRIO dia:
    fim do call + 60 min — 18:00 no verão americano, 19:00 no inverno, 19:00 no
    envelope `a_confirmar` (decisão do Alex 2026-12-12)."""
    return apos_fim_call(d, CORTE_VENCIMENTO_DESLOC_MIN)


def feriados(ano: int) -> set:
    """Todos os feriados da B3 no ano: fixos + móveis + exceções + env."""
    p = _pascoa(ano)
    moveis = {
        p - timedelta(days=48),  # Carnaval (segunda)
        p - timedelta(days=47),  # Carnaval (terça)
        p - timedelta(days=2),   # Sexta-feira Santa
        p + timedelta(days=60),  # Corpus Christi
    }
    fixos = {date(ano, m, d) for (m, d) in _FIXOS}
    # 24/12 e 31/12 só contam como fechado quando caem em dia útil.
    fim_de_ano = {d for d in (date(ano, 12, 24), date(ano, 12, 31)) if d.weekday() < 5}
    return fixos | moveis | fim_de_ano | {d for d in _EXCECOES if d.year == ano} | {
        d for d in _extra_da_env() if d.year == ano}


def is_holiday(d: date) -> bool:
    return d in feriados(d.year)


def is_trading_day(d: date = None) -> bool:
    """Dia com pregão: útil e não feriado. Usado também pelos jobs DIÁRIOS
    (radar, aquecimento de fundamentos, avaliação de análises) — eles rodam
    fora da janela de horário de propósito (o radar é 8h45, pré-abertura),
    mas não faz sentido nenhum rodarem em sábado ou feriado."""
    d = d or agora_brt().date()
    return d.weekday() < 5 and not is_holiday(d)


def _dentro(agora: datetime, ini, fim) -> bool:
    hm = (agora.hour, agora.minute)
    return ini <= hm < fim


def after_market_ligado() -> bool:
    return (os.environ.get("B3_AFTER_MARKET") or "").strip() in ("1", "true", "TRUE", "yes")


def dev_mercado_aberto_forcado() -> bool:
    """`B3_DEV_MERCADO_ABERTO=1` — força `in_market_hours()` a `True` pra
    exercitar em horário qualquer os fluxos que só rodam com o pregão aberto
    (checkpoints humanos, QA visual). Não toca cotação/candle/opções — essas
    continuam vindo da fonte real (brapi/Yahoo/mydata) e podem estar
    atrasadas ou indisponíveis de verdade fora do horário real, mesmo com
    isto ligado.

    ONDE PODE SER LIGADO: dev local e o environment `staging` do Railway.
    NUNCA em produção — lá o horário real é o que protege o usuário de operar
    contra dado parado. Até 2026-09-07 este docstring dizia "nunca setado no
    Railway", o que excluía staging por engano: staging existe exatamente
    para exercitar fluxo que produção não pode exercitar. Ligado em staging
    naquela data para destravar a execução de ordem pendente num feriado
    (7/9) — junto com `B3_AGENT_KILL=0`, porque o scheduler exige os DOIS
    portões (`agent.py`, `if not kill_switch_on() and in_market_hours()`);
    só este aqui não destrava nada."""
    return (os.environ.get("B3_DEV_MERCADO_ABERTO") or "").strip() in ("1", "true", "TRUE", "yes")


def in_market_hours(now: datetime = None) -> bool:
    """A bolsa está negociando AGORA? Fonte única — `agent.in_market_hours`
    delega para cá, e com ele intraday/timing/timing_watch inteiros.

    Usa a grade DO DIA (`grade(d)`). Fora: pré-abertura (09:45–10:00), call de
    fechamento, zona morta e after-market — este só existe onde a grade do dia
    tem after (verão) E `B3_AFTER_MARKET=1`.
    """
    if dev_mercado_aberto_forcado():
        return True
    agora = now or agora_brt()
    if agora.tzinfo is not None:
        agora = agora.astimezone(BRT)  # naive segue como BRT
    if not is_trading_day(agora.date()):
        return False
    g = grade(agora.date())
    if _dentro(agora, g.abertura, g.fechamento):
        return True
    return bool(g.after) and after_market_ligado() and _dentro(agora, g.after[0], g.after[1])
