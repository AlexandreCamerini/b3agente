"""Harness único de reconciliação (scratch, não é código do repo).

Mesmos sinais (linhas de signal_replay / backtest_sinal.py, só lado ALTA), e a
mecânica de execução vira parâmetro explícito:

  --fill-ent  gatilho | real   real: plano "a mercado" abre na abertura seguinte;
                               rompimento com gap acima do gatilho paga a abertura
  --fill-sai  nivel | real     real: gap abaixo do stop sai na abertura; gap acima do alvo idem
  --trail     mesma | seguinte mesma: nível novo (close da barra) já vale contra a
                               mínima da MESMA barra (o que os dois harnesses fazem);
                               seguinte: só vale a partir da barra seguinte
  --custo     fração ida+volta do notional, descontada em R (custo*fill/risco)

Braços:
  A10  stop + alvo1 (1R), 10 barras           — medida do ADR-016/Estudo
  A60  stop + alvo1 (1R), 60 barras
  F2   stop + alvo do motor (alvo2), 60 barras — plano da Fase 50 sem gestão
  B    trailing 2xATR, sem alvo, 60 barras
  C    trailing 2xATR + alvo dinâmico (alvo1 + até 2x1,5ATR), 60 barras — "Operador" dos ADRs
  D14  DEFAULT REAL: alvo do motor fixo + breakeven a 1R + depois max(PM, close-2xATR)
       (agent.nivel_gestao; trailing global e alvoDinamico vêm desligados)
"""
import argparse, json, math, os, sys
from collections import defaultdict

sys.path.insert(0, os.environ["REPO_SERVER"])
from app import indicators  # noqa: E402

ATRM, ALVO_ATR, MAXEXT, RRMIN, TETO = 2.0, 1.5, 2, 1.5, 60
BRACOS = ("A10", "A60", "F2", "B", "C", "D14")


def carregar(cache, rng):
    out = {}
    for f in os.listdir(cache):
        if f.endswith(f"-{rng}-1d.json"):
            tk = f.split("-")[0]
            cs = indicators.sanitize_candles(json.load(open(os.path.join(cache, f))))
            out[tk] = (cs, indicators.compute(cs)["indicators"].get("atr14") or [])
    return out


def simular(s, cs, atr, braco, fe, fs, trail):
    t = s["t"]
    ent, stop0 = s["entrada"], s["stop"]
    alvo = s["alvo2"] if braco in ("F2", "D14") else s["alvo1"]
    if braco == "B":
        alvo = None
    risco = ent - stop0
    if risco <= 0 or (braco != "B" and alvo is None):
        return None
    H = 10 if braco == "A10" else TETO
    jan = cs[t + 1: t + 1 + TETO]          # mesma amostra para todos os braços
    if len(jan) < TETO:
        return None
    jan = jan[:H]
    amerc = str(s.get("tipo") or "").startswith("a mercado")
    if amerc:
        i0 = 0
    else:
        i0 = next((i for i, c in enumerate(jan) if c["high"] >= ent), None)
        if i0 is None:
            return None
    fill = ent
    if fe == "real":
        o = jan[i0].get("open")
        if o:
            if amerc or o > ent:
                fill = o
    stop, ext, pendente = stop0, 0, None

    def novo_nivel(c, a):
        hi, cl = c["high"], c["close"]
        if trail == "maxima":
            cl = hi                       # base = máxima da barra (stop mais apertado), vale na seguinte
        if braco in ("B", "C"):
            return (cl - ATRM * a) if a else None
        if braco == "D14":
            if hi < ent + risco:          # gestão só age depois de andar 1R (contra o PM = ent)
                return None
            tr = (cl - ATRM * a) if a else None
            return max(ent, tr) if tr is not None else ent
        return None

    for k in range(i0, len(jan)):
        c = jan[k]
        hi, lo, cl, op = c["high"], c["low"], c["close"], c.get("open")
        a = atr[t + 1 + k] if t + 1 + k < len(atr) else None
        if trail in ("seguinte", "maxima") and pendente is not None and pendente > stop:
            stop = pendente
        nv = novo_nivel(c, a) if k > i0 or trail == "mesma" else novo_nivel(c, a)
        if trail == "mesma" and nv is not None and nv > stop:
            stop = nv
        if lo <= stop:
            px = stop
            if fs == "real" and op is not None and op < stop:
                px = op
            mot = "stop_inicial" if stop == stop0 else ("breakeven" if abs(stop - ent) < 1e-9 else "trailing")
            return px, fill, risco, mot
        if alvo is not None and hi >= alvo:
            px = alvo
            if fs == "real" and op is not None and op > alvo:
                px = op
            if braco == "C" and ext < MAXEXT and a:
                na = alvo + ALVO_ATR * a
                if ent > stop and (na - ent) / (ent - stop) >= RRMIN:
                    alvo, ext = na, ext + 1
                    pendente = nv if trail in ("seguinte", "maxima") else pendente
                    continue
            return px, fill, risco, "alvo"
        if trail in ("seguinte", "maxima"):
            pendente = nv
    return jan[-1]["close"], fill, risco, "tempo"


def met(v):
    n = len(v)
    if n < 2:
        return dict(n=n)
    m = sum(v) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1))
    g = [x for x in v if x > 0]; p = [-x for x in v if x < 0]
    return dict(n=n, expR=m, t=m / (sd / math.sqrt(n)) if sd else 0, acerto=100 * len(g) / n,
                pf=sum(g) / sum(p) if p else None, gm=sum(g) / len(g) if g else 0, pm=-sum(p) / len(p) if p else 0)


def rodar(sinais, dados, fe, fs, trail, custo):
    res = {b: [] for b in BRACOS}
    det = {b: defaultdict(list) for b in BRACOS}
    for s in sinais:
        if s["lado"] != "alta" or s["ticker"] not in dados:
            continue
        cs, atr = dados[s["ticker"]]
        for b in BRACOS:
            r = simular(s, cs, atr, b, fe, fs, trail)
            if r is None:
                continue
            px, fill, risco, mot = r
            R = (px - fill) / risco - custo * fill / risco
            res[b].append(R)
            det[b]["mot:" + mot].append(R)
            det[b]["ano:" + s["data"][:4]].append(R)
            det[b]["set:" + str(s["setup"])].append(R)
    return res, det


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("linhas"); ap.add_argument("--cache", required=True); ap.add_argument("--rng", default="15y")
    ap.add_argument("--desde", default="", help="só sinais com data >= (ex.: 2022-12-01)")
    ap.add_argument("--grade", action="store_true", help="roda a grade fill x trail x custo")
    ap.add_argument("--fill-ent", default="gatilho"); ap.add_argument("--fill-sai", default="nivel")
    ap.add_argument("--trail", default="mesma"); ap.add_argument("--custo", type=float, default=0.0)
    ap.add_argument("--detalhe", action="store_true")
    a = ap.parse_args()
    sinais = [s for s in json.load(open(a.linhas))["alvo1"] if s["data"] >= a.desde]
    dados = carregar(a.cache, a.rng)
    print(f"sinais alta: {sum(1 for s in sinais if s['lado']=='alta')} · tickers com candle: {len(dados)} · desde {a.desde or 'início'}")
    combos = ([(fe, fs, tr, c) for fe, fs in (("gatilho", "nivel"), ("real", "real"))
               for tr in ("mesma", "seguinte", "maxima") for c in (0.0, 0.002)] if a.grade
              else [(a.fill_ent, a.fill_sai, a.trail, a.custo)])
    print(f"{'fill':<14s}{'trail':<10s}{'custo':>6s} | " + " ".join(f"{b:>15s}" for b in BRACOS))
    for fe, fs, tr, c in combos:
        res, det = rodar(sinais, dados, fe, fs, tr, c)
        cel = []
        for b in BRACOS:
            m = met(res[b])
            cel.append(f"{m['expR']:+.3f}({m['t']:+5.1f})" if m.get("n", 0) > 1 else "—")
        print(f"{fe+'/'+fs:<14s}{tr:<10s}{c*100:>5.1f}% | " + " ".join(f"{x:>15s}" for x in cel))
        if a.detalhe:
            for b in BRACOS:
                m = met(res[b])
                print(f"  {b:<4s} n={m['n']} expR={m['expR']:+.3f} t={m['t']:+.2f} acerto={m['acerto']:.1f}% "
                      f"PF={m['pf']:.2f} ganhoMéd={m['gm']:+.2f}R perdaMéd={m['pm']:+.2f}R")
                for k in sorted(det[b]):
                    if k.startswith("mot:"):
                        mm = met(det[b][k])
                        if mm.get("n", 0) > 1:
                            print(f"       {k:<22s} n={mm['n']:>5d} expR={mm['expR']:+.3f} soma={mm['expR']*mm['n']:+.0f}R")


if __name__ == "__main__":
    main()
