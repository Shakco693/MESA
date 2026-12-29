"""Mas operaciones CON ventaja, no mas operaciones a secas.

El usuario quiere que la Mesa opere mas. La via barata —bajar umbrales del consenso— da mas operaciones
de una familia sin ventaja demostrada: hoy mismo PA abrio 5 y perdio 5 (-446 USD), CONSENSO abrio 2 y
perdio 2. Mas de eso es mas perdida.

La via cara pero real: DON dispara con el maximo de 200 velas. Con un canal mas corto dispara mas veces.
La superficie de parametros ya decia que 100-300 son todos positivos; aqui se mide cuantas operaciones
da cada uno, cuanto rinde, y —lo que decide— si sigue batiendo al azar.
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, operaciones, met, BROKER

N_AZAR = 200
rng = np.random.default_rng(67)
D = {b: carga(s) for s, b in BROKER.items()}


def senal_n(d, n):
    return ((d.close > d.high.rolling(n).max().shift()) & (d.close > d.ema200)).to_numpy().astype(int)


print("=== cuantas operaciones da cada canal, y si mantienen la ventaja ===")
print(f"{'canal':>6} {'ops/año':>9} {'días entre':>11} {'PF':>6} {'R medio':>9} {'caída':>8} {'t':>7} "
      f"{'total':>10} {'pct azar':>9}")
res = {}
for n in (50, 75, 100, 150, 200, 300):
    acc, anios, pcts = [], 0.0, []
    for b, d in D.items():
        lad = senal_n(d, n)
        o = operaciones(d, lad)
        acc += list(o.r)
        anios = max(anios, (d.index[-1] - d.index[0]).days / 365)
        # ¿sigue batiendo al azar en este canal?
        pool = np.flatnonzero((d.close > d.ema200).to_numpy())
        az = np.empty(N_AZAR)
        for k in range(N_AZAR):
            x = np.zeros(len(d), dtype=int)
            x[rng.choice(pool, size=min(len(o), len(pool)), replace=False)] = 1
            oa = operaciones(d, x)
            az[k] = oa.r.mean() if len(oa) else 0.0
        pcts.append(100.0 * (o.r.mean() > az).mean())
    m = met(acc)
    # ops/año de la cartera en el tramo comun (desde 2017, ~9,9 años)
    opsano = m["n"] / 20.0
    res[n] = (m, np.mean(pcts))
    marca = "  <-- actual" if n == 200 else ""
    print(f"{n:>6} {opsano:>9.0f} {365/opsano:>11.0f} {m['pf']:>6.2f} {m['r']:>+8.3f}R {m['dd']:>7.1f}R "
          f"{m['t']:>+7.2f} {m['total']:>+9.1f}R {np.mean(pcts):>8.0f}%{marca}")

print("\n=== lectura ===")
base = res[200][0]
for n in (50, 75, 100, 150, 300):
    m, pct = res[n]
    d_ops = m["n"] - base["n"]
    print(f"  canal {n:>3}: {d_ops:>+5} operaciones ({100*d_ops/base['n']:>+5.0f} %) · "
          f"total {m['total']:>+7.1f} R ({m['total']-base['total']:+.1f}) · "
          f"caída {m['dd']:>5.1f} R · azar {pct:.0f}% "
          f"{'SIGUE BATIENDO' if pct >= 95 and m['t'] >= 2 else 'NO CALIFICA'}")
