import sys
sys.path.insert(0, "."); sys.path.insert(0, "research/montecarlo")
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
import numpy as np, pandas as pd
from base import carga, operaciones
from research.familias.motor import metricas
from research.familias.oro import a_diario
CANAL = {"XAUUSD": 200, "NAS100": 150}
NOM = {"XAUUSD": "GOLD", "NAS100": "US100Cash"}
def regimen_dias(dd, media):
    d1 = a_diario(dd); md = d1.close.ewm(span=media, adjust=False).mean()
    arriba = (d1.close > md).astype(int).shift(1)
    dias = pd.Series(dd.index.normalize(), index=dd.index)
    return (arriba.reindex(dias.to_numpy()).fillna(0).to_numpy() > 0)
def percentil(dd, lad, pool, n_cart=400, semilla=11):
    o = operaciones(dd, lad)
    if not len(o): return float('nan'), o
    rng = np.random.default_rng(semilla); az = np.empty(n_cart)
    for k in range(n_cart):
        x = np.zeros(len(dd), dtype=int)
        x[rng.choice(pool, size=min(len(o), len(pool)), replace=False)] = 1
        oa = operaciones(dd, x); az[k] = oa.r.mean() if len(oa) else 0.0
    return 100.0*(o.r.mean() > az).mean(), o
def wf(o):
    o = o.sort_values("t_sal"); p=n=0
    for ini in range(2001, 2027, 3):
        g = o[(o.t_sal.dt.year>=ini)&(o.t_sal.dt.year<ini+3)]
        if len(g): n+=1; p += g.r.sum()>0
    return f"{p}/{n}"
print(f"{'instrumento':11} {'régimen':14} {'n':>5} {'PF':>6} {'R medio':>9} {'total':>9} {'caída':>8} {'t':>7} {'pctil':>7} {'wf':>5} {'R/caída':>8}")
for sym, canal in CANAL.items():
    dd = carga(sym); alto = dd.high.rolling(canal).max().shift()
    print()
    for et, reg in [("EMA200 H1", (dd.close > dd.ema200).to_numpy()),
                    ("EMA100 diaria", regimen_dias(dd,100)), ("EMA200 diaria", regimen_dias(dd,200))]:
        lad = ((dd.close > alto) & reg).to_numpy().astype(int)
        pct, o = percentil(dd, lad, np.flatnonzero(reg))
        if not len(o): continue
        m = metricas(o, (dd.index[-1]-dd.index[0]).days/365.25)
        print(f"{NOM.get(sym,sym):11} {et:14} {m['n']:>5} {m['pf']:>6.2f} {m['r_medio']:>+9.3f} "
              f"{m['total']:>+8.1f}R {m['caida']:>7.1f}R {m['t']:>+7.2f} {pct:>6.1f}% {wf(o):>5} "
              f"{m['total']/m['caida']:>8.2f}")
