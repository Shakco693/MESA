"""¿Y si el filtro de regimen fuera mas rapido?

Bitcoin esta un 4,1 % por debajo de su EMA200 H1, asi que DON no puede comprar aunque el canal se
acorte: el regimen es la restriccion, no el canal. Con una media mas rapida podria operar mucho antes.

Pero el filtro de regimen es LA MITAD de la estrategia: sin el, la ruptura no bate al azar (ya medido:
con Donchian 50 y sin regimen el Oro salia en el percentil 48, indistinguible). Asi que la pregunta no
es «¿da mas operaciones?» —seguro que si— sino «¿sigue batiendo al azar?».
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, operaciones, met, BROKER

N_AZAR = 250
rng = np.random.default_rng(97)
CANAL = {"BTCUSD": 200, "GOLD": 200, "US100Cash": 150, "ETHUSD": 150}   # el desplegado


def ema(d, n):
    return d.close.ewm(span=n, adjust=False).mean()


print("=== ¿cuánto tiempo deja operar cada media? ===")
print(f"{'instrumento':11} " + "".join(f"{'EMA'+str(n):>10}" for n in (50, 100, 150, 200)))
D = {b: carga(s) for s, b in BROKER.items()}
for b, d in D.items():
    print(f"  {b:9} " + "".join(f"{100*(d.close>ema(d,n)).mean():>9.0f}%" for n in (50, 100, 150, 200)))

print(f"\n=== ¿sigue batiendo al azar con la media más rápida? ===")
print(f"{'instrumento':11} {'EMA':>5} {'n':>5} {'ops/año':>8} {'PF':>6} {'R medio':>9} {'caída':>8} "
      f"{'t':>7} {'azar':>9} {'pct':>5}")
res = {}
for b, d in D.items():
    anios = (d.index[-1] - d.index[0]).days / 365
    nc = CANAL[b]
    for n_ema in (50, 100, 150, 200):
        e = ema(d, n_ema)
        lad = ((d.close > d.high.rolling(nc).max().shift()) & (d.close > e)).to_numpy().astype(int)
        o = operaciones(d, lad)
        if len(o) < 50:
            continue
        m = met(list(o.r))
        pool = np.flatnonzero((d.close > e).to_numpy())
        az = np.empty(N_AZAR)
        for k in range(N_AZAR):
            x = np.zeros(len(d), dtype=int)
            x[rng.choice(pool, size=min(len(o), len(pool)), replace=False)] = 1
            oa = operaciones(d, x)
            az[k] = oa.r.mean() if len(oa) else 0.0
        pct = 100.0 * (m["r"] > az).mean()
        res[(b, n_ema)] = (m, pct)
        marca = "  <-- actual" if n_ema == 200 else ("  ENTRA" if pct >= 95 and m["t"] >= 2 else "")
        print(f"  {b:9} {n_ema:>5} {m['n']:>5} {m['n']/anios:>8.0f} {m['pf']:>6.2f} {m['r']:>+8.3f}R "
              f"{m['dd']:>7.1f}R {m['t']:>+7.2f} {az.mean():>+8.3f}R {pct:>4.0f}%{marca}")
    print()

print("=== resumen: ¿compensa acelerar la media? ===")
for b in D:
    base = res.get((b, 200))
    if not base: continue
    mejor = [(n, res[(b, n)]) for n in (50, 100, 150) if (b, n) in res
             and res[(b, n)][1] >= 95 and res[(b, n)][0]["t"] >= 2]
    if mejor:
        n, (m, pct) = max(mejor, key=lambda x: x[1][0]["total"])
        print(f"  {b:9} EMA{n} califica: {m['n']-base[0]['n']:+d} ops, total {m['total']:+.0f} R "
              f"(frente a {base[0]['total']:+.0f}), percentil {pct:.0f} %")
    else:
        print(f"  {b:9} ninguna media más rápida califica: se queda en EMA200")
