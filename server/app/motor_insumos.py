"""Insumos do app para o motor `boris_engine` (Fase 53, H-03..H-06, D-01, D-08).

Adaptadores finos e inertes: nada em produção chama estas funções ainda (o
executor, as rotas e a sombra entram nos planos seguintes). Em `off` o motor
não roda.

Pureza: usa só o relógio recebido (`agora`), nunca o relógio global; não depende
de `agent`, `main` nem do cache de candles (a vela da véspera chega por parâmetro).
"""
import math
from datetime import date, datetime, time, timezone

from boris_engine import validar_ordem_ao_salvar
from boris_engine.tipos import (BRT, Cotacao, Lado, Ordem, Sessao, TipoOrdem)

from . import frescor, obslog, pregao

_MODOS = ("off", "sombra", "on")
_INVALIDOS_LOGADOS: set = set()   # (valor, dia BRT) — dedupe do log de erro (R-16)
_TOL_FAIXA = 0.01                 # 1 centavo: price vs [low, high]
_TOL_VESPERA = 0.005


def modo() -> str:
    """Válvula D-01: B3_MOTOR_EXECUTOR, lida a CADA chamada (molde de
    `frescor.max_idade_s`). Ausente/vazio = off sem log. Valor fora de
    {off, sombra, on} = off (fail-closed) com UM log de erro por (valor, dia
    BRT) para não inundar o buffer do obslog (R-16). Rollback = trocar a env
    no Railway (o processo reinicia, R-18)."""
    import os
    bruto = os.environ.get("B3_MOTOR_EXECUTOR")
    v = (bruto or "").strip().lower()
    if not v:
        return "off"
    if v in _MODOS:
        return v
    chave = (v, frescor.agora_brt().date())
    if chave not in _INVALIDOS_LOGADOS:
        _INVALIDOS_LOGADOS.add(chave)
        obslog.log("motor", "B3_MOTOR_EXECUTOR com valor inválido; tratado como off",
                   level="error", valor=v)
    return "off"


def _preco_ok(p) -> bool:
    return (isinstance(p, (int, float)) and not isinstance(p, bool)
            and math.isfinite(p) and p > 0)


def _as_of(q: dict):
    ep = frescor.carimbo_epoch(q.get("asOf"))
    if ep is not None:
        return datetime.fromtimestamp(ep, tz=timezone.utc).astimezone(BRT)
    fr = q.get("frescor")
    iso = fr.get("asOf") if isinstance(fr, dict) else None
    if isinstance(iso, str) and iso.strip():
        try:
            dt = datetime.fromisoformat(iso.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return dt.astimezone(BRT) if dt.tzinfo is not None else None
    return None


def cotacao_do_getter(ticker: str, q, agora: datetime, cal, *, vespera=None):
    """Monta `Cotacao` carimbada a partir do dict do getter (D-08), ou None.

    Contrato de chaves com o 53-02: lê SÓ `open`, `low`, `high` (float finito
    > 0 ou None). Nomes crus do payload (prefixo regularMarket) e sinônimos PT-BR não
    são lidos de propósito: o teste fixa isso. Nunca inventa valor:
    - preço inválido -> None (sem cotação);
    - sem carimbo -> as_of None, sessão FECHADO (a R1 enfileira);
    - faixa incoerente (low > high, ou preço fora de [low, high] +- 1 centavo):
      a brapi logo após a abertura pode devolver open/high/low da véspera com
      o carimbo de hoje (D-08 não medido) -> abertura/minima/maxima None e a
      R2 enfileira;
    - `vespera` (vela diária do pregão anterior, lida do cache pelo chamador):
      se o `open` do payload bate com o da véspera (|Δ| <= 0,005) o trio vai
      None, porque a faixa da véspera pode conter o preço de hoje. Filtro
      heurístico, fail-open sem vela em cache; a garantia é a medição D-08
      exigida no critério para `on`. Preço de abertura inventado contra os
      princípios 4 e 5 é pior que enfileirar."""
    if not isinstance(q, dict) or not _preco_ok(q.get("price")):
        return None
    preco = float(q["price"])
    as_of = _as_of(q)
    sessao = cal.sessao_em(as_of) if as_of is not None else Sessao.FECHADO
    agora_brt = agora.astimezone(BRT)
    houve = (as_of is not None and as_of.date() == agora_brt.date()
             and sessao is Sessao.CONTINUO)
    fonte = str(q.get("source") or "").strip() or "desconhecida"
    if q.get("fallback") and fonte != "desconhecida":
        fonte += " (fallback)"

    ab = float(q["open"]) if _preco_ok(q.get("open")) else None
    mn = float(q["low"]) if _preco_ok(q.get("low")) else None
    mx = float(q["high"]) if _preco_ok(q.get("high")) else None
    if mn is not None and mx is not None:
        if mn > mx or not (mn - _TOL_FAIXA <= preco <= mx + _TOL_FAIXA):
            ab = mn = mx = None
    elif mn is not None or mx is not None:
        # meia faixa não prova nada; descarta só os extremos (A1 decide a abertura)
        mn = mx = None
    if (ab is not None and isinstance(vespera, dict) and _preco_ok(vespera.get("open"))
            and abs(ab - float(vespera["open"])) <= _TOL_VESPERA):
        ab = mn = mx = None
    return Cotacao(ticker, preco, as_of, fonte, sessao, houve,
                   abertura=ab, minima=mn, maxima=mx)


def corte_vencimento_do_dia(d: date) -> time:
    """H-06: corte do vencimento = fim do call + 60 min (`pregao`). O default
    time(18, 0) de `decidir` nunca é usado pelo app."""
    h, m = pregao.corte_vencimento(d)
    return time(h, m)


def _brl(x: float) -> str:
    return "R$ " + f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _mensagem_422(marco: str, gatilho: float, cot: Cotacao) -> str:
    quando = (cot.as_of.astimezone(BRT).strftime("%H:%M") if cot.as_of else "horário não informado")
    ref = f"cotação de {_brl(cot.preco)} às {quando}, fonte {cot.fonte}"
    if marco == "stop":
        return (f"Stop de {_brl(gatilho)} acima da cotação atual ({ref}): ele dispararia na "
                "hora. Para sair agora, use a venda a mercado; para proteger, escolha um "
                "stop abaixo da cotação.")
    return (f"Alvo de {_brl(gatilho)} abaixo da cotação atual ({ref}): ele dispararia na "
            "hora. Para sair agora, use a venda a mercado; para buscar mais, escolha um "
            "alvo acima da cotação.")


def validar_ao_salvar(ticker: str, marco: str, gatilho, qtd, q_cache, agora: datetime, cal) -> dict:
    """H-03/H-04: valida stop/alvo de venda contra a cotação do cache ao salvar.

    ok -> {"status": "ok"}; gatilho do lado errado (R4, 422) -> "lado_errado"
    com motivo e sugestão de vender a mercado; sem cotação válida (409 do
    motor, cotação ausente, velha ou preço inválido) -> "nao_validado", NUNCA
    recusa (R-08): a revalidação é obrigatória no ciclo (D-13)."""
    cot = cotacao_do_getter(ticker, q_cache, agora, cal) if q_cache else None
    if cot is None:
        return {"status": "nao_validado", "motivo": "sem_cotacao"}
    try:
        g = float(gatilho)
        n = max(1, int(qtd))
        ordem = Ordem(id=f"validar:{ticker}:{marco}",
                      tipo=TipoOrdem.STOP_LOSS if marco == "stop" else TipoOrdem.ALVO,
                      lado=Lado.VENDA, ticker=ticker, qtd=n, gatilho=g)
    except (TypeError, ValueError):
        return {"status": "nao_validado", "motivo": "ordem_invalida"}
    r = validar_ordem_ao_salvar(ordem, cot, agora, max_idade_s=frescor.max_idade_s(),
                                inicio_continuo=cal.inicio_continuo(agora.astimezone(BRT).date()))
    if r.ok:
        return {"status": "ok"}
    if r.codigo == 422:
        return {"status": "lado_errado", "codigo": 422, "regra": r.regra_id,
                "motivo": r.motivo, "sugestao": r.sugestao,
                "mensagem": _mensagem_422(marco, g, cot)}
    return {"status": "nao_validado", "motivo": r.motivo}
