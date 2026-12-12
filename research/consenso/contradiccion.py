"""Entrar CONTRA una ruptura en marcha: ¿cuesta dinero?

Lo que se vio el 11-dic-2026. A las 10:00 y a las 11:00 la Mesa vendio US100Cash mientras su propio
agente de Graficos votaba COMPRA porque el precio «rompe el maximo de 20 velas H1», y a las 11:00
ademas «volatilidad en expansion acompañando la ruptura». Las dos acabaron en perdida.

No es casualidad de un dia: la aritmetica lo favorece. Los votos de tendencia del Radar (EMA50/200
en H1, H4 y D1) suman 35 puntos y miran al pasado; la ruptura del canal de 20 velas, que es lo que
esta ocurriendo AHORA, vale 15. Tres lecturas rezagadas tapan a una lectura en vivo.

Se miden tres reglas, sobre los cuatro instrumentos y ~10 años:
  base         lo desplegado hoy
  sin_ruptura  no entrar si la ruptura del canal de 20 velas va en nuestra contra
  sin_expan    no entrar si ademas la volatilidad se expande acompañandola (la señal mas fuerte)

Uso: python -m research.consenso.contradiccion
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


def simular(h1, sen, cost, regla=None, umbral=35, margen=15):
    """`regla`: None | 'sin_ruptura' | 'sin_expan'."""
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
        # --- la regla que se pone a prueba
        contra = getattr(s, "rup", 0) and getattr(s, "rup", 0) == -lado
        if regla == "sin_ruptura" and contra:
            continue
        if regla == "sin_expan" and contra and getattr(s, "bbx", False):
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
        ops.append(res + min(sw, 0) / riesgo)
        libre_desde, ult_ent = k + 1, idx[j]
    return np.array(ops)


def met(r):
    if not len(r):
        return "n=0"
    g, p = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = (np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max()
    t = r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 1 and r.std(ddof=1) else 0
    return (f"n={len(r):4d} aciertos={np.mean(r > 0) * 100:5.1f}% PF={g / p if p else 99:5.2f} "
            f"R medio={r.mean():+.3f} total={r.sum():+7.1f}R caída={dd:5.1f}R t={t:+5.2f}")


def main() -> int:
    acum = {}
    for sym in SIMBOLOS:
        h1 = cargar(ROOT / "data" / ARCH[sym])
        sen = senales(h1, VENTANA["H1"])
        cost = costes(sym)
        print(f"\n{sym}  ({(h1.index[-1] - h1.index[0]).days / 365.25:.1f} años)")
        base = simular(h1, sen, cost)
        print(f"  {'base (lo desplegado)':22} {met(base)}")
        for regla, et in (("sin_ruptura", "sin ruptura en contra"), ("sin_expan", "sin ruptura+expansión")):
            r = simular(h1, sen, cost, regla)
            print(f"  {et:22} {met(r)}   {r.sum() - base.sum():+.1f}R")
            acum.setdefault(regla, []).append(r)
        acum.setdefault("base", []).append(base)

    print("\n" + "=" * 92)
    print("LOS CUATRO JUNTOS")
    tot = {k: np.concatenate(v) for k, v in acum.items()}
    for k, et in (("base", "base (lo desplegado)"), ("sin_ruptura", "sin ruptura en contra"),
                  ("sin_expan", "sin ruptura+expansión")):
        d = tot[k].sum() - tot["base"].sum()
        print(f"  {et:22} {met(tot[k])}   {d:+.1f}R")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
