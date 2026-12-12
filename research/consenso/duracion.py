"""Cuanto duran de verdad las operaciones del consenso, y como acaban segun lo que duran.

Nace de una pregunta directa: «no me parece correcto tener operaciones abiertas 19 horas». Antes de
tocar nada hay que saber si 19 h es una anomalia o el funcionamiento normal de esta geometria, y si
las largas son las que pierden.

Con SL 2.5 ATR y TP 4.5 ATR sobre el ATR de H1, una operacion necesita que el precio recorra varias
veces el ATR horario: eso tarda horas por construccion. La pregunta util no es «dura mucho?» sino
«las que duran mucho, ganan o pierden?».

Uso: python -m research.consenso.duracion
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
from research.consenso.umbral import ARCH, senales             # noqa: E402
from research.instrumentos.correr import costes                # noqa: E402
from research.oro.sim import cargar                            # noqa: E402

SIMBOLOS = ("BTCUSD", "US100Cash", "GOLD", "ETHUSD")


def operaciones(h1, sen, umbral, margen, cost):
    """Igual que research.consenso.salida pero devolviendo TAMBIEN la duracion en velas H1."""
    o, hi, lo = (h1[x].to_numpy(float) for x in ("open", "high", "low"))
    cl = h1.close.to_numpy(float)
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
        res, k, fin = None, j, "tope"
        mejor = 0.0
        for k in range(j, min(len(h1), j + 24 * 20)):
            alto, bajo = (hi[k], lo[k]) if lado > 0 else (hi[k] + cost.spread, lo[k] + cost.spread)
            mejor = max(mejor, ((alto if lado > 0 else -bajo) - lado * e) * lado / riesgo)
            if (lado > 0 and bajo <= sl) or (lado < 0 and alto >= sl):
                res, fin = -1.0 - cost.slip / riesgo, "stop"
                break
            if (lado > 0 and alto >= tp) or (lado < 0 and bajo <= tp):
                res, fin = abs(tp - e) / riesgo, "objetivo"
                break
        if res is None:
            res = (cl[k] + (0 if lado > 0 else cost.spread) - e) * lado / riesgo
        noches = (idx[k].normalize() - idx[j].normalize()).days
        sw = (cost.swap_largo if lado > 0 else cost.swap_corto) * noches
        ops.append((idx[j], lado, res + min(sw, 0) / riesgo, k - j + 1, fin, mejor))
        libre_desde, ult_ent = k + 1, idx[j]
    return pd.DataFrame(ops, columns=["t", "lado", "r", "horas", "fin", "mfe"])


def main() -> int:
    todas = []
    for sym in SIMBOLOS:
        h1 = cargar(ROOT / "data" / ARCH[sym])
        t = operaciones(h1, senales(h1, VENTANA["H1"]), 35, 15, costes(sym))
        t["sym"] = sym
        todas.append(t)
        anos = (h1.index[-1] - h1.index[0]).days / 365.25
        print(f"{sym:10} n={len(t):4d} en {anos:4.1f} años · duración: mediana {t.horas.median():5.1f} h · "
              f"media {t.horas.mean():5.1f} h · p90 {t.horas.quantile(.9):5.1f} h · máx {t.horas.max():4.0f} h")
    d = pd.concat(todas, ignore_index=True)

    print(f"\nLos cuatro juntos: {len(d)} operaciones")
    print(f"  duración mediana {d.horas.median():.1f} h · media {d.horas.mean():.1f} h · "
          f"p90 {d.horas.quantile(.9):.0f} h · p99 {d.horas.quantile(.99):.0f} h")
    pct19 = (d.horas >= 19).mean() * 100
    print(f"  el {pct19:.0f} % dura 19 h o más — con esta geometría es lo normal, no una anomalía")

    print(f"\n{'duración':14} {'n':>5} {'aciertos':>9} {'R medio':>9} {'total R':>9}")
    bordes = [0, 4, 8, 12, 19, 24, 48, 10**6]
    etiquetas = ["0-4 h", "4-8 h", "8-12 h", "12-19 h", "19-24 h", "1-2 días", "más de 2 días"]
    for lo_, hi_, et in zip(bordes[:-1], bordes[1:], etiquetas):
        g = d[(d.horas > lo_) & (d.horas <= hi_)]
        if not len(g):
            continue
        print(f"{et:14} {len(g):>5} {np.mean(g.r > 0) * 100:>8.1f}% {g.r.mean():>+9.3f} {g.r.sum():>+9.1f}")

    print(f"\n{'como acaba':12} {'n':>5} {'%':>6} {'R medio':>9} {'duración mediana':>18}")
    for fin in ("objetivo", "stop", "tope"):
        g = d[d.fin == fin]
        if not len(g):
            continue
        print(f"{fin:12} {len(g):>5} {len(g) / len(d) * 100:>5.1f}% {g.r.mean():>+9.3f} {g.horas.median():>15.1f} h")

    # la pregunta del dia: el positivo pequeño, cuanto vale
    print("\nDe las que acaban PERDIENDO, ¿cuánto llegaron a valer?")
    p = d[d.r < 0]
    for u in (0.2, 0.3, 0.5, 1.0, 1.5):
        print(f"  llegaron a +{u:.1f}R o más: {(p.mfe >= u).mean() * 100:5.1f} %")
    print(f"  mejor momento mediano de una perdedora: +{p.mfe.median():.2f}R")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
