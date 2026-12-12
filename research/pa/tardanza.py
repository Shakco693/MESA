"""PA entra tarde: ¿cuanto cuesta, y se arregla poniendo un tope?

Caso que lo motiva (12-dic-2026, BTCUSD #645952440, -82,26 USD, el patron BL):

    09:20  la vela M5 barre el maximo y marca 47.766,15   <- el extremo de la señal
    09:30  cierra la M15 de señal en 47.605,65
    09:35  confirma la M5 y se ENTRA en 47.566,65         <- 199,50 puntos mas abajo

El stop se ancla al extremo barrido (47.838,55 = extremo + 0,5 ATR), pero la entrada NO: flota hacia
abajo mientras se espera la confirmacion. Resultado: R pasa de los 72,40 puntos que serian si se
entrara en el extremo a 271,90. Son 3,75 veces mas.

Y eso importa porque **el recorrido que viene despues de una barrida mide lo que mide en precio, no
en R**. Aqui el precio bajo 145,20 puntos: con R = 271,90 eso es +0,53 R y el objetivo de 1,5 R queda
inalcanzable; con R = 72,40 habrian sido +2,01 R. Inflar R encoge el multiplo alcanzable en la misma
proporcion.

Se mide `retroceso` = (extremo de la señal − entrada) / ATR M15, con signo segun el lado, y se prueba
un tope: no entrar si el precio ya se ha alejado mas de X ATR del extremo.

Uso: python -m research.pa.tardanza
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mesa.estrategia_pa import ParamsPA, confirmacion_m5, despliegue, detectar   # noqa: E402
from research.pa.correr import datos                                            # noqa: E402
from research.pa.sim import simular, tabla                                      # noqa: E402

TOPES = (0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 2.50)


def entradas_con_retroceso(m5, senales, p):
    """(indice M5 de entrada, señal, retroceso en ATR) para cada señal confirmada."""
    out = []
    for s in senales:
        if s.t + pd.Timedelta(minutes=15) < m5.index[0]:
            continue
        k = confirmacion_m5(m5, s, p)
        if k is None or k + 1 >= len(m5):
            continue
        entrada = float(m5.open.iat[k + 1])
        # El extremo al que se ancla el stop. Para una VENTA (lado -1) el stop va por ENCIMA:
        # stop = extremo + margen, luego extremo = stop - margen. Para una compra, al reves.
        extremo = s.stop + s.lado * p.margen_sl * s.atr
        # Tardanza = cuanto se ha alejado ya la entrada del extremo A FAVOR nuestro. Positiva = tarde.
        # En una venta, entrar POR DEBAJO del extremo barrido es llegar tarde.
        tarde = (extremo - entrada) * (-s.lado) / s.atr if s.atr > 0 else 0.0
        out.append((k + 1, s, tarde))
    return out


def met(t):
    if not len(t):
        return "n=0"
    r = t.r.to_numpy()
    g, p_ = r[r > 0].sum(), -r[r < 0].sum()
    tt = r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 1 and r.std(ddof=1) else 0
    return (f"n={len(r):4d} aciertos={np.mean(r > 0) * 100:5.1f}% PF={g / p_ if p_ else 99:5.2f} "
            f"R medio={r.mean():+.3f} total={r.sum():+7.1f}R t={tt:+5.2f}")


def main() -> int:
    m15, m5, cost = datos()
    dep = despliegue()
    p = ParamsPA(**dep["params"])
    pats = tuple(dep["patrones"])
    print(f"PA en BTCUSD · patrones desplegados {pats} · M5 de {m5.index[0]:%d-%b-%Y} a {m5.index[-1]:%d-%b-%Y}\n")

    sen = detectar(m15, p, patrones=pats)
    ent = entradas_con_retroceso(m5, sen, p)
    if not ent:
        print("sin entradas confirmadas en la ventana de M5")
        return 1

    base = tabla(simular(m5, [(i, s) for i, s, _ in ent], cost, p))
    tarde = pd.Series([r for _, _, r in ent])
    print("tardanza = cuanto se alejo la entrada del extremo de la señal, en ATR M15 (positiva = tarde):")
    print(f"  mediana {tarde.median():.2f} · media {tarde.mean():.2f} · "
          f"p75 {tarde.quantile(.75):.2f} · p90 {tarde.quantile(.9):.2f} · máx {tarde.max():.2f}")
    print(f"  la operación del 12-dic entró a 1,38 ATR\n")

    # la señal viaja en el mismo orden que las filas de `tabla`
    d = base.copy()
    d["tarde"] = [r for _, _, r in ent][:len(d)]
    print(f"{'tardanza':14} {'n':>5} {'aciertos':>9} {'R medio':>9} {'total R':>9}")
    bordes = [-99, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 99]
    etiquetas = ["hasta 0,50 ATR", "0,50-0,75", "0,75-1,00", "1,00-1,25", "1,25-1,50", "1,50-2,00", "más de 2,00"]
    for lo_, hi_, et in zip(bordes[:-1], bordes[1:], etiquetas):
        g = d[(d.tarde > lo_) & (d.tarde <= hi_)]
        if not len(g):
            continue
        print(f"{et:14} {len(g):>5} {np.mean(g.r > 0) * 100:>8.1f}% {g.r.mean():>+9.3f} {g.r.sum():>+9.1f}")

    print(f"\n{'regla':24} {'métricas'}")
    print(f"  {'sin tope (lo desplegado)':22} {met(base)}")
    for tope in TOPES:
        sub = [(i, s) for i, s, r in ent if r <= tope]
        if not sub:
            continue
        t = tabla(simular(m5, sub, cost, p))
        print(f"  {f'no entrar si > {tope:.2f} ATR':22} {met(t)}   {t.r.sum() - base.r.sum():+.1f}R")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
