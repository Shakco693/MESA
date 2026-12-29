"""Monte Carlo y cartera de la familia DON.

PF 1,80 no dice cuanto se puede llegar a perder. Esto si:
  1. Bootstrap de la SECUENCIA de operaciones: la caida maxima observada es UNA muestra; se remuestrea
     10.000 veces para ver la distribucion real y el percentil 95.
  2. Probabilidad de ruina y de tocar varios niveles de caida, por instrumento y en cartera.
  3. Curva de CARTERA con los 4 instrumentos a la vez, respetando las fechas: lo que importa no es la
     caida de cada uno por separado, sino la de todos juntos, que es la que se sufre.
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, senal, operaciones, met, BROKER

RIESGO = 0.0010          # 0,10 % por operacion, el que usa la Mesa
N_MC = 10000
rng = np.random.default_rng(2026)

OPS = {}
print("=== operaciones de DON por instrumento (H1, historia completa del BRAIN) ===")
for sym, bro in BROKER.items():
    d = carga(sym); ops = operaciones(d, senal(d))
    OPS[bro] = ops
    m = met(list(ops.r))
    print(f"  {bro:10} {m['n']:>4} ops · {(d.index[-1]-d.index[0]).days/365:>4.1f} años · PF {m['pf']:.2f} · "
          f"R medio {m['r']:+.3f} · caída observada {m['dd']:.1f} R · racha {m['racha']}")

def dd_de(rs):
    eq = np.cumsum(rs)
    return float((np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:] - eq).max())

print(f"\n=== 1. BOOTSTRAP de la secuencia ({N_MC:,} remuestreos) ===")
print(f"{'instrumento':10} {'caída obs':>10} {'mediana':>8} {'p95':>7} {'p99':>7} {'peor':>7} | "
      f"{'P(perder)':>10} {'P(dd>2x obs)':>13}")
for bro, ops in OPS.items():
    a = ops.r.to_numpy()
    dds = np.empty(N_MC); tot = np.empty(N_MC)
    for k in range(N_MC):
        s = rng.choice(a, size=len(a), replace=True)
        dds[k] = dd_de(s); tot[k] = s.sum()
    obs = dd_de(a)
    print(f"{bro:10} {obs:>10.1f} {np.median(dds):>8.1f} {np.percentile(dds,95):>7.1f} "
          f"{np.percentile(dds,99):>7.1f} {dds.max():>7.1f} | {100*(tot<0).mean():>9.1f}% "
          f"{100*(dds>2*obs).mean():>12.1f}%")

print(f"\n=== 2. CARTERA: los cuatro a la vez, por fecha ===")
todas = []
for bro, ops in OPS.items():
    x = ops.copy(); x["inst"] = bro; todas.append(x)
cart = pd.concat(todas).sort_values("t_ent").reset_index(drop=True)
desde = max(OPS[b].t_ent.min() for b in OPS)          # desde que los cuatro tienen datos
cart = cart[cart.t_ent >= desde]
m = met(list(cart.r))
anios = (cart.t_ent.max()-cart.t_ent.min()).days/365
print(f"  desde {desde:%Y-%m-%d} ({anios:.1f} años) · {m['n']} operaciones · "
      f"{m['n']/anios:.0f} al año · PF {m['pf']:.2f} · R medio {m['r']:+.3f}")
print(f"  total {m['total']:+.1f} R · caída de CARTERA {m['dd']:.1f} R · racha {m['racha']} · t {m['t']:+.2f}")
print(f"  suma de las caídas individuales: {sum(dd_de(OPS[b].r.to_numpy()) for b in OPS):.1f} R "
      f"-> la cartera sufre {m['dd']:.1f} R: la diversificación {'ayuda' if m['dd']<sum(dd_de(OPS[b].r.to_numpy()) for b in OPS) else 'no ayuda'}")
a = cart.r.to_numpy()
dds = np.array([dd_de(rng.choice(a, size=len(a), replace=True)) for _ in range(N_MC)])
print(f"  Monte Carlo de la cartera: mediana {np.median(dds):.1f} R · p95 {np.percentile(dds,95):.1f} R · "
      f"p99 {np.percentile(dds,99):.1f} R")

print(f"\n=== 3. ¿Qué significa en dinero, al 0,10 % por operación? ===")
p95 = np.percentile(dds,95); p99 = np.percentile(dds,99)
for nivel,v in (("caída típica (mediana)",np.median(dds)),("mal año (p95)",p95),("muy mal año (p99)",p99)):
    print(f"  {nivel:24} {v:>6.1f} R = {v*RIESGO*100:>5.2f} % de la cuenta")
print(f"\n  con riesgo 0,25 % por operación el p99 seria {p99*0.0025*100:.1f} % de la cuenta")
print(f"  ganancia esperada: {m['r']:.3f} R/op x {m['n']/anios:.0f} ops/año = "
      f"{m['r']*m['n']/anios*RIESGO*100:+.1f} % al año")
