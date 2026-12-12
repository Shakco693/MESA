"""Catorce operaciones o una sola apuesta repetida catorce veces.

El 11-dic-2026 la Mesa abrio 14 posiciones: las 14 VENTA, en los cuatro instrumentos, y los cuatro
subieron ese dia (US100Cash +2,1 %, GOLD +1,5 %, BTCUSD +1,1 %, ETHUSD +0,3 %). Ninguna entrada era
mala por si sola; el problema es que no eran catorce apuestas independientes.

Se mide cuanto de esto es estructural y cuanto costaria limitarlo:
  base      lo desplegado: cada instrumento decide por su cuenta
  max_N     no abrir si ya hay N posiciones del MISMO lado en el conjunto de la cartera

El cupo se reparte por orden de llegada, igual que en vivo. Sobre los cuatro instrumentos a la vez,
con sus series alineadas en el tiempo.

Uso: python -m research.consenso.concentracion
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


def candidatas(sym):
    """Todas las entradas que el consenso daria en este instrumento, con su apertura, cierre y R."""
    h1 = cargar(ROOT / "data" / ARCH[sym])
    sen = senales(h1, VENTANA["H1"])
    cost = costes(sym)
    o, hi, lo = (h1[x].to_numpy(float) for x in ("open", "high", "low"))
    cl = h1.close.to_numpy(float)
    idx = h1.index
    out, libre_desde, ult_ent = [], 0, None
    for s in sen.itertuples():
        lado = 1 if s.comp > s.vent else -1 if s.vent > s.comp else 0
        fav, con = (s.comp, s.vent) if lado > 0 else (s.vent, s.comp)
        if not lado or fav < 35 or fav - con < 15 or s.i + 1 >= len(h1) or s.i + 1 < libre_desde:
            continue
        if lado * s.ext > consenso.MAX_PERSECUCION_ATR or s.atr <= 0:
            continue
        if ult_ent is not None and (idx[s.i + 1] - ult_ent) < pd.Timedelta(hours=consenso.ESPERA_H):
            continue
        j = s.i + 1
        e = o[j] + (cost.spread + cost.slip if lado > 0 else -cost.slip)
        riesgo = consenso.SL_ATR * s.atr
        sl, tp = e - lado * riesgo, e + lado * consenso.TP_ATR * s.atr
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
            res = (cl[k] + (0 if lado > 0 else cost.spread) - e) * lado / riesgo
        noches = (idx[k].normalize() - idx[j].normalize()).days
        sw = (cost.swap_largo if lado > 0 else cost.swap_corto) * noches
        out.append((idx[j], idx[k], sym, lado, res + min(sw, 0) / riesgo))
        libre_desde, ult_ent = k + 1, idx[j]
    return out


def cartera(cands, max_lado=None):
    """Recorre las candidatas en orden de apertura; si hay cupo de lado, se toma; si no, se descarta."""
    abiertas = []     # (cierre, lado)
    tomadas = []
    for t_in, t_out, sym, lado, r in cands:
        abiertas = [a for a in abiertas if a[0] > t_in]
        if max_lado is not None and sum(1 for a in abiertas if a[1] == lado) >= max_lado:
            continue
        abiertas.append((t_out, lado))
        tomadas.append((t_in, sym, lado, r))
    return tomadas


def met(t):
    r = np.array([x[3] for x in t])
    if not len(r):
        return "n=0"
    g, p = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = (np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max()
    return (f"n={len(r):4d} aciertos={np.mean(r > 0) * 100:5.1f}% PF={g / p if p else 99:5.2f} "
            f"R medio={r.mean():+.3f} total={r.sum():+7.1f}R caída={dd:5.1f}R")


def main() -> int:
    cands = []
    for sym in SIMBOLOS:
        c = candidatas(sym)
        print(f"  {sym:10} {len(c):4d} entradas")
        cands += c
    cands.sort(key=lambda x: x[0])

    # cuanto se solapa de verdad
    print("\n¿Cuántas posiciones del mismo lado llegan a coincidir?")
    base = cartera(cands)
    simul = []
    for t_in, sym, lado, r in base:
        n = sum(1 for t2, s2, l2, _ in base if l2 == lado and t2 <= t_in
                and any(c[0] == t2 and c[2] == s2 and c[1] > t_in for c in cands))
        simul.append(n)
    simul = np.array(simul)
    for k in (1, 2, 3, 4):
        print(f"  con {k}+ del mismo lado abiertas a la vez: {(simul >= k).mean() * 100:5.1f} % de las entradas")

    print(f"\n{'regla':28} {'métricas'}")
    print(f"  {'base (sin límite)':26} {met(base)}")
    for k in (1, 2, 3):
        t = cartera(cands, max_lado=k)
        d = sum(x[3] for x in t) - sum(x[3] for x in base)
        print(f"  {f'máx {k} del mismo lado':26} {met(t)}   {d:+.1f}R")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
