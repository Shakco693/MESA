"""El deslizamiento no es constante: depende de lo ceñido que este el stop respecto al spread.

Medido en las 9 salidas por stop reales de la Mesa (sin contar un cierre a la entrada):

    stop/spread   74,8x  54,5x  16,4x  16,1x  15,5x   8,6x   8,0x   5,8x   4,3x
    desliza (R)   +0,01  +0,01  +0,01  +0,01  +0,02  +0,02  +0,03  +0,12  +0,25

En R es monotono porque R ES el stop: un deslizamiento de medio spread duele el doble si el stop mide
la mitad. En spreads absolutos el deslizamiento ronda 0,2-1,0, mas alto cuanto mas ceñido el stop
(un stop ceñido salta en movimientos rapidos, que es justo cuando el libro se vacia).

Modelo conservador: desliza_R = k * spread/stop, con k = 0,5.
    4,3x -> 0,116   5,8x -> 0,086   8x -> 0,063   16x -> 0,031   (la realidad fue peor en los ceñidos)

La pregunta: con el deslizamiento dentro, ¿compensa exigir un minimo de stop en spreads?
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, senal, met, BROKER

K = 0.5


def ops(d, lados, sl_atr=1.5, trail=6.0, max_hold=120, k=K):
    o, h, l, c = d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy()
    atr, sp = d.atr.to_numpy(), d.spread.to_numpy()
    n = len(d); out = []; i = 1
    while i < n - 1:
        if lados[i-1] <= 0 or atr[i-1] <= 0:
            i += 1; continue
        ent, a0 = o[i], atr[i-1]; rpx = sl_atr * a0
        if rpx <= 0:
            i += 1; continue
        stop = ent - rpx; pico = ent; res = None; j = i; por_stop = False
        for j in range(i, min(i + max_hold, n)):
            if l[j] <= stop:
                res = (stop - ent)/rpx; por_stop = True; break
            pico = max(pico, h[j]); stop = max(stop, pico - trail*a0)
        if res is None:
            res = (c[j] - ent)/rpx
        coste = sp[i]/rpx + (k * sp[i]/rpx if por_stop else 0.0)   # spread de entrada + deslizamiento al salir
        out.append((res - coste, rpx/sp[i] if sp[i] > 0 else 1e9))
        i = j + 1
    return pd.DataFrame(out, columns=["r", "rel"])


print(f"=== DON con deslizamiento modelado (k={K}) ===")
print(f"{'mínimo exigido':18} {'n':>6} {'PF':>6} {'R medio':>9} {'caída':>8} {'t':>7} {'total':>10}")
res = {}
for minimo in (0, 3, 4, 5, 6, 8, 10, 12):
    acc = []
    for s, b in BROKER.items():
        d = carga(s)
        lad = senal(d)
        if minimo:
            sp, atr = d.spread.to_numpy(), d.atr.to_numpy()
            lad = (lad.astype(bool) & ((1.5*atr) >= minimo*np.where(sp > 0, sp, 1e-9))).astype(int)
        acc += list(ops(d, lad).r)
    m = met(acc); res[minimo] = m
    et = "sin mínimo" if not minimo else f"stop >= {minimo}x spread"
    marca = "   <-- actual" if not minimo else ""
    print(f"{et:18} {m['n']:>6} {m['pf']:>6.2f} {m['r']:>+8.3f}R {m['dd']:>7.1f}R {m['t']:>+7.2f} "
          f"{m['total']:>+9.1f}R{marca}")

mejor = max(res, key=lambda k_: res[k_]["total"])
print(f"\n  mejor total: {'sin mínimo' if not mejor else f'{mejor}x spread'} "
      f"({res[mejor]['total']:+.1f} R frente a {res[0]['total']:+.1f} sin regla)")
print(f"  mejor R medio: {max(res, key=lambda k_: res[k_]['r'])}x")

print(f"\n=== ¿y en el régimen donde de verdad duele (stop < 6x spread)? ===")
for s, b in BROKER.items():
    d = carga(s); o = ops(d, senal(d))
    cen, amp = o[o.rel < 6], o[o.rel >= 6]
    if len(cen) < 5: continue
    print(f"  {b:10} ceñidas {len(cen):>4} ops · R {cen.r.mean():>+7.3f} | "
          f"amplias {len(amp):>4} ops · R {amp.r.mean():>+7.3f}")
