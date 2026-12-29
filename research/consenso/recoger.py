"""El AGENTE QUE RECOGE: deja correr mientras gana, recoge cuando empieza a retroceder.

Idea del usuario, con sus palabras: «un agente que este observando; si ve que va ganando espera, si ve
que gana pero comienza a retroceder, recoge». Es lo que ha estado haciendo a mano, y sus 42
operaciones reales del 10-dic dicen que multiplica el resultado por 3,7.

Pero 42 operaciones no deciden nada. La salida por TIEMPO salia como la mejor en esa misma muestra
—triplicaba— y sobre 10 anios pierde cinco veces mas (-396,9 R frente a -82,9 en Oro). Por eso esto
se mide igual antes de desplegarlo.

La regla: se arma cuando la ganancia alcanza `minimo` R; a partir de ahi sigue al maximo y cierra si
devuelve `devolucion` de lo ganado. No es break-even (que solo protege el cero) ni objetivo fijo (que
no se adapta): recoge EN PROPORCION a lo que el mercado dio.

Uso: python -m research.consenso.recoger GOLD|US100Cash
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mesa import consenso                                      # noqa: E402
from mesa.strategy import VENTANA                              # noqa: E402
from research.consenso.umbral import ARCH, resumen, senales    # noqa: E402
from research.instrumentos.correr import costes                # noqa: E402
from research.oro.sim import cargar                            # noqa: E402


def simular_recoger(h1, sen, umbral, margen, cost, minimo=None, devolucion=0.5):
    """`minimo`: R a partir del cual el agente vigila. None = sin agente (base)."""
    o, hi, lo = (h1[x].to_numpy(float) for x in ("open", "high", "low"))
    cl = h1.close.to_numpy(float)
    idx = h1.index
    ops, libre_desde, ult_ent = [], 0, None
    for s in sen.itertuples():
        lado = 1 if s.comp > s.vent else -1 if s.vent > s.comp else 0
        fav_, con_ = (s.comp, s.vent) if lado > 0 else (s.vent, s.comp)
        if not lado or fav_ < umbral or fav_ - con_ < margen or s.i + 1 >= len(h1) or s.i + 1 < libre_desde:
            continue
        if lado * s.ext > consenso.MAX_PERSECUCION_ATR or s.atr <= 0:
            continue
        if ult_ent is not None and (idx[s.i + 1] - ult_ent) < pd.Timedelta(hours=consenso.ESPERA_H):
            continue
        j = s.i + 1
        e = o[j] + (cost.spread + cost.slip if lado > 0 else -cost.slip)
        riesgo = consenso.SL_ATR * s.atr
        sl, tp = e - lado * riesgo, e + lado * consenso.TP_ATR * s.atr
        pico, armado, res, k = 0.0, False, None, j
        for k in range(j, min(len(h1), j + 24 * 20)):
            alto, bajo = (hi[k], lo[k]) if lado > 0 else (hi[k] + cost.spread, lo[k] + cost.spread)
            # peor y mejor de la vela, en R
            peor = ((bajo - e) if lado > 0 else (e - alto)) / riesgo
            mejor = ((alto - e) if lado > 0 else (e - bajo)) / riesgo
            if not armado and peor <= -1.0:
                res = -1.0 - cost.slip / riesgo
                break
            pico = max(pico, mejor)
            if minimo is not None and pico >= minimo:
                armado = True
            if armado:
                umbral_salida = pico * (1.0 - devolucion)
                if peor <= umbral_salida:                    # retrocedió: se recoge
                    res = umbral_salida - cost.slip / riesgo
                    break
            if mejor >= consenso.TP_ATR / consenso.SL_ATR:
                res = consenso.TP_ATR / consenso.SL_ATR
                break
            if armado and peor <= -1.0:                      # por si el pico no llegó al mínimo
                res = -1.0 - cost.slip / riesgo
                break
        if res is None:
            px = cl[k] + (0 if lado > 0 else cost.spread)
            res = (px - e) * lado / riesgo
        noches = (idx[k].normalize() - idx[j].normalize()).days
        sw = (cost.swap_largo if lado > 0 else cost.swap_corto) * noches
        ops.append((idx[j], lado, res + min(sw, 0) / riesgo))
        libre_desde, ult_ent = k + 1, idx[j]
    return pd.DataFrame(ops, columns=["t", "lado", "r"])


def main(argv):
    sym = argv[0] if argv else "GOLD"
    h1 = cargar(ROOT / "data" / ARCH[sym])
    cost = costes(sym)
    sen = senales(h1, VENTANA["H1"])
    print(f"{sym} · umbral 35 · SL {consenso.SL_ATR} / TP {consenso.TP_ATR} ATR")
    base = simular_recoger(h1, sen, 35, 15, cost, minimo=None)
    print(f"  {'sin agente (actual)':34} {resumen(base)}")
    for mn in (0.2, 0.3, 0.5, 0.8):
        for dv in (0.25, 0.40, 0.50):
            t = simular_recoger(h1, sen, 35, 15, cost, minimo=mn, devolucion=dv)
            print(f"  {'vigila desde +'+str(mn)+' R, recoge al -'+str(int(dv*100))+'%':34} "
                  f"{resumen(t)}   {t.r.sum()-base.r.sum():+.1f} R")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
