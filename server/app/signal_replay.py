"""signal_replay.py — fonte única do replay determinístico do motor de setups.

O que é: replay barra a barra de `detect_setups` + `plano_do_resultado` sobre
candles reais, avaliado por uma barreira tripla (alvo/stop/expira em N barras)
ancorada no GATILHO do plano, nunca no close do dia da análise. Módulo PURO —
sem I/O, sem rede, sem relógio, sem argparse: mesmos candles ⇒ mesmas linhas,
sempre.

De onde veio: promovido de `scripts/backtest_sinal.py` (`sinais_do_ticker`,
`avaliar`, `agregar`) por decisão do ADR-017 (Decisão 2, "Reprodutibilidade")
— duas implementações da mesma barreira produziriam dois números para a mesma
pergunta, o que o ADR proíbe explicitamente. `scripts/backtest_sinal.py`
agora é um wrapper fino sobre este módulo (ver Task 3 do plano 07-01).

Invariante de direção de dependência: `scripts/` importa de `server/app/`,
nunca o contrário — é o que garante que o deploy (que só publica `server/`)
nunca fica sem o código que o harness do ADR-016/017 usa para reproduzir o
número que a produção mostra.

Metodologia (ADR-015): a entrada é ancorada no GATILHO (`plano["entrada"]`),
nunca no close do dia da análise. Plano do tipo "a mercado" abre a barreira no
candle seguinte sem exigir toque — exigir toque jogaria o gap adverso para
fora do denominador, que é o viés otimista que o ADR-015 documenta.
"""
from __future__ import annotations

from . import indicators, regime, setups

JANELA = 252          # candles_mod.resolve_keep("1y") — a janela que o Radar usa
HORIZONTE = 10         # analysis_outcomes.HORIZON_PREGOES (default do produto)


# --------------------------------------------------------------------------- #
# 1) Replay do motor
# --------------------------------------------------------------------------- #

def _summary_em(ind: dict, closes: list, t: int) -> dict:
    """Mini-summary no dia t. Os indicadores são causais e alinhados ao array de
    candles, então o valor no índice t é exatamente o que a produção teria
    calculado naquele dia — não há vazamento de futuro."""
    def v(nome):
        arr = ind.get(nome) or []
        return arr[t] if t < len(arr) else None
    return {"close": closes[t], "sma200": v("sma200"), "sma50": v("sma50"),
            "adx14": v("adx14"), "diPlus": v("diPlus"), "diMinus": v("diMinus")}


def sinais_do_ticker(ticker: str, cs: list, dias: int,
                     horizonte: int = HORIZONTE, janela: int = JANELA) -> list:
    """Roda o motor barra a barra e devolve os planos acionáveis (COMPRAR/VENDER)."""
    cs = indicators.sanitize_candles(cs or [])
    if len(cs) < janela + horizonte + 10:
        return []
    full = indicators.compute(cs)
    ind, closes = full["indicators"], [c["close"] for c in cs]

    # Só avalia barras que têm janela cheia atrás E horizonte cheio à frente.
    t0 = max(janela, len(cs) - horizonte - dias)
    t1 = len(cs) - horizonte - 1

    out = []
    for t in range(t0, t1 + 1):
        ini = max(0, t + 1 - janela)
        bloco = cs[ini:t + 1]
        ind_slice = {k: arr[ini:t + 1] for k, arr in ind.items()}
        sres = setups.detect_setups(bloco, ind_slice)
        plano = setups.plano_do_resultado(sres, close=cs[t]["close"])
        if plano.get("decisao") not in (setups.DECISAO_COMPRAR, setups.DECISAO_VENDER):
            continue
        entrada, stop = plano.get("entrada"), plano.get("stop")
        if entrada is None or stop is None or entrada == stop:
            continue
        reg = regime.classificar({"close": cs[t]["close"],
                                  "summary": _summary_em(ind, closes, t),
                                  "candlesAvailable": t + 1})
        # A confluência que importa é a do setup QUE VIROU PLANO — não a global
        # de `sres["confluencia"]` (que é a do melhor setup, podendo ser um
        # neutro ou do lado oposto ao plano, ver plano_do_resultado).
        nome = plano.get("setup")
        conf = next((s.get("confluencia") for s in (sres.get("setups") or [])
                     if s.get("nome") == nome), sres.get("confluencia"))
        out.append({
            "ticker": ticker, "data": cs[t]["date"], "t": t,
            "setup": nome, "lado": plano.get("lado"),
            "confluencia": conf,
            "tipo": plano.get("tipo"), "entrada": entrada, "stop": stop,
            "alvo1": plano.get("alvo1"), "alvo2": plano.get("alvo2"),
            "rr2": plano.get("rr2"), "regime": reg.get("regime"),
        })
    return out


# --------------------------------------------------------------------------- #
# 2) Avaliação forward (barreira tripla ancorada no gatilho — ADR-015)
# --------------------------------------------------------------------------- #

def avaliar(sinal: dict, cs: list, alvo_campo: str = "alvo1", horizonte: int = HORIZONTE) -> dict:
    """Desfecho das próximas `horizonte` barras. `resultado` ∈
    {alvo, stop, sem_gatilho, expirou}. `r` é o múltiplo do risco do PLANO.
    `dataResolucao` é o campo `date` do candle em que a barreira fechou
    (alvo/stop), o último candle do horizonte se expirou, ou None quando não
    houve gatilho ou o desfecho não pôde ser avaliado — o ledger (Plano 02)
    grava esse valor; sem ele o registro afirmaria um desfecho sem saber
    quando ele ocorreu (T-07-02)."""
    alvo = sinal.get(alvo_campo)
    if alvo is None:
        return {"resultado": None, "r": None, "dataResolucao": None}
    entrada, stop = sinal["entrada"], sinal["stop"]
    compra = sinal["lado"] == "alta"
    risco = abs(entrada - stop)
    if risco <= 0:
        return {"resultado": None, "r": None, "dataResolucao": None}

    janela = cs[sinal["t"] + 1: sinal["t"] + 1 + horizonte]
    if len(janela) < horizonte:
        return {"resultado": None, "r": None, "dataResolucao": None}

    # Entrada a mercado: o gatilho já rompeu, a entrada é imediata — a barreira
    # abre na primeira barra, sem exigir toque (ADR-015 / ADR15-02).
    a_mercado = str(sinal.get("tipo") or "").startswith("a mercado")
    if a_mercado:
        i0 = 0
    else:
        i0 = None
        for i, c in enumerate(janela):
            hi, lo = c.get("high"), c.get("low")
            if hi is None or lo is None:
                continue
            if (compra and hi >= entrada) or (not compra and lo <= entrada):
                i0 = i
                break
        if i0 is None:
            return {"resultado": "sem_gatilho", "r": None, "dataResolucao": None}

    for c in janela[i0:]:
        hi, lo = c.get("high"), c.get("low")
        if hi is None or lo is None:
            continue
        # Empate intrabar resolve a favor do stop (cenário conservador — mesma
        # convenção de analysis_outcomes._avaliar_entry e agent.py).
        bateu_stop = lo <= stop if compra else hi >= stop
        bateu_alvo = hi >= alvo if compra else lo <= alvo
        if bateu_stop:
            return {"resultado": "stop", "r": -1.0, "dataResolucao": c.get("date")}
        if bateu_alvo:
            return {"resultado": "alvo", "r": round(abs(alvo - entrada) / risco, 3),
                    "dataResolucao": c.get("date")}

    fim = janela[-1].get("close")
    if fim is None:
        return {"resultado": None, "r": None, "dataResolucao": None}
    ganho = (fim - entrada) if compra else (entrada - fim)
    return {"resultado": "expirou", "r": round(ganho / risco, 3),
            "dataResolucao": janela[-1]["date"]}


# --------------------------------------------------------------------------- #
# 3) Estatística
# --------------------------------------------------------------------------- #

def agregar(linhas: list) -> dict:
    """Expectância em R e taxa de acerto. `sem_gatilho` fica FORA do
    denominador: o trade não existiu, contá-lo como perda inflaria a taxa de
    stop pelo mesmo viés que o ADR-015 corrige."""
    resolvidos = [l for l in linhas if l["resultado"] in ("alvo", "stop", "expirou")]
    n = len(resolvidos)
    if not n:
        return {"n": 0, "naoAcionados": sum(1 for l in linhas if l["resultado"] == "sem_gatilho")}
    rs = [l["r"] for l in resolvidos]
    ganhos = [r for r in rs if r > 0]
    perdas = [-r for r in rs if r < 0]
    return {
        "n": n,
        "naoAcionados": sum(1 for l in linhas if l["resultado"] == "sem_gatilho"),
        "acerto": round(100.0 * len(ganhos) / n, 1),
        "expectanciaR": round(sum(rs) / n, 3),
        "somaR": round(sum(rs), 1),
        "profitFactor": (round(sum(ganhos) / sum(perdas), 2) if perdas else None),
        "stops": sum(1 for l in resolvidos if l["resultado"] == "stop"),
        "alvos": sum(1 for l in resolvidos if l["resultado"] == "alvo"),
        "expirou": sum(1 for l in resolvidos if l["resultado"] == "expirou"),
    }


# --------------------------------------------------------------------------- #
# 4) Conveniência — ponto de entrada único para bootstrap e hook diário
# --------------------------------------------------------------------------- #

def replay(ticker: str, cs: list, dias: int, horizonte: int = HORIZONTE,
           janela: int = JANELA, alvo_campo: str = "alvo1") -> list:
    """`sinais_do_ticker` + `avaliar`, uma linha por sinal AVALIÁVEL
    (`{**sinal, **resultado_da_avaliacao}`). Descarta os sinais que `avaliar`
    devolve com `resultado is None` (sem horizonte cheio ainda) — é o ponto
    de entrada único que o bootstrap (Plano 03) e o hook diário (Plano 04)
    consomem: "sinais deste ticker, já resolvidos"."""
    sinais = sinais_do_ticker(ticker, cs, dias, horizonte, janela)
    cs_ok = indicators.sanitize_candles(cs or [])
    out = []
    for s in sinais:
        r = avaliar(s, cs_ok, alvo_campo, horizonte)
        if r["resultado"] is None:
            continue
        out.append({**s, **r})
    return out


# --------------------------------------------------------------------------- #
# 5) Execução simulada — harness reconciliado (2026-12-11, ADR-016 Adendo 8)
# --------------------------------------------------------------------------- #
#
# `avaliar` acima responde "o PLANO bateu alvo ou stop?" com fill no gatilho e
# sem custo — é a medida do Estudo e o que o `signal_ledger` grava (intocada).
# O bloco abaixo responde outra pergunta: "quanto a EXECUÇÃO rende?", com a
# mecânica de execução como parâmetro explícito. Veio da reconciliação de
# 2026-12-11 entre `backtest_operador.py` e o harness do pesquisador, que
# discordavam de sinal por dois vieses:
#
#   1. fill no gatilho: rompimento com gap acima do gatilho pagava o gatilho, e
#      saída com gap abaixo do stop recebia o stop — o otimismo do ADR-015;
#   2. antecipação do trailing: o nível novo, calculado com o CLOSE da barra,
#      era testado contra a MÍNIMA da mesma barra. A mínima pode ter acontecido
#      antes do close; o Operador real (`agent.py`, ciclo intraday) só conhece o
#      nível depois do preço que o gerou.
#
# Fonte única (ADR-017): A10 com fill "gatilho"/"nivel" e custo 0 devolve o
# mesmo R que `avaliar(alvo1, horizonte=10)` — guardado por teste de
# equivalência. Só o lado comprado: o Operador não abre posição vendida.

TETO_EXECUCAO = 60            # barras; o Operador não tem prazo fixo
BRACOS_EXECUCAO = ("A10", "A60", "F2", "B", "C", "D14")
FILLS_ENTRADA = ("gatilho", "real")
FILLS_SAIDA = ("nivel", "real")
TRAILS = ("mesma", "seguinte", "maxima")

# Espelhos de agent.py — paridade travada por teste (signal_replay não importa
# agent: módulo puro, e a direção de dependência é scripts → server/app).
ATR_MULT_TRAILING = 2.0       # agent.ATR_MULT_DEFAULT
GESTAO_BREAKEVEN_R = 1.0      # agent.GESTAO_BREAKEVEN_R (Fase 50 D-14)
ALVO_ATR_MULT = 1.5           # agent.ALVO_ATR_MULT
MAX_ALVO_EXTENSOES = 2        # agent.MAX_ALVO_EXTENSOES
RR_MINIMO = 1.5               # agent.RR_MINIMO (skill_ref.RR_MIN)


def nivel_gestao_d14(avg: float, stop_inicial: float, price: float, atr):
    """Espelho PURO de `agent.nivel_gestao` (gestão padrão D-14, ligada):
    R = avg − stopInicial; R > 0: antes de avg + 1R não age, depois
    max(avg, price − 2×ATR) (sem ATR, só o breakeven); R ≤ 0: só o trailing.
    Devolve o nível BRUTO (antes da monotonicidade) ou None."""
    r = avg - stop_inicial
    atr = atr if isinstance(atr, (int, float)) and atr > 0 else None
    trailing = round(price - ATR_MULT_TRAILING * atr, 2) if atr else None
    if r > 0:
        if price < avg + GESTAO_BREAKEVEN_R * r:
            return None
        if trailing is not None and trailing > avg:
            return trailing
        return round(avg, 2)
    return trailing


def simular_execucao(sinal: dict, cs: list, atr: list, braco: str,
                     fill_ent: str = "real", fill_sai: str = "real",
                     trail: str = "maxima", teto: int = TETO_EXECUCAO):
    """Uma operação COMPRADA sob a mecânica escolhida. PURA.

    Braços: A10/A60 stop + alvo1 (1R) em 10/60 barras; F2 stop + alvo2 (alvo
    do motor) em 60; B trailing 2×ATR sem alvo; C trailing + alvo dinâmico
    (até 2 extensões de 1,5×ATR com R:R ≥ 1,5); D14 o default real do Operador
    — alvo do motor fixo + `nivel_gestao_d14` com PM = fill executado.

    `fill_ent`: "gatilho" paga o gatilho; "real" paga a abertura da 1ª barra
    no plano "a mercado" e a abertura quando ela já abre acima do gatilho.
    `fill_sai`: "nivel" sai no stop/alvo; "real" sai na abertura quando ela
    já abriu além do nível (gap).
    `trail`: "mesma" deixa o nível novo agir na mínima da barra que o gerou
    (o viés de antecipação, mantido só para medir o viés); "seguinte" calcula
    no close e vale da barra seguinte; "maxima" calcula na máxima e vale da
    barra seguinte (o Operador vê o preço ao longo do pregão; é o nível mais
    apertado que ele poderia ter armado).

    Todos os braços usam a MESMA amostra: exige `teto` barras à frente.
    Devolve None (sem trade / sem amostra) ou
    {"px", "fill", "risco", "motivo", "barra"} — `barra` é o índice absoluto
    em `cs` da barra de saída; `risco` é o do PLANO (entrada − stop)."""
    if braco not in BRACOS_EXECUCAO or fill_ent not in FILLS_ENTRADA \
            or fill_sai not in FILLS_SAIDA or trail not in TRAILS:
        raise ValueError(f"parâmetro inválido: {braco}/{fill_ent}/{fill_sai}/{trail}")
    if sinal.get("lado") != "alta":
        return None
    t = sinal["t"]
    ent, stop0 = sinal["entrada"], sinal["stop"]
    alvo = sinal.get("alvo2") if braco in ("F2", "D14") else sinal.get("alvo1")
    if braco == "B":
        alvo = None
    risco = ent - stop0
    if risco <= 0 or (braco != "B" and alvo is None):
        return None
    jan = cs[t + 1: t + 1 + teto]
    if len(jan) < teto:
        return None
    jan = jan[:10] if braco == "A10" else jan

    a_mercado = str(sinal.get("tipo") or "").startswith("a mercado")
    if a_mercado:
        i0 = 0
    else:
        i0 = next((i for i, c in enumerate(jan) if c["high"] >= ent), None)
        if i0 is None:
            return None
    fill = ent
    if fill_ent == "real":
        o = jan[i0].get("open")
        if o and (a_mercado or o > ent):
            fill = o
    pm, stop, ext, pendente = fill, stop0, 0, None

    def novo_nivel(c, a):
        base = c["high"] if trail == "maxima" else c["close"]
        if braco in ("B", "C"):
            return (base - ATR_MULT_TRAILING * a) if a else None
        if braco == "D14":
            return nivel_gestao_d14(pm, stop0, base, a)
        return None

    def motivo():
        if stop == stop0:
            return "stop_inicial"
        return "breakeven" if abs(stop - pm) < 1e-9 else "trailing"

    for k in range(i0, len(jan)):
        c = jan[k]
        hi, lo, op = c["high"], c["low"], c.get("open")
        a = atr[t + 1 + k] if t + 1 + k < len(atr) else None
        if trail != "mesma" and pendente is not None and pendente > stop:
            stop = pendente                      # nível da barra anterior
        nv = novo_nivel(c, a)
        if trail == "mesma" and nv is not None and nv > stop:
            stop = nv                            # antecipação (só para medir o viés)
        if lo <= stop:                           # empate intrabar → stop
            px = op if (fill_sai == "real" and op is not None and op < stop) else stop
            return {"px": px, "fill": fill, "risco": risco, "motivo": motivo(), "barra": t + 1 + k}
        if alvo is not None and hi >= alvo:
            px = op if (fill_sai == "real" and op is not None and op > alvo) else alvo
            if braco == "C" and ext < MAX_ALVO_EXTENSOES and a:
                na = alvo + ALVO_ATR_MULT * a
                if ent > stop and (na - ent) / (ent - stop) >= RR_MINIMO:
                    alvo, ext = na, ext + 1
                    if trail != "mesma":
                        pendente = nv
                    continue
            return {"px": px, "fill": fill, "risco": risco, "motivo": "alvo", "barra": t + 1 + k}
        if trail != "mesma":
            pendente = nv
    return {"px": jan[-1]["close"], "fill": fill, "risco": risco, "motivo": "tempo",
            "barra": t + len(jan)}


def r_da_execucao(ex: dict, custo: float = 0.0) -> float:
    """R-múltiplo do RISCO DO PLANO, líquido de custo. `custo` é a fração
    ida+volta do notional (0,002 = 0,2%), convertida em R por fill/risco."""
    return (ex["px"] - ex["fill"]) / ex["risco"] - custo * ex["fill"] / ex["risco"]


def metricas_execucao(rs: list) -> dict:
    """Expectância, t de Student, acerto, profit factor, ganho/perda médios."""
    n = len(rs)
    if n < 2:
        return {"n": n}
    m = sum(rs) / n
    sd = (sum((x - m) ** 2 for x in rs) / (n - 1)) ** 0.5
    g = [x for x in rs if x > 0]
    p = [-x for x in rs if x < 0]
    return {"n": n, "expR": m, "t": (m / (sd / n ** 0.5)) if sd else 0.0,
            "acerto": 100.0 * len(g) / n,
            "pf": (sum(g) / sum(p)) if p else None,
            "ganhoMedio": (sum(g) / len(g)) if g else 0.0,
            "perdaMedia": (-sum(p) / len(p)) if p else 0.0}
