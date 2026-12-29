"""«Abrimos operaciones que llegan a positivo y cerramos en negativo.»

Es cierto y hay que medirlo, no opinarlo. Dos preguntas distintas:

  1. CUANTO se devuelve: de las operaciones que acaban en perdida, cuantas llegaron a estar en ganancia
     y hasta donde. Eso cuantifica la observacion.
  2. SI ARREGLARLO MEJORA: la solucion obvia es mover el stop a la entrada cuando la operacion alcanza
     +X R, o cerrar media posicion ahi. Suena a dinero gratis. Pero cada vez que se protege una operacion
     tambien se mata a una ganadora que iba a seguir subiendo, y en una estrategia donde el 27 % acierta
     y las ganadoras valen 4 R, matar ganadoras es carisimo.

Se prueba sobre los 1.301 trades de cartera de DON, con costes reales.
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, senal, met, BROKER


def simular(d, lados, sl_atr=1.5, trail=6.0, max_hold=120, be_en=None, parcial_en=None, frac=0.5):
    """be_en: R al que se mueve el stop a la entrada. parcial_en: R al que se cierra `frac` de la posicion.
    Devuelve ademas el MFE (mejor momento) de cada operacion para poder medir cuanto se devuelve."""
    o, h, l, c = d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy()
    atr, sp = d.atr.to_numpy(), d.spread.to_numpy()
    n = len(d); out = []; i = 1
    while i < n - 1:
        if lados[i-1] <= 0 or atr[i-1] <= 0:
            i += 1; continue
        ent, a0 = o[i], atr[i-1]; rpx = sl_atr * a0
        if rpx <= 0:
            i += 1; continue
        coste = sp[i] / rpx
        stop = ent - rpx; pico = ent; res = None; j = i
        mfe = 0.0; hecho_be = False; cobrado = 0.0; viva = 1.0
        for j in range(i, min(i + max_hold, n)):
            mfe = max(mfe, (h[j] - ent) / rpx)
            if parcial_en is not None and viva == 1.0 and (h[j] - ent) / rpx >= parcial_en:
                cobrado = frac * parcial_en; viva = 1.0 - frac
            if be_en is not None and not hecho_be and (h[j] - ent) / rpx >= be_en:
                stop = max(stop, ent); hecho_be = True
            if l[j] <= stop:
                res = cobrado + viva * (stop - ent) / rpx; break
            pico = max(pico, h[j]); stop = max(stop, pico - trail * a0)
        if res is None:
            res = cobrado + viva * (c[j] - ent) / rpx
        out.append((res - coste, mfe))
        i = j + 1
    return pd.DataFrame(out, columns=["r", "mfe"])


D = {b: carga(s) for s, b in BROKER.items()}
base = {b: simular(d, senal(d)) for b, d in D.items()}
todo = pd.concat(base.values())

print("=== 1. ¿CUÁNTO SE DEVUELVE? (1.301 operaciones de DON, 24 años) ===")
perd = todo[todo.r < 0]
print(f"  operaciones en pérdida: {len(perd)} de {len(todo)} ({100*len(perd)/len(todo):.0f} %)")
for u in (0.0, 0.25, 0.5, 1.0, 1.5, 2.0):
    k = (perd.mfe > u).sum()
    print(f"    llegaron a +{u:.2f} R y aun así cerraron en pérdida: {k:>4} "
          f"({100*k/len(perd):>4.0f} % de las perdedoras, {100*k/len(todo):>4.0f} % del total)")
print(f"  mejor momento medio de una perdedora: +{perd.mfe.mean():.2f} R")

print("\n=== 2. PERO: ¿cuántas GANADORAS pasan por ahí antes de ganar? ===")
gan = todo[todo.r > 0]
print(f"  operaciones ganadoras: {len(gan)} · R medio {gan.r.mean():+.2f}")
for u in (0.5, 1.0, 1.5, 2.0):
    # ganadoras que RETROCEDIERON por debajo de la entrada despues de alcanzar +u R
    print(f"    ganadoras que superaron +{u:.1f} R: {(gan.mfe>u).sum():>4} "
          f"({100*(gan.mfe>u).mean():>3.0f} %) · su R medio: {gan[gan.mfe>u].r.mean():+.2f}")

print("\n=== 3. ¿ARREGLARLO MEJORA? Stop a la entrada al alcanzar +X R ===")
print(f"{'regla':26} {'n':>5} {'PF':>6} {'R medio':>9} {'acierto':>8} {'caída':>8} {'t':>7} {'total':>9}")
m0 = met(list(todo.r))
print(f"{'sin regla (la actual)':26} {m0['n']:>5} {m0['pf']:>6.2f} {m0['r']:>+8.3f}R {m0['win']:>7.1f}% "
      f"{m0['dd']:>7.1f}R {m0['t']:>+7.2f} {m0['total']:>+8.1f}R")
for be in (0.5, 1.0, 1.5, 2.0, 3.0):
    acc = pd.concat([simular(d, senal(d), be_en=be) for d in D.values()])
    m = met(list(acc.r))
    dif = m["total"] - m0["total"]
    print(f"{'stop a entrada en +'+str(be)+' R':26} {m['n']:>5} {m['pf']:>6.2f} {m['r']:>+8.3f}R "
          f"{m['win']:>7.1f}% {m['dd']:>7.1f}R {m['t']:>+7.2f} {m['total']:>+8.1f}R   {dif:+.1f}R")

print("\n=== 4. ¿Y cerrar media posición al alcanzar +X R? ===")
print(f"{'regla':26} {'n':>5} {'PF':>6} {'R medio':>9} {'acierto':>8} {'caída':>8} {'t':>7} {'total':>9}")
print(f"{'sin regla (la actual)':26} {m0['n']:>5} {m0['pf']:>6.2f} {m0['r']:>+8.3f}R {m0['win']:>7.1f}% "
      f"{m0['dd']:>7.1f}R {m0['t']:>+7.2f} {m0['total']:>+8.1f}R")
for pc in (1.0, 1.5, 2.0, 3.0):
    acc = pd.concat([simular(d, senal(d), parcial_en=pc) for d in D.values()])
    m = met(list(acc.r))
    print(f"{'cerrar 50 % en +'+str(pc)+' R':26} {m['n']:>5} {m['pf']:>6.2f} {m['r']:>+8.3f}R "
          f"{m['win']:>7.1f}% {m['dd']:>7.1f}R {m['t']:>+7.2f} {m['total']:>+8.1f}R   "
          f"{m['total']-m0['total']:+.1f}R")
