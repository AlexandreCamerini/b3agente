"""Orçamento de requisições da brapi (ADR-008, Fase 2 do qa/43).

A cota do plano gratuito é finita (15.000/mês, medida em 11/08/2026) e uma
recusa por plano DEBITA cota — então o controle é local e ANTES da chamada.
Política decidida no ADR-008:

  • teto diário = B3_BRAPI_COTA_MES ÷ 21 pregões (~700 com a cota padrão);
  • fatias: spot ~57%, delta diário ~21%, fundamentos ~4%, agente ~11%
    (261209-cot), reserva o resto;
  • fatia estourada consome da reserva; reserva esgotada = fatia bloqueada;
  • SOFT STOP a 80% da fatia (`degradado()` → quem chama alonga TTL);
  • HARD STOP a 100% do teto do dia (brapi silencia até o próximo pregão);
  • consumo só na janela de negociação da B3 — desde 2026-08-17 vem de
    `pregao.py` (da abertura até o fim do call do dia + 15 min — verão 17:15, inverno 18:15
    desde 2026-12-12, quick 261212-men —, sem fim de semana e sem feriado), não
    mais de uma janela própria que ignorava o calendário. Fora dela,
    `pode_gastar()` é False.

Persistência: contador do dia no `kv` do SQLite (sobrevive a deploy), mesma
postura do L2 de `candle_cache` — a conexão é injetada no boot e a ausência
dela degrada para memória, nunca derruba. O header `x-ratelimit-remaining`
(capturado por `brapi.py` a cada resposta) é a VERDADE da brapi; o contador
local é a previsão — `snapshot()` expõe os dois para reconciliação a olho.
"""
import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

# A-11 (auditoria de 2026-09-10): trava dedicada para o read-modify-write de
# `_estado` — PORTADA do módulo irmão `mydata_budget.py`, que fechou esta
# mesma classe de bug no WR-01 (09-REVIEW.md). Aqui a correção é DEFESA EM
# PROFUNDIDADE, não conserto de defeito ativo: a verificação adversarial da
# auditoria rodou 50 chamadas concorrentes contra o contador sem UMA
# corrupção, porque nenhum call site real tem ponto de espera entre a
# checagem e o débito — só quebra com pausa artificial que o código não tem.
# O que se corrige é a ASSIMETRIA entre os dois módulos de orçamento: com um
# irmão travado e o outro não, o próximo refactor que introduzir um await no
# meio reintroduz o problema sem ninguém notar. RLock porque `reservar()`
# chama `pode_gastar()`/`debita()` por dentro da própria trava.
BRAPI_BUDGET_LOCK = threading.RLock()

BRT = timezone(timedelta(hours=-3))
PREGOES_MES = 21
# 261209-cot (auditoria A1, 2026-12-09): `agente` é a fatia do CICLO DO
# OPERADOR (stop/alvo/pendentes/snapshot) — tirada da reserva (123 → 42 com a
# cota padrão), sem mexer no teto do dia nem no mensal. Antes o agente debitava
# `spot`, a mesma fatia das telas: em produção ela esgotava às 15:15 BRT e o
# ciclo ficava sem cotação até o fechamento. As telas nunca debitam `agente`;
# fatia cheia ainda pode consumir a reserva, como qualquer outra. A fatia não
# cobre sozinha um pregão inteiro (13 tickers × ciclo de 15 min ≈ 364/dia, o
# cache compartilhado absorve parte) — a garantia de cotação até o fechamento
# é o fallback Yahoo em `candle_provider.get_quotes_exclusive`.
_FRACOES = {"spot": 400 / 700, "delta": 150 / 700, "fund": 30 / 700, "agente": 80 / 700}
_SOFT = 0.8


_DB_CONN = None
_DB_ENABLED = False
_estado: dict = {}   # {"dia": "AAAA-MM-DD", "fatias": {nome: gasto}, "total": n}


def configure_db(conn=None, enabled: bool = True) -> None:
    global _DB_CONN, _DB_ENABLED
    _DB_CONN = conn
    _DB_ENABLED = bool(enabled and conn is not None)


def cota_mes() -> int:
    try:
        return max(0, int(os.environ.get("B3_BRAPI_COTA_MES", "15000")))
    except ValueError:
        return 15000


def teto_dia() -> int:
    return cota_mes() // PREGOES_MES


def fatia_limite(fatia: str) -> int:
    f = _FRACOES.get(fatia)
    if f is None:                      # fatia desconhecida = reserva
        return _reserva_limite()
    return int(teto_dia() * f)


def _reserva_limite() -> int:
    return teto_dia() - sum(int(teto_dia() * f) for f in _FRACOES.values())


def _hoje(now: Optional[datetime] = None) -> str:
    return (now or datetime.now(BRT)).strftime("%Y-%m-%d")


# A janela do ORÇAMENTO é mais larga que a de EXECUÇÃO, de propósito: vai até
# fim do call + 15 min para caber a passada de DELTA PÓS-FECHAMENTO, que busca o
# preço de fechamento — gasto legítimo, na única hora em que aquele dado existe.
# Quem executa ordem para no fim do contínuo (`pregao.in_market_hours`).
# 2026-12-12 (quick 261212-men): o fim vem da grade DO DIA (`pregao.apos_fim_call`):
# verão 17:15, inverno 18:15. A constante abaixo é LEGADO de verão — ninguém a lê.
_ORCAMENTO_FIM = 17 * 60 + 15     # 17:15 BRT (legado verão)
DESLOC_ORCAMENTO_FIM_MIN = 15


def em_pregao(now: Optional[datetime] = None) -> bool:
    """Janela de CONSUMO da brapi: dia com pregão (calendário de `pregao.py`,
    2026-08-17) entre a abertura e o fim do call do dia + 15 min (17:15 verão, 18:15 inverno).

    O que mudou: o dia útil agora vem de `pregao.is_trading_day`, então FERIADO
    da B3 deixa de autorizar gasto. O comentário antigo aqui afirmava que
    "feriado sem pregão não gera demanda, o custo de tratá-lo como útil é
    ~zero" — a premissa era falsa, porque o `in_market_hours` de então também
    ignorava feriado e o laço rodava o dia inteiro.

    O FIM da janela (fim do call + 15) NÃO é o mesmo de `in_market_hours`:
    achatar os dois quebra o delta pós-fechamento (guardião
    `test_janela_de_pregao`, que pegou exatamente isso).
    """
    from . import pregao  # import local: sem ciclo (pregao não importa ninguém do app)
    n = now or datetime.now(BRT)
    if not pregao.is_trading_day(n.date()):
        return False
    g = pregao.grade(n.date())
    fim_h, fim_m = pregao.apos_fim_call(n.date(), DESLOC_ORCAMENTO_FIM_MIN)
    minutos = n.hour * 60 + n.minute
    return (g.abertura[0] * 60 + g.abertura[1]) <= minutos <= (fim_h * 60 + fim_m)


# -- persistência -----------------------------------------------------------
def _kv_key(dia: str) -> str:
    return "brapiBudget:" + dia


def _carrega(dia: str) -> None:
    global _estado
    if _estado.get("dia") == dia:
        return
    _estado = {"dia": dia, "fatias": {}, "total": 0}
    if not _DB_ENABLED:
        return
    try:
        row = _DB_CONN.execute("SELECT value FROM kv WHERE key = ?",
                               (_kv_key(dia),)).fetchone()
        if row:
            d = json.loads(row[0])
            _estado["fatias"] = dict(d.get("fatias") or {})
            _estado["total"] = int(d.get("total") or 0)
    except Exception:  # noqa: BLE001 — contador é proteção, nunca derruba
        pass


def _persiste() -> None:
    if not _DB_ENABLED:
        return
    try:
        _DB_CONN.execute(
            "INSERT INTO kv(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (_kv_key(_estado["dia"]),
             json.dumps({"fatias": _estado["fatias"], "total": _estado["total"]})))
        _DB_CONN.commit()
    except Exception:  # noqa: BLE001
        pass


# -- API --------------------------------------------------------------------
def pode_gastar(fatia: str, now: Optional[datetime] = None) -> bool:
    """True se a chamada à brapi está autorizada agora, para esta fatia.

    Checagem PURA: não debita. Continua existindo (em vez de ser absorvida por
    `reservar()`) porque há call site que precisa saber se há cota SEM
    consumi-la — ver a nota em `reservar()`."""
    with BRAPI_BUDGET_LOCK:
        if not em_pregao(now):
            return False
        _carrega(_hoje(now))
        if _estado["total"] >= teto_dia():          # hard stop do dia
            return False
        gasto = _estado["fatias"].get(fatia, 0)
        if gasto < fatia_limite(fatia):
            return True
        # fatia cheia: consome da reserva enquanto houver
        reserva_gasta = _estado["fatias"].get("reserva", 0)
        return reserva_gasta < _reserva_limite()


def debita(fatia: str, n: int = 1, now: Optional[datetime] = None) -> None:
    with BRAPI_BUDGET_LOCK:
        _carrega(_hoje(now))
        gasto = _estado["fatias"].get(fatia, 0)
        alvo = fatia if gasto < fatia_limite(fatia) else "reserva"
        _estado["fatias"][alvo] = _estado["fatias"].get(alvo, 0) + n
        _estado["total"] += n
        _persiste()


def reservar(fatia: str, n: int = 1, now: Optional[datetime] = None) -> bool:
    """A-11: check+debit ATÔMICO — mesma API de `mydata_budget.reservar()`,
    acrescida do nome da fatia (este módulo divide spot/delta/fundamentos; o
    irmão tem uma cota só). Sob a MESMA trava reentrante, reavalia
    `pode_gastar(fatia)` e só debita se ainda houver vaga; NUNCA debita quando
    devolve False. O chamador trata `False` exatamente como já tratava
    `pode_gastar()` = False — mesma mensagem, mesmo caminho de backup.

    NÃO é para todo lugar. `candle_provider._gate()` checa DE PROPÓSITO sem
    debitar, porque o resultado dele é uma decisão de roteamento da cadeia de
    provedores: quando o elo recusado por orçamento é o ÚLTIMO da cadeia, a
    fronteira serve a requisição MESMO ASSIM, sem debitar (proteção de cota
    não pode virar "sem dado" quando não existe alternativa). `reservar()` não
    expressa isso — ou debita, ou recusa. Essa é a mesma razão pela qual o
    WR-01 deixou `_gate()` fora de `mydata_budget.reservar()`, documentada
    lá; aqui vale idêntico. Use `reservar()` onde o par
    `pode_gastar`+`debita` é adjacente e o débito é certo (as duas fatias de
    spot)."""
    with BRAPI_BUDGET_LOCK:
        if not pode_gastar(fatia, now=now):
            return False
        debita(fatia, n=n, now=now)
        return True


def degradado(fatia: str, now: Optional[datetime] = None) -> bool:
    """SOFT STOP: a fatia passou de 80% — quem chama alonga o TTL do cache."""
    _carrega(_hoje(now))
    lim = fatia_limite(fatia)
    return lim > 0 and _estado["fatias"].get(fatia, 0) >= lim * _SOFT


def snapshot(now: Optional[datetime] = None) -> dict:
    """Para /api/status: previsão local + verdade do header, lado a lado."""
    from . import brapi   # import tardio: evita ciclo em boot parcial
    _carrega(_hoje(now))
    return {
        "dia": _estado["dia"],
        "tetoDia": teto_dia(),
        "cotaMes": cota_mes(),
        "total": _estado["total"],
        "fatias": {f: {"gasto": _estado["fatias"].get(f, 0),
                       "limite": fatia_limite(f),
                       "degradado": degradado(f, now)}
                   for f in (*_FRACOES, "reserva")},
        "emPregao": em_pregao(now),
        # o que a PRÓPRIA brapi disse na última resposta (verdade > previsão)
        "headerRateLimit": dict(brapi.LAST_RATELIMIT),
        # controle de utilização: intervalo vigente + o que ele custa no mês
        "spotIntervaloS": spot_intervalo_s(),
        "projecaoMes": projecao(spot_intervalo_s(), _universo_n()),
    }


def reset() -> None:
    """Para testes."""
    global _estado, _spot_intervalo_mem
    _estado = {}
    _spot_intervalo_mem = None


# ---------------------------------------------------------------------------
# Controle de utilização (ADR-008, Fase 6+): intervalo → projeção mensal
# ---------------------------------------------------------------------------
# O parâmetro de operação é o INTERVALO entre atualizações de spot; a projeção
# responde na hora quantas chamadas/mês aquele intervalo custa no PIOR CASO
# (universo inteiro refrescado a cada intervalo, pregão cheio). O consumo real
# tende a ser menor (cache compartilhado + demanda), e as fatias continuam
# sendo o teto duro — a projeção é instrumento de decisão, não de bloqueio.
# Janela de negociação contínua, derivada do calendário (verão 10:00–16:55 =
# 6h55). Era 7,25 h fixas (10:00–17:15) — 1.200 s a mais do que a bolsa negocia.
# NOTA 2026-12-12 (quick 261212-men): a grade é por data. A projeção é PIOR CASO
# (docstring de `projecao`), então usa a MAIOR janela de execução entre as grades
# confirmadas: inverno 10:00–17:55 = 28500 s (era 24900). Subestimar no inverno
# arriscaria estourar a cota de 15 mil/mês. After de verão só conta com
# `B3_AFTER_MARKET` ligado.
def _janela_pregao_s() -> int:
    from . import pregao
    melhor = 0
    for g in (pregao.GRADE_VERAO_EUA, pregao.GRADE_INVERNO_EUA):
        ini = g.abertura[0] * 3600 + g.abertura[1] * 60
        fim_t = g.fechamento
        if g.after is not None and pregao.after_market_ligado():
            fim_t = g.after[1]
        melhor = max(melhor, fim_t[0] * 3600 + fim_t[1] * 60 - ini)
    return melhor


JANELA_PREGAO_S = _janela_pregao_s()
_SPOT_INTERVALO_KV = "brapiSpotIntervaloS"
SPOT_INTERVALO_DEFAULT_S = 300
_spot_intervalo_mem: Optional[int] = None


def spot_intervalo_s() -> int:
    """Intervalo vigente entre atualizações de spot (alimenta o TTL da
    fronteira). Ordem: memória → kv (sobrevive a deploy) → default 300s."""
    global _spot_intervalo_mem
    if _spot_intervalo_mem is not None:
        return _spot_intervalo_mem
    if _DB_ENABLED:
        try:
            row = _DB_CONN.execute("SELECT value FROM kv WHERE key = ?",
                                   (_SPOT_INTERVALO_KV,)).fetchone()
            if row:
                _spot_intervalo_mem = max(30, int(json.loads(row[0])))
                return _spot_intervalo_mem
        except Exception:  # noqa: BLE001
            pass
    _spot_intervalo_mem = SPOT_INTERVALO_DEFAULT_S
    return _spot_intervalo_mem


def set_spot_intervalo(segundos: int) -> int:
    """Aplica um intervalo novo (mínimo 30s). Persiste no kv — sem deploy."""
    global _spot_intervalo_mem
    s = max(30, int(segundos))
    _spot_intervalo_mem = s
    if _DB_ENABLED:
        try:
            _DB_CONN.execute(
                "INSERT INTO kv(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (_SPOT_INTERVALO_KV, json.dumps(s)))
            _DB_CONN.commit()
        except Exception:  # noqa: BLE001
            pass
    return s


def projecao(intervalo_s: int, universo_n: int, cota: Optional[int] = None) -> dict:
    """PURA e determinística: quanto custa/mês um intervalo de spot.

    chamadasMes = spot (universo × janela/intervalo × 21 pregões)
                + delta diário (universo × 21)
                + fundamentos (universo × 21/7 — TTL de 7 dias).
    `intervaloMinimoSeguro` é o menor intervalo cujo total cabe na cota.
    """
    cota = cota if cota is not None else cota_mes()
    intervalo_s = max(1, int(intervalo_s))
    universo_n = max(0, int(universo_n))
    spot_mes = universo_n * (JANELA_PREGAO_S // intervalo_s) * PREGOES_MES
    delta_mes = universo_n * PREGOES_MES
    fund_mes = (universo_n * PREGOES_MES) // 7
    total = spot_mes + delta_mes + fund_mes
    sobra_para_spot = cota - delta_mes - fund_mes
    if universo_n and sobra_para_spot > 0:
        refresh_max_por_ticker = sobra_para_spot / (universo_n * PREGOES_MES)
        minimo = (int(JANELA_PREGAO_S // refresh_max_por_ticker) + 1
                  if refresh_max_por_ticker >= 1 else None)
    else:
        minimo = None
    return {
        "intervaloS": intervalo_s,
        "universoN": universo_n,
        "cotaMes": cota,
        "chamadasMes": total,
        "detalhe": {"spot": spot_mes, "delta": delta_mes, "fundamentos": fund_mes},
        "percentualDaCota": round(total / cota * 100, 1) if cota else None,
        "cabeNaCota": bool(cota and total <= cota),
        "intervaloMinimoSeguro": minimo,
    }


def _universo_n() -> int:
    from . import scanner   # import tardio (sem ciclo no boot)
    try:
        return len(scanner.get_universe())
    except Exception:  # noqa: BLE001
        return 0
