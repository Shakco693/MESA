import sys
sys.path.insert(0, "."); sys.path.insert(0, "research/montecarlo")
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
import numpy as np, pandas as pd
from base import carga
from research.familias.bitcoin import correr, met, wf

CANAL = {"BTCUSD": 200, "ETHUSD": 150, "XAUUSD": 200, "NAS100": 150}
NOM = {"XAUUSD": "GOLD", "NAS100": "US100Cash"}
print("B4 (salida por canal de 50) replicada en los otros tres, sin reajustar\n")
print(f"{'instrumento':11} {'salida':16} {'n':>5} {'PF':>6} {'total':>9} {'caída':>8} {'R/caída':>9} {'t':>7} {'wf':>5}")
for sym, canal in CANAL.items():
    d = carga(sym); a = (d.index[-1]-d.index[0]).days/365.25
    print()
    for et, kw in (("trailing 6 ATR", dict(canal=canal)), ("canal 50 en contra", dict(canal=canal, canal_salida=50))):
        t = correr(d, **kw); m = met(t, a); p, nb = wf(t)
        print(f"{NOM.get(sym,sym):11} {et:16} {m['n']:>5} {m['pf']:>6.2f} {m['total']:>+8.1f}R "
              f"{m['caida']:>7.1f}R {m['r_por_caida']:>9.2f} {m['t']:>+7.2f} {p}/{nb}")
