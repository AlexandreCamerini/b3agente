#!/usr/bin/env python3
"""backtest_reconciliado.py — a medição oficial da EXECUÇÃO (ADR-016 Adendo 8).

Mesmos sinais de `backtest_sinal.py` (lado alta), seis braços de saída e a
mecânica de execução como parâmetro explícito. A simulação NÃO vive aqui: é
`server/app/signal_replay.simular_execucao` (fonte única, ADR-017). Este script
só carrega dados, agrega e imprime.

Uso:
    # 1) gerar os sinais (15 anos, universo completo, cache Yahoo em .cache-backtest/)
    python3 scripts/backtest_sinal.py --anos 15 --rng 15y --saida /tmp/linhas-15y.json
    # 2) medir
    python3 scripts/backtest_reconciliado.py /tmp/linhas-15y.json --rng 15y \
        --fill-ent real --fill-sai real --trail maxima --custo 0.002 --detalhe
    python3 scripts/backtest_reconciliado.py /tmp/linhas-15y.json --rng 15y --grade
    python3 scripts/backtest_reconciliado.py /tmp/linhas-15y.json --rng 15y --pareado --custo 0.002
    # sem rede: a fixture congelada do guardião (sinais + séries de 2026-12-11)
    python3 scripts/backtest_reconciliado.py --fixture --custo 0.002 --detalhe
    # congelar uma fixture nova a partir de sinais + cache
    python3 scripts/backtest_reconciliado.py /tmp/linhas-15y.json --rng 15y --gerar-fixture DIR

Parâmetros (ver signal_replay.simular_execucao):
  --fill-ent gatilho|real   --fill-sai nivel|real   --trail mesma|seguinte|maxima
  --custo  fração ida+volta do notional, descontada em R (custo × fill / risco)

O default de produção (D-14) é medido com `real/real`, `maxima`, `--custo 0.002`.
`mesma` existe só para medir o viés de antecipação — não é mecânica possível.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from collections import defaultdict

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "server"))
from app import indicators, signal_replay as sr  # noqa: E402
from app.scanner import DEFAULT_UNIVERSE  # noqa: E402

CACHE_DIR = os.path.join(AQUI, "..", ".cache-backtest")
FIXTURE_DIR = os.path.join(AQUI, "fixtures", "reconciliacao-15y")
CAMPOS_SINAL = ("ticker", "data", "t", "setup", "lado", "tipo", "entrada", "stop", "alvo1", "alvo2")


# --------------------------------------------------------------------------- #
# Dados
# --------------------------------------------------------------------------- #

def _serie(cs: list):
    cs = indicators.sanitize_candles(cs)
    return cs, indicators.compute(cs)["indicators"].get("atr14") or []


def carregar_cache(rng: str, tickers, cache_dir: str = CACHE_DIR) -> dict:
    out = {}
    for tk in tickers:
        for nome in (f"{tk}-{rng}-1d.json", f"{tk}-{rng}.json"):
            p = os.path.join(cache_dir, nome)
            if os.path.exists(p):
                with open(p) as f:
                    out[tk] = _serie(json.load(f))
                break
    return out


def carregar_fixture(diretorio: str = FIXTURE_DIR):
    """(sinais, dados) da fixture congelada. Falha alto se ela não existir —
    o guardião não pode virar skip silencioso."""
    with gzip.open(os.path.join(diretorio, "sinais.json.gz"), "rt") as f:
        sj = json.load(f)
    with gzip.open(os.path.join(diretorio, "candles.json.gz"), "rt") as f:
        cj = json.load(f)
    sinais = [dict(zip(sj["campos"], linha)) for linha in sj["linhas"]]
    dados = {tk: _serie([{"date": d, "open": o, "high": h, "low": lo, "close": c, "volume": 0}
                         for d, o, h, lo, c in rows])
             for tk, rows in cj["series"].items()}
    return sinais, dados


def gerar_fixture(sinais: list, dados: dict, diretorio: str, origem: str) -> None:
    os.makedirs(diretorio, exist_ok=True)
    tks = sorted({s["ticker"] for s in sinais} & set(dados))
    linhas = [[s.get(k) for k in CAMPOS_SINAL] for s in sinais if s["ticker"] in tks]
    with gzip.open(os.path.join(diretorio, "sinais.json.gz"), "wt", compresslevel=9) as f:
        json.dump({"origem": origem, "campos": list(CAMPOS_SINAL), "linhas": linhas}, f,
                  separators=(",", ":"))
    series = {tk: [[c["date"], c["open"], c["high"], c["low"], c["close"]] for c in dados[tk][0]]
              for tk in tks}
    with gzip.open(os.path.join(diretorio, "candles.json.gz"), "wt", compresslevel=9) as f:
        json.dump({"origem": origem, "series": series}, f, separators=(",", ":"))
    print(f"fixture: {len(linhas)} sinais · {len(tks)} tickers → {diretorio}")


# --------------------------------------------------------------------------- #
# Medição
# --------------------------------------------------------------------------- #

def rodar(sinais, dados, fill_ent, fill_sai, trail, custo, bracos=sr.BRACOS_EXECUCAO):
    """{braço: [R]} e detalhe por motivo/ano/setup. Pura sobre (sinais, dados)."""
    res = {b: [] for b in bracos}
    det = {b: defaultdict(list) for b in bracos}
    for s in sinais:
        if s.get("lado") != "alta" or s["ticker"] not in dados:
            continue
        cs, atr = dados[s["ticker"]]
        for b in bracos:
            ex = sr.simular_execucao(s, cs, atr, b, fill_ent, fill_sai, trail)
            if ex is None:
                continue
            r = sr.r_da_execucao(ex, custo)
            res[b].append(r)
            det[b]["mot:" + ex["motivo"]].append(r)
            det[b]["ano:" + str(s["data"])[:4]].append(r)
            det[b]["set:" + str(s["setup"])].append(r)
    return res, det


def pareado_buy_and_hold(sinais, dados, braco, fill_ent, fill_sai, trail, custo):
    """Mesma definição do `backtest_comprado.py` (ADR-016 Adendo 2): para cada
    operação, o retorno % da execução contra comprar o MESMO papel no
    fechamento do dia do sinal e segurar até o fim da MESMA janela (10 barras
    no A10, `TETO_EXECUCAO` nos demais). Custo ida+volta descontado dos dois.

    Ressalva: só entram operações cujo gatilho foi tocado — o hold herda essa
    seleção (o papel já subiu até o gatilho). `holdFill` corrige a entrada:
    segura a partir do MESMO fill pago pela execução até o fim da janela, e
    isola o que a mecânica de saída faz contra simplesmente não sair."""
    h = 10 if braco == "A10" else sr.TETO_EXECUCAO
    trade, hold, hold_fill = [], [], []
    for s in sinais:
        if s.get("lado") != "alta" or s["ticker"] not in dados:
            continue
        cs, atr = dados[s["ticker"]]
        ex = sr.simular_execucao(s, cs, atr, braco, fill_ent, fill_sai, trail)
        if ex is None:
            continue
        p0, p1 = cs[s["t"]]["close"], cs[s["t"] + h]["close"]
        trade.append((ex["px"] - ex["fill"]) / ex["fill"] - custo)
        hold.append((p1 - p0) / p0 - custo)
        hold_fill.append((p1 - ex["fill"]) / ex["fill"] - custo)
    difs = [a - b for a, b in zip(trade, hold)]
    difs_fill = [a - b for a, b in zip(trade, hold_fill)]
    return {"trade": sr.metricas_execucao(trade), "hold": sr.metricas_execucao(hold),
            "dif": sr.metricas_execucao(difs),
            "holdFill": sr.metricas_execucao(hold_fill),
            "difFill": sr.metricas_execucao(difs_fill),
            "venceHold": (100.0 * sum(1 for d in difs if d > 0) / len(difs)) if difs else None}


def _cel(m):
    return f"{m['expR']:+.3f}({m['t']:+5.1f})" if m.get("n", 0) > 1 else "—"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("linhas", nargs="?", help="JSON de backtest_sinal.py (chave 'alvo1')")
    ap.add_argument("--fixture", action="store_true", help="usa a fixture congelada (sem rede)")
    ap.add_argument("--rng", default="15y")
    ap.add_argument("--cache", default=CACHE_DIR, help="diretório do cache de candles")
    ap.add_argument("--desde", default="", help="só sinais com data >= (ex.: 2022-12-01)")
    ap.add_argument("--todos-tickers", action="store_true",
                    help="não restringe ao DEFAULT_UNIVERSE")
    ap.add_argument("--grade", action="store_true", help="fill × trail × custo (0 e 0,2%%)")
    ap.add_argument("--fill-ent", default="real", choices=sr.FILLS_ENTRADA)
    ap.add_argument("--fill-sai", default="real", choices=sr.FILLS_SAIDA)
    ap.add_argument("--trail", default="maxima", choices=sr.TRAILS)
    ap.add_argument("--custo", type=float, default=0.002)
    ap.add_argument("--detalhe", action="store_true")
    ap.add_argument("--pareado", action="store_true", help="cada braço contra buy-and-hold")
    ap.add_argument("--gerar-fixture", metavar="DIR")
    a = ap.parse_args()

    if a.fixture:
        sinais, dados = carregar_fixture()
    else:
        if not a.linhas:
            ap.error("informe o JSON de sinais ou --fixture")
        with open(a.linhas) as f:
            sinais = [s for s in json.load(f)["alvo1"] if s["lado"] == "alta"]
        universo = None if a.todos_tickers else set(DEFAULT_UNIVERSE)
        if universo is not None:
            sinais = [s for s in sinais if s["ticker"] in universo]
        dados = carregar_cache(a.rng, sorted({s["ticker"] for s in sinais}), a.cache)
        if a.gerar_fixture:
            gerar_fixture(sinais, dados, a.gerar_fixture,
                          origem=f"backtest_sinal.py --rng {a.rng} · {os.path.basename(a.linhas)}")
            return
    sinais = [s for s in sinais if str(s["data"]) >= a.desde]
    tks = sorted({s["ticker"] for s in sinais} & set(dados))
    print(f"sinais alta: {len(sinais)} · tickers com candle: {len(tks)} · desde {a.desde or 'início'}")

    combos = ([(fe, fs, tr, c) for fe, fs in (("gatilho", "nivel"), ("real", "real"))
               for tr in sr.TRAILS for c in (0.0, 0.002)] if a.grade
              else [(a.fill_ent, a.fill_sai, a.trail, a.custo)])
    print(f"{'fill':<14s}{'trail':<10s}{'custo':>6s} | "
          + " ".join(f"{b:>15s}" for b in sr.BRACOS_EXECUCAO))
    for fe, fs, tr, c in combos:
        res, det = rodar(sinais, dados, fe, fs, tr, c)
        print(f"{fe + '/' + fs:<14s}{tr:<10s}{c * 100:>5.1f}% | "
              + " ".join(f"{_cel(sr.metricas_execucao(res[b])):>15s}" for b in sr.BRACOS_EXECUCAO))
        if a.detalhe:
            for b in sr.BRACOS_EXECUCAO:
                m = sr.metricas_execucao(res[b])
                if m.get("n", 0) < 2:
                    continue
                pf = f"{m['pf']:.2f}" if m["pf"] else "—"
                print(f"  {b:<4s} n={m['n']} expR={m['expR']:+.3f} t={m['t']:+.2f} "
                      f"acerto={m['acerto']:.1f}% PF={pf} ganhoMéd={m['ganhoMedio']:+.2f}R "
                      f"perdaMéd={m['perdaMedia']:+.2f}R")
                for k in sorted(det[b]):
                    mm = sr.metricas_execucao(det[b][k])
                    if k.startswith("mot:") and mm.get("n", 0) > 1:
                        print(f"       {k:<22s} n={mm['n']:>5d} expR={mm['expR']:+.3f} "
                              f"soma={mm['expR'] * mm['n']:+.0f}R")
        if a.pareado:
            print(f"\n  pareado vs buy-and-hold do mesmo papel (retorno %/operação, custo {c * 100:.1f}%):")
            print(f"  {'braço':<5s} {'n':>6s} {'trade%':>8s} {'hold%':>8s} {'dif%':>8s} {'t dif':>7s} {'vence%':>7s} | {'holdFill%':>9s} {'difFill%':>9s} {'t':>7s}")
            for b in sr.BRACOS_EXECUCAO:
                p = pareado_buy_and_hold(sinais, dados, b, fe, fs, tr, c)
                if p["dif"].get("n", 0) < 2:
                    continue
                print(f"  {b:<5s} {p['dif']['n']:>6d} {100 * p['trade']['expR']:>+8.3f} "
                      f"{100 * p['hold']['expR']:>+8.3f} {100 * p['dif']['expR']:>+8.3f} "
                      f"{p['dif']['t']:>+7.2f} {p['venceHold']:>7.1f} | "
                      f"{100 * p['holdFill']['expR']:>+9.3f} {100 * p['difFill']['expR']:>+9.3f} "
                      f"{p['difFill']['t']:>+7.2f}")


if __name__ == "__main__":
    main()
