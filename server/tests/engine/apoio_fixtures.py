"""Loader das fixtures 5m e checador de faixa (D-15), Fase 52.

Não tem prefixo `test_`: não é coletado; importado como
`from tests.engine.apoio_fixtures import ...`.

Convenção Yahoo: `timestamp` = INÍCIO da barra. OHLC arredondado a 0,01; barras
com qualquer OHLC None (pré-abertura sem negócio) são puladas.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from boris_engine import BRT, Candle5m

PASTA = Path(__file__).parent / "fixtures" / "candles5m"


@lru_cache(maxsize=None)
def carregar_candles(ticker: str) -> tuple[Candle5m, ...]:
    dados = json.loads((PASTA / f"{ticker}.json").read_text(encoding="utf-8"))
    r = dados["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    saida = []
    for i, ts in enumerate(r["timestamp"]):
        ohlc = (q["open"][i], q["high"][i], q["low"][i], q["close"][i])
        if any(v is None for v in ohlc):
            continue
        a, h, m, f = (round(v, 2) for v in ohlc)
        saida.append(Candle5m(datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(BRT),
                              a, h, m, f))
    saida.sort(key=lambda c: c.inicio)
    return tuple(saida)


def candle_em(ticker: str, hora: datetime) -> Candle5m | None:
    for c in carregar_candles(ticker):
        if c.inicio <= hora < c.inicio + timedelta(minutes=5):
            return c
    return None


def candles_do_dia(ticker: str, d: date) -> tuple[Candle5m, ...]:
    return tuple(c for c in carregar_candles(ticker) if c.inicio.date() == d)


def primeiro_candle_do_dia(ticker: str, d: date) -> Candle5m | None:
    cs = candles_do_dia(ticker, d)
    return cs[0] if cs else None


def checar_faixa(execucao, ticker: str) -> None:
    """Prova que o preço de execução é negociável: dentro de [mínima, máxima]
    do candle da HORA DE EXECUÇÃO (D-15), para toda regra, inclusive a R2.

    Revisão A10: antes a R2 era comparada com o 1º candle do dia e ignorava
    `hora_execucao`, o que fazia execução horas depois da abertura passar por
    "faixa OK". Como a R2 só executa na janela da abertura (A3), o candle da
    hora de execução é o da própria abertura (T1: 10:12 -> barra 10:10)."""
    hora = execucao.hora_execucao
    c = candle_em(ticker, hora)
    assert c is not None, (
        f"sem candle: não dá para provar a faixa ({ticker} {hora.isoformat()})")
    p = execucao.preco_execucao
    assert c.minima <= p <= c.maxima, (
        f"{ticker} {hora.isoformat()}: preço {p} fora da faixa "
        f"[{c.minima}, {c.maxima}] do candle {c.inicio.isoformat()}")
