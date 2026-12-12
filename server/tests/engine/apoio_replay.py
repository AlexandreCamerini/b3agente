"""Cenários e replay do motor sobre os candles 5m (T7, Fase 52, plano 05).

Não tem prefixo `test_`: não é coletado. Sem Nautilus: roda nas duas venvs.
O oráculo (oraculo_t7.py) consome os mesmos `Cenario`.

Filtro IDÊNTICO ao do oráculo: OHLC sem None e volume > 0, OHLC a 0,01.
Convenção Yahoo: `timestamp` = INÍCIO da barra. A ordem O -> H -> L -> C dentro
da barra é SUPOSIÇÃO (o candle não diz qual extremo veio primeiro).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

from boris_engine import (
    BRT, Acao, CalendarioB3, Cotacao, EstadoMotor, Lado, Ordem, Sessao, TipoOrdem,
)
from boris_engine.decidir import decidir
from tests.engine.apoio_fixtures import PASTA

TICKERS = ("RENT3", "VIVT3", "WEGE3", "MGLU3")
PRIMEIRO_DIA = date(2026, 12, 1)
ULTIMO_DIA = date(2026, 12, 11)
CAL = CalendarioB3()
# instantes dos 4 ticks dentro da barra de 5 min: O, H, L, C
_OFFSETS = (timedelta(0), timedelta(minutes=1), timedelta(minutes=2),
            timedelta(minutes=4, seconds=59))


@dataclass(frozen=True)
class Barra:
    inicio: datetime  # BRT, INÍCIO da barra
    abertura: float
    maxima: float
    minima: float
    fechamento: float
    volume: int


@dataclass(frozen=True)
class Cenario:
    ticker: str
    dia: date
    tipo: str  # "toque" | "gap"
    gatilho: float
    fechamento_anterior: float
    barras_anteriores: tuple[Barra, ...]  # últimas barras do pregão anterior
    barras: tuple[Barra, ...]  # barras do pregão D


@lru_cache(maxsize=None)
def barras_filtradas(ticker: str) -> tuple[Barra, ...]:
    d = json.loads((PASTA / f"{ticker}.json").read_text(encoding="utf-8"))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    saida = []
    for i, ts in enumerate(d["timestamp"]):
        ohlc = (q["open"][i], q["high"][i], q["low"][i], q["close"][i])
        vol = q["volume"][i]
        if any(v is None for v in ohlc) or not vol or vol <= 0:
            continue
        a, h, m, f = (round(v, 2) for v in ohlc)
        saida.append(Barra(datetime.fromtimestamp(ts, tz=timezone.utc).astimezone(BRT),
                           a, h, m, f, int(vol)))
    saida.sort(key=lambda b: b.inicio)
    return tuple(saida)


def _por_dia(ticker: str) -> dict[date, tuple[Barra, ...]]:
    dias: dict[date, list[Barra]] = {}
    for b in barras_filtradas(ticker):
        dias.setdefault(b.inicio.date(), []).append(b)
    return {d: tuple(v) for d, v in dias.items()}


def cenarios(ticker: str) -> list[Cenario]:
    dias = _por_dia(ticker)
    ordem = sorted(dias)
    saida: list[Cenario] = []
    for k in range(1, len(ordem)):
        d, ant = ordem[k], ordem[k - 1]
        if not (PRIMEIRO_DIA <= d <= ULTIMO_DIA):
            continue
        fech = dias[ant][-1].fechamento
        base = dict(ticker=ticker, dia=d, fechamento_anterior=fech,
                    barras_anteriores=dias[ant][-2:], barras=dias[d])
        saida.append(Cenario(tipo="toque", gatilho=round(fech * 0.99, 2), **base))
        abertura = dias[d][0].abertura
        if round(abertura + 0.05, 2) < fech:
            saida.append(Cenario(tipo="gap", gatilho=round(abertura + 0.05, 2), **base))
    return saida


def replay_motor_detalhe(c: Cenario) -> tuple[int, float, str] | None:
    """Alimenta `decidir` tick a tick; devolve (índice da barra no dia, preço de
    execução, regra_id) da primeira EXECUTAR, ou None."""
    ultima = c.barras_anteriores[-1]
    ordem = Ordem(id=f"T7-{c.ticker}-{c.dia.isoformat()}-{c.tipo}",
                  tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker=c.ticker, qtd=100,
                  gatilho=c.gatilho, criada_em=ultima.inicio + timedelta(minutes=5))
    abertura_dia = c.barras[0].abertura
    ultimo_tick = None
    mn = mx = None  # faixa do dia até o tick (prova da abertura, A1)
    for i, b in enumerate(c.barras):
        for off, preco in zip(_OFFSETS, (b.abertura, b.maxima, b.minima, b.fechamento)):
            t = b.inicio + off
            mn = preco if mn is None else min(mn, preco)
            mx = preco if mx is None else max(mx, preco)
            cot = Cotacao(ticker=c.ticker, preco=preco, as_of=t, fonte="yahoo",
                          sessao=Sessao.CONTINUO, houve_negocio_no_dia=True,
                          abertura=abertura_dia, minima=mn, maxima=mx)
            est = EstadoMotor(ordens=(ordem,), ultimo_tick_em=ultimo_tick)
            for dec in decidir(est, {c.ticker: cot}, t, CAL):
                if dec.acao is Acao.EXECUTAR and dec.execucao is not None:
                    return i, dec.execucao.preco_execucao, dec.regra_id
            ultimo_tick = t
    return None


def replay_motor(c: Cenario) -> tuple[int, float] | None:
    r = replay_motor_detalhe(c)
    return None if r is None else (r[0], r[1])
