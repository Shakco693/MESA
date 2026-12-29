"""¿Le sirve al CONSENSO mover el stop a la entrada al alcanzar +X R?

En DON esta pregunta ya tiene respuesta y es NO: las 14 variantes probadas pierden dinero (ADR-0005).
Pero DON y el consenso son estrategias distintas y la aritmetica no se traslada:

  DON       deja correr con trailing; su ganadora media vale +4,98 R. Cortar la cola la mata.
  CONSENSO  tiene objetivo FIJO en 2 R (TP_ATR/SL_ATR). Su ganadora vale 2 R como maximo, asi que
            proteger no puede quitarle una cola que no existe.

El 10-dic las ocho posiciones abiertas del consenso llegaron a sumar +183,90 USD y acabaron en
-241,46: 425,36 devueltos, porque esa familia NO TIENE GESTOR. De ahi la pregunta.

Uso: python -m research.consenso.break_even GOLD|US100Cash
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mesa import consenso                                      # noqa: E402
from mesa.strategy import VENTANA                              # noqa: E402
from research.consenso.umbral import ARCH, resumen, senales    # noqa: E402
from research.instrumentos.correr import costes                # noqa: E402
from research.oro.sim import cargar                            # noqa: E402


def simular_be(h1, sen, umbral, margen, cost, be_r=None):
    """Igual que umbral.simular pero con break-even opcional: al tocar +be_r el stop va a la entrada."""
    o, hi, lo = (h1[x].to_numpy(float) for x in ("open", "high", "low"))
    idx = h1.index
    ops, libre_desde, ult_ent = [], 0, None
    for s in sen.itertuples():
        lado = 1 if s.comp > s.vent else -1 if s.vent > s.comp else 0
        fav, con = (s.comp, s.vent) if lado > 0 else (s.vent, s.comp)
        if not lado or fav < umbral or fav - con < margen or s.i + 1 >= len(h1) or s.i + 1 < libre_desde:
            continue
        if lado * s.ext > consenso.MAX_PERSECUCION_ATR or s.atr <= 0:
            continue
        if ult_ent is not None and (idx[s.i + 1] - ult_ent) < pd.Timedelta(hours=consenso.ESPERA_H):
            continue
        j = s.i + 1
        e = o[j] + (cost.spread + cost.slip if lado > 0 else -cost.slip)
        riesgo = consenso.SL_ATR * s.atr
        sl, tp = e - lado * riesgo, e + lado * consenso.TP_ATR * s.atr
        en_be, res, k = False, None, j
        for k in range(j, min(len(h1), j + 24 * 20)):
            alto, bajo = (hi[k], lo[k]) if lado > 0 else (hi[k] + cost.spread, lo[k] + cost.spread)
            favorable = (alto - e) * lado if lado > 0 else (e - bajo)
            if be_r is not None and not en_be and favorable >= be_r * riesgo:
                sl, en_be = e, True                     # el stop se va a la entrada
            if (lado > 0 and bajo <= sl) or (lado < 0 and alto >= sl):
                res = (0.0 if en_be else -1.0) - cost.slip / riesgo
                break
            if (lado > 0 and alto >= tp) or (lado < 0 and bajo <= tp):
                res = abs(tp - e) / riesgo
                break
        if res is None:
            px = h1.close.iat[k] + (0 if lado > 0 else cost.spread)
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
    print(f"{sym} H1 {h1.index[0]:%Y-%m-%d} -> {h1.index[-1]:%Y-%m-%d} · umbral 35 (el desplegado)")
    base = simular_be(h1, sen, 35, 15, cost, be_r=None)
    print(f"  sin break-even      {resumen(base)}")
    for be in (0.3, 0.5, 0.8, 1.0, 1.5):
        t = simular_be(h1, sen, 35, 15, cost, be_r=be)
        dif = t.r.sum() - base.r.sum()
        print(f"  break-even a +{be:<4}R {resumen(t)}   {dif:+.1f} R")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
