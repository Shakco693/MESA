"""¿En que sesion gana DON? El usuario quiere que opere sobre todo en Nueva York.

Antes de forzarlo hay que saber si ahi esta la ventaja. El indice de BRAIN viene en UTC, asi que las
sesiones se miden en UTC y se traducen a hora de El Salvador (UTC-6) para leerlas.

    Asia        00:00-07:00 UTC   (18:00-01:00 SV)
    Londres     07:00-13:30 UTC   (01:00-07:30 SV)
    Solape      13:30-16:30 UTC   (07:30-10:30 SV)   <- Londres + Nueva York a la vez
    Nueva York  16:30-21:00 UTC   (10:30-15:00 SV)
    Tarde/noche 21:00-24:00 UTC   (15:00-18:00 SV)
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, operaciones, met, BROKER

CANAL = {"BTCUSD": 200, "GOLD": 200, "US100Cash": 150, "ETHUSD": 150}
SES = [("Asia", 0, 7), ("Londres", 7, 13.5), ("Solape Lon-NY", 13.5, 16.5),
       ("Nueva York", 16.5, 21), ("Tarde/noche", 21, 24)]


def sesion(h):
    for n, a, b in SES:
        if a <= h < b:
            return n
    return "Tarde/noche"


todo = []
for sy, b in BROKER.items():
    d = carga(sy)
    nc = CANAL[b]
    lad = ((d.close > d.high.rolling(nc).max().shift()) & (d.close > d.ema200)).to_numpy().astype(int)
    o = operaciones(d, lad)
    o["inst"] = b
    o["h"] = o.t_ent.dt.hour + o.t_ent.dt.minute / 60
    o["ses"] = o.h.map(sesion)
    todo.append(o)
t = pd.concat(todo)

print("=== DON por sesión (cartera, canal desplegado de cada instrumento) ===")
print(f"{'sesión':16} {'hora SV':>14} {'n':>5} {'%':>5} {'PF':>6} {'R medio':>9} {'total':>9} {'acierto':>8}")
for n, a, bb in SES:
    g = t[t.ses == n]
    if not len(g):
        continue
    m = met(list(g.r))
    sv_a, sv_b = (a - 6) % 24, (bb - 6) % 24
    print(f"  {n:14} {sv_a:>5.1f}-{sv_b:<5.1f} {m['n']:>5} {100*len(g)/len(t):>4.0f}% {m['pf']:>6.2f} "
          f"{m['r']:>+8.3f}R {m['total']:>+8.1f}R {m['win']:>7.1f}%")
m = met(list(t.r))
print(f"  {'TOTAL':14} {'':>11} {m['n']:>5} {100:>4}% {m['pf']:>6.2f} {m['r']:>+8.3f}R "
      f"{m['total']:>+8.1f}R {m['win']:>7.1f}%")

print("\n=== por instrumento y sesión (R medio) ===")
piv = t.pivot_table(index="inst", columns="ses", values="r", aggfunc="mean")
cnt = t.pivot_table(index="inst", columns="ses", values="r", aggfunc="count")
orden = [n for n, _, _ in SES if n in piv.columns]
print(f"{'instrumento':11} " + "".join(f"{n[:13]:>15}" for n in orden))
for i in piv.index:
    fila = "".join(f"{piv.loc[i,n]:>+10.3f}R·{int(cnt.loc[i,n]):<4}" if n in piv.columns and piv.loc[i,n]==piv.loc[i,n]
                   else f"{'—':>15}" for n in orden)
    print(f"  {i:9} {fila}")

print("\n=== ¿compensaría operar SOLO en Nueva York (+ solape)? ===")
ny = t[t.ses.isin(["Nueva York", "Solape Lon-NY"])]
resto = t[~t.ses.isin(["Nueva York", "Solape Lon-NY"])]
for et, g in (("solo NY + solape", ny), ("el resto del día", resto), ("todo el día", t)):
    m = met(list(g.r))
    print(f"  {et:18} n={m['n']:>5} · PF {m['pf']:.2f} · R {m['r']:+.3f} · total {m['total']:+7.1f} R · "
          f"caída {m['dd']:.1f} R")
