"""¿Un trailing mas ancho es mejor estrategia, o es solo estar mas tiempo largo?

La superficie dice que trail 10 > trail 6 en los cuatro instrumentos. Pero un trailing ancho mantiene la
posicion abierta mas tiempo, y en un activo que sube, MAS TIEMPO LARGO = MAS GANANCIA aunque la entrada
sea basura. La unica forma de saberlo: comparar contra 400 carteras de entradas AL AZAR dentro del mismo
regimen alcista, con EL MISMO trailing. Si la ventaja sobre el azar crece con el trail, es la estrategia.
Si se encoge, el trail solo esta capturando la deriva y estariamos engañandonos.
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, senal, operaciones, met, BROKER

N_AZAR = 400
rng = np.random.default_rng(23)
D = {b: carga(s) for s, b in BROKER.items()}

print(f"=== DON contra {N_AZAR} carteras de entradas al azar, con el MISMO trailing ===")
print("   (el azar entra en velas cualesquiera con régimen alcista: misma exposición, sin la ruptura)\n")
print(f"{'instr':10} {'trail':>5} {'DON R':>8} {'azar medio':>11} {'percentil':>10} {'n':>5} "
      f"{'caída':>8} {'ventaja':>9}")
res = {}
for b, d in D.items():
    alcista = (d.close > d.ema200).to_numpy()
    lados_don = senal(d)
    n_senales = int(lados_don.sum())
    for tr in (6, 8, 10, 14):
        o = operaciones(d, lados_don, trail=tr); m = met(list(o.r))
        pool = np.flatnonzero(alcista)
        azar = np.empty(N_AZAR)
        for k in range(N_AZAR):
            l = np.zeros(len(d), dtype=int)
            l[rng.choice(pool, size=min(n_senales, len(pool)), replace=False)] = 1
            oa = operaciones(d, l, trail=tr)
            azar[k] = oa.r.mean() if len(oa) else 0.0
        pct = 100.0 * (m["r"] > azar).mean()
        res[(b, tr)] = (m, azar.mean(), pct)
        print(f"{b:10} {tr:>5} {m['r']:>+7.3f}R {azar.mean():>+10.3f}R {pct:>9.0f}% {m['n']:>5} "
              f"{m['dd']:>7.1f}R {m['r']-azar.mean():>+8.3f}R")
    print()

print("=== lectura: ¿crece o se encoge la ventaja sobre el azar al ensanchar el trailing? ===")
print(f"{'instrumento':10} " + "".join(f"{f'trail {t}':>12}" for t in (6, 8, 10, 14)))
for b in D:
    fila = "".join(f"{res[(b,t)][0]['r']-res[(b,t)][1]:>+11.3f}R" for t in (6, 8, 10, 14))
    print(f"  {b:10}{fila}")
print()
for t in (6, 8, 10, 14):
    v = np.mean([res[(b,t)][0]['r']-res[(b,t)][1] for b in D])
    p = np.mean([res[(b,t)][2] for b in D])
    dd = np.mean([res[(b,t)][0]['dd'] for b in D])
    print(f"  trail {t:>2}: ventaja media sobre el azar {v:+.3f}R · percentil medio {p:.0f}% · caída media {dd:.1f}R")
