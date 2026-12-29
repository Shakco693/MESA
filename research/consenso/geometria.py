"""¿Estan bien el stop y el objetivo del CONSENSO?

El 10-dic las ocho posiciones de Oro y Nasdaq se cerraron por stop entre las 07:20 y las 08:37 y
DESPUES el mercado hizo lo que la señal predecia: llegaron a +0,61 y +1,22 R una vez fuera. Ninguna
alcanzo su TP.

La geometria actual es SL 1,5 ATR (= 1 R) y TP 3,0 ATR (= 2 R). Si los movimientos de estos mercados
miden ~1 R, el stop esta dentro del ruido y el objetivo fuera del alcance. Esto lo mide.

Uso: python -m research.consenso.geometria GOLD|US100Cash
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


def simular_geo(h1, sen, umbral, margen, cost, sl_atr, tp_atr):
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
        riesgo = sl_atr * s.atr
        sl, tp = e - lado * riesgo, e + lado * tp_atr * s.atr
        res, k = None, j
        for k in range(j, min(len(h1), j + 24 * 20)):
            alto, bajo = (hi[k], lo[k]) if lado > 0 else (hi[k] + cost.spread, lo[k] + cost.spread)
            if (lado > 0 and bajo <= sl) or (lado < 0 and alto >= sl):
                res = -1.0 - cost.slip / riesgo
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
    print(f"{sym} · umbral 35 · {h1.index[0]:%Y-%m}  ->  {h1.index[-1]:%Y-%m}")
    print(f"{'SL(ATR)':>8} {'TP(ATR)':>8} {'RR':>5}  resultado")
    for sl_atr in (1.5, 2.0, 2.5, 3.0):
        for tp_atr in (1.5, 2.0, 3.0, 4.5):
            t = simular_geo(h1, sen, 35, 15, cost, sl_atr, tp_atr)
            marca = "  <-- actual" if (sl_atr, tp_atr) == (1.5, 3.0) else ""
            print(f"{sl_atr:>8} {tp_atr:>8} {tp_atr/sl_atr:>5.2f}  {resumen(t)}{marca}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
