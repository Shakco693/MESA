"""Protocolo de confirmacion de DON: lo que faltaba para pasar de EXPERIMENTAL a ACTIVA.

  1. WALK-FORWARD por epocas. La pregunta que mata estrategias: ¿la ventaja sigue viva o vino toda de
     2003-2011? Se parte la historia en bloques de 3 años y se mira cada uno por separado.
  2. BOOTSTRAP POR BLOQUES. El remuestreo simple rompe el orden y supone operaciones independientes.
     Con bloques de 10 se conserva el agrupamiento (rachas), que es lo que de verdad se sufre.
  3. DESLIZAMIENTO. Cuanto aguanta antes de dejar de ganar.
  4. SUPERFICIE DE PARAMETROS. Si 200/6 es un pico aislado, es sobreajuste; si es una meseta, es real.
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, senal, operaciones, met, BROKER

rng = np.random.default_rng(7)
D = {b: carga(s) for s, b in BROKER.items()}
OPS = {b: operaciones(d, senal(d)) for b, d in D.items()}

print("=== 1. WALK-FORWARD: la ventaja por épocas de 3 años ===")
print(f"{'época':12} " + " ".join(f"{b:>12}" for b in OPS) + f" {'CARTERA':>16}")
todas = pd.concat([o.assign(inst=b) for b, o in OPS.items()])
a0, a1 = todas.t_ent.dt.year.min(), todas.t_ent.dt.year.max()
bloques = [(y, y+2) for y in range(int(a0), int(a1)+1, 3)]
vivas = 0
for ini, fin in bloques:
    fila, acc = [], []
    for b, o in OPS.items():
        r = o[(o.t_ent.dt.year >= ini) & (o.t_ent.dt.year <= fin)].r.tolist()
        acc += r
        fila.append(f"{(f'{np.mean(r):+.2f}R/{len(r)}') if len(r) >= 5 else '·':>12}")
    if len(acc) >= 10:
        m = met(acc); vivas += m["r"] > 0
        tot = f"{m['r']:+.2f}R  n{m['n']:<4} {'✓' if m['r']>0 else '✗'}"
    else:
        tot = "pocos datos"
    print(f"{ini}-{fin}   " + " ".join(fila) + f" {tot:>16}")
print(f"  -> {vivas} de {sum(1 for i,f in bloques if len(todas[(todas.t_ent.dt.year>=i)&(todas.t_ent.dt.year<=f)])>=10)} épocas con ventaja positiva")

print("\n=== 2. BOOTSTRAP POR BLOQUES (conserva las rachas) ===")
def dd(r):
    eq = np.cumsum(r); return float((np.maximum.accumulate(np.concatenate([[0.],eq]))[1:]-eq).max())
def bloque_bs(a, L=10, n=5000):
    k = int(np.ceil(len(a)/L)); out = np.empty(n)
    for i in range(n):
        ini = rng.integers(0, max(1, len(a)-L), size=k)
        out[i] = dd(np.concatenate([a[j:j+L] for j in ini])[:len(a)])
    return out
cart = todas[todas.t_ent >= max(o.t_ent.min() for o in OPS.values())].sort_values("t_ent")
for nom, a in [(b, o.r.to_numpy()) for b, o in OPS.items()] + [("CARTERA", cart.r.to_numpy())]:
    simple = np.percentile(bloque_bs(a, L=1), [50, 95, 99])
    bloq = np.percentile(bloque_bs(a, L=10), [50, 95, 99])
    print(f"  {nom:10} iid p95 {simple[1]:>5.1f}R | bloques p50 {bloq[0]:>5.1f} p95 {bloq[1]:>5.1f} "
          f"p99 {bloq[2]:>5.1f} R  (observada {dd(a):.1f})")

print("\n=== 3. DESLIZAMIENTO: cuánto aguanta ===")
print(f"{'instrumento':10} " + "".join(f"{f'+{s}%ATR':>10}" for s in (0, 2, 5, 10, 20)))
for b, d in D.items():
    o = operaciones(d, senal(d)); atr_e = d.atr.reindex(o.t_ent).to_numpy()
    fila = ""
    for s in (0, 2, 5, 10, 20):
        # un deslizamiento del s% del ATR cuesta s/100 / 1,5 R por operación (el stop son 1,5 ATR)
        r = o.r.to_numpy() - (s/100.0)/1.5
        fila += f"{np.mean(r):>+9.3f}R"
    print(f"  {b:10}{fila}")
print("  (el bróker suele deslizar < 5 % del ATR en estos instrumentos)")

print("\n=== 4. SUPERFICIE DE PARÁMETROS: ¿pico o meseta? R medio de la CARTERA ===")
print(f"{'donchian':>9} " + "".join(f"{f'trail {t}':>10}" for t in (3, 4, 6, 8, 10)))
base = None
for n_don in (100, 150, 200, 250, 300):
    fila = ""
    for tr in (3, 4, 6, 8, 10):
        acc = []
        for b, d in D.items():
            acc += operaciones(d, senal(d, n_don), trail=tr).r.tolist()
        v = float(np.mean(acc))
        if (n_don, tr) == (200, 6): base = v
        fila += f"{v:>+9.3f} "
    print(f"{n_don:>9} {fila}")
print(f"  base (200/6) = {base:+.3f} R")
