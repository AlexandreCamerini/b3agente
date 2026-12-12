"""Oráculo T7: NautilusTrader (BacktestEngine) contra o motor, mesmos candles 5m.

Só roda na venv lateral (nautilus_trader é LGPL e fica fora de requirements).
Não tem prefixo `test_`: não é coletado. Portado de oraculo_stop.py (viabilidade
de 52-RESEARCH-VENV §4): conta CASH, NETTING, `bar_execution=True`, `Equity`
fictício `<TICKER>.BVMF` em BRL, lote 100, tick 0,01.

Caveats: ordem intrabarra O->H->L->C é suposição; vale só para stop isolado;
o Nautilus não conhece o calendário B3; comparação por índice de barra.
"""
from __future__ import annotations

import warnings

warnings.filterwarnings("ignore")  # Pandas4Warning inócuo

from bisect import bisect_right  # noqa: E402

from nautilus_trader.backtest.engine import BacktestEngine, BacktestEngineConfig  # noqa: E402
from nautilus_trader.config import LoggingConfig, StrategyConfig  # noqa: E402
from nautilus_trader.model.data import Bar, BarType  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide, TimeInForce, TriggerType  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId, Symbol, TraderId, Venue  # noqa: E402
from nautilus_trader.model.instruments import Equity  # noqa: E402
from nautilus_trader.model.objects import Currency, Money, Price, Quantity  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

from tests.engine.apoio_replay import TICKERS, Cenario, cenarios, replay_motor_detalhe  # noqa: E402

TOL = 0.01


def _bar(bt: BarType, b) -> Bar:
    ns = int(b.inicio.timestamp() * 1e9)
    return Bar(bt, Price(b.abertura, 2), Price(b.maxima, 2), Price(b.minima, 2),
               Price(b.fechamento, 2), Quantity.from_int(b.volume), ns, ns)


def replay_nautilus(c: Cenario) -> tuple[int, float] | None:
    brl = Currency.from_str("BRL")
    venue = Venue("BVMF")
    iid = InstrumentId(Symbol(c.ticker), venue)
    inst = Equity(instrument_id=iid, raw_symbol=Symbol(c.ticker), currency=brl,
                  price_precision=2, price_increment=Price.from_str("0.01"),
                  lot_size=Quantity.from_int(100), ts_event=0, ts_init=0)
    bt = BarType.from_str(f"{c.ticker}.BVMF-5-MINUTE-LAST-EXTERNAL")
    ant = [_bar(bt, b) for b in c.barras_anteriores]
    dia = [_bar(bt, b) for b in c.barras]
    gatilho = c.gatilho
    n_ant = len(ant)

    class S(Strategy):
        def __init__(self):
            super().__init__(StrategyConfig(strategy_id="S-001"))
            self.n = 0

        def on_start(self):
            self.subscribe_bars(bt)

        def on_bar(self, bar):
            self.n += 1
            if self.n == 1:  # entrada comprada a mercado
                self.submit_order(self.order_factory.market(iid, OrderSide.BUY, Quantity.from_int(100)))
            if self.n == n_ant:  # stop armado ao fechar o pregão anterior, antes da 1ª barra de D
                self.submit_order(self.order_factory.stop_market(
                    iid, OrderSide.SELL, Quantity.from_int(100), Price(gatilho, 2),
                    trigger_type=TriggerType.LAST_PRICE, time_in_force=TimeInForce.GTC))

    eng = BacktestEngine(BacktestEngineConfig(trader_id=TraderId("T-001"),
                                              logging=LoggingConfig(log_level="ERROR")))
    try:
        eng.add_venue(venue=venue, oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                      base_currency=brl, starting_balances=[Money(1_000_000, brl)],
                      bar_execution=True)
        eng.add_instrument(inst)
        eng.add_data(ant + dia)
        eng.add_strategy(S())
        eng.run()
        fills = eng.trader.generate_order_fills_report()
        if not len(fills):
            return None
        venda = fills[fills["side"].astype(str).str.upper().str.contains("SELL")]
        if not len(venda):
            return None
        linha = venda.iloc[0]
        ts_fill = int(linha["ts_last"].value) if hasattr(linha["ts_last"], "value") else int(linha["ts_last"])
        inicios = [int(b.inicio.timestamp() * 1e9) for b in c.barras]
        idx = bisect_right(inicios, ts_fill) - 1
        if idx < 0:
            return None
        return idx, round(float(linha["avg_px"]), 2)
    finally:
        eng.dispose()


def _justificar(c: Cenario, motor, oraculo) -> str:
    if motor is None and oraculo is None:
        return "nenhum dispara"
    if motor is None or oraculo is None or motor[0] != oraculo[0]:
        return ""  # sem justificativa: o teste exige que não ocorra
    dif = round(motor[1] - oraculo[1], 2)
    if abs(dif) <= TOL:
        return "coincide (<= 1 tick)"
    if c.tipo == "toque" and dif < 0:
        return ("Nautilus preenche no gatilho (book L1 sobre a perna da barra); o motor vê o "
                "ÚLTIMO negócio e executa a min(gatilho, último) = mínima (D-04)")
    return ""


def comparar_todos() -> list[dict]:
    saida = []
    for t in TICKERS:
        for c in cenarios(t):
            m = replay_motor_detalhe(c)
            motor = None if m is None else (m[0], m[1])
            o = replay_nautilus(c)
            dif = None if motor is None or o is None else round(motor[1] - o[1], 2)
            saida.append(dict(ticker=t, dia=c.dia, tipo=c.tipo, gatilho=c.gatilho,
                              regra_motor=None if m is None else m[2], motor=motor,
                              oraculo=o, diferenca=dif, justificativa=_justificar(c, motor, o)))
    return saida


if __name__ == "__main__":
    print("| ticker | dia | tipo | gatilho | motor (barra, preço, regra) | nautilus (barra, preço) | dif | justificativa |")
    print("|---|---|---|---|---|---|---|---|")
    for r in comparar_todos():
        mm = "-" if r["motor"] is None else f"{r['motor'][0]}, {r['motor'][1]:.2f}, {r['regra_motor']}"
        oo = "-" if r["oraculo"] is None else f"{r['oraculo'][0]}, {r['oraculo'][1]:.2f}"
        dd = "-" if r["diferenca"] is None else f"{r['diferenca']:+.2f}"
        print(f"| {r['ticker']} | {r['dia']} | {r['tipo']} | {r['gatilho']:.2f} | {mm} | {oo} | {dd} | {r['justificativa']} |")
