"""¿Se pueden conseguir ~98 operaciones AL DIA manteniendo la ventaja?

El usuario quiere esa frecuencia. En H1 con canal 150-200 salen ~97 al ANIO. Para multiplicar por 365
hay que bajar a M5 o M1 y acortar el canal.

La fisica que lo decide: el stop es 1,5 ATR, y el ATR encoge con el marco mucho mas rapido que el
spread, que es constante. Asi que el coste de entrada medido EN R se dispara. Esto lo mide.
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, operaciones, met, BROKER

HOLD = {"H1": 120, "M15": 480, "M5": 1440, "M3": 2400, "M1": 7200}
VELAS_DIA = {"H1": 24, "M15": 96, "M5": 288, "M3": 480, "M1": 1440}

print("=== 1. LA FÍSICA: cuánto pesa el spread sobre el riesgo, por marco ===")
print(f"{'instrumento':11} {'marco':>6} {'ATR medio':>12} {'stop 1,5 ATR':>14} {'spread':>10} "
      f"{'coste en R':>12}")
for sy, b in BROKER.items():
    for tf in ("H1", "M15", "M5", "M1"):
        try:
            d = carga(sy, tf)
        except Exception:
            continue
        if len(d) < 2000:
            continue
        atr = d.atr.median(); sp = d.spread.median()
        stop = 1.5 * atr
        print(f"  {b:9} {tf:>6} {atr:>12.5g} {stop:>14.5g} {sp:>10.5g} {sp/stop:>11.1%}")
    print()

print("=== 2. ¿Qué pasa si se acorta el canal para disparar más? (M5) ===")
print(f"{'instrumento':11} {'canal':>6} {'ops/día':>9} {'PF':>6} {'R medio':>9} {'t':>7} {'veredicto':>12}")
for sy, b in BROKER.items():
    try:
        d = carga(sy, "M5")
    except Exception:
        continue
    if len(d) < 5000:
        continue
    dias = (d.index[-1] - d.index[0]).days or 1
    for nc in (20, 50, 100, 200):
        lad = ((d.close > d.high.rolling(nc).max().shift()) & (d.close > d.ema200)).to_numpy().astype(int)
        o = operaciones(d, lad, max_hold=HOLD["M5"])
        if len(o) < 30:
            continue
        m = met(list(o.r))
        v = "pierde" if m["r"] <= 0 else ("flojo" if m["t"] < 2 else "positivo")
        print(f"  {b:9} {nc:>6} {len(o)/dias:>9.2f} {m['pf']:>6.2f} {m['r']:>+8.3f}R {m['t']:>+7.2f} {v:>12}")
    print()
