"""¿Con cuántos puntos del consenso conviene operar? Backtest del voto de Radar + Gráficos (Noticias y Sentimiento
no tienen histórico: votan neutral) sobre H1 histórico, con la MISMA regla que en vivo:
SL 1,5 ATR H1, TP 3 ATR, no persigue > 2,5 ATR de la EMA50 H1, 4 h entre entradas, una posición a la vez.
Solo velas cerradas: la señal de la vela i entra a la APERTURA de la i+1. Costes XM (spread + deslizamiento + swap aprox.).
Uso: python -m research.consenso.umbral US100Cash
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mesa import consenso  # noqa: E402
from mesa.strategy import VENTANA, Params, graficos, radar  # noqa: E402
from research.instrumentos.correr import costes  # noqa: E402
from research.oro.sim import cargar, remuestrear  # noqa: E402

ARCH = {"US100Cash": "us100cash_h1_multi.csv", "GOLD": "gold_h1_multi.csv", "EURUSD": "eurusd_h1_multi.csv",
        "BTCUSD": "btcusd_h1_multi.csv", "ETHUSD": "ethusd_h1_multi.csv"}
# ETHUSD se añadió el 10-dic-2026: el consenso lo opera desde que se bajó el suelo (ADR-0012) y se
# estaban midiendo solo dos de los cuatro instrumentos. 10,1 años descargados del bróker.


def senales_cache(sym: str, h1: pd.DataFrame, desde: int) -> pd.DataFrame:
    """`senales` guardado en disco. Recalcularlo cuesta minutos por instrumento y varios estudios
    necesitan exactamente la misma tabla; la clave incluye el tamaño y el ultimo instante de la serie,
    asi que si se amplia el historico el cache se invalida solo."""
    import pickle
    d = ROOT / "data" / "cache"
    d.mkdir(exist_ok=True)
    f = d / f"senales_{sym}_{len(h1)}_{h1.index[-1]:%Y%m%d%H}_{desde}.pkl"
    if f.exists():
        return pickle.loads(f.read_bytes())
    t = senales(h1, desde)
    f.write_bytes(pickle.dumps(t))
    return t


def senales(h1: pd.DataFrame, desde: int) -> pd.DataFrame:
    h4 = remuestrear(h1[["open", "high", "low", "close"]], "4h")
    d1 = remuestrear(h1[["open", "high", "low", "close"]], "1D")
    c4 = h4.index + pd.Timedelta(hours=4)
    cd = d1.index + pd.Timedelta(days=1)
    filas = []
    p = Params()
    for i in range(desde, len(h1)):
        t_cierre = h1.index[i] + pd.Timedelta(hours=1)
        v1 = h1.iloc[i - VENTANA["H1"] + 1:i + 1]
        k4 = int(np.searchsorted(c4.values, t_cierre.to_datetime64(), side="right"))
        kd = int(np.searchsorted(cd.values, t_cierre.to_datetime64(), side="right"))
        if k4 < VENTANA["H4"] or kd < 60:
            continue
        r = radar(v1, h4.iloc[k4 - VENTANA["H4"]:k4], d1.iloc[max(0, kd - VENTANA["D1"]):kd], p)
        g = graficos(v1, p)
        vs = consenso.votos(r, g, None, None, None, sent=(0, "sin histórico"))
        comp = sum(x.puntos for x in vs if x.lado > 0)
        vent = sum(x.puntos for x in vs if x.lado < 0)
        # `rup` y `bbx` se añadieron el 11-dic-2026 para poder medir si entrar CONTRA una ruptura
        # en marcha cuesta dinero (research/consenso/contradiccion.py). Son columnas nuevas: quien
        # solo use comp/vent/atr/ext sigue igual.
        filas.append((i, comp, vent, r.atr, r.ext_atr, g.ruptura, bool(g.bb_expansion)))
    return pd.DataFrame(filas, columns=["i", "comp", "vent", "atr", "ext", "rup", "bbx"])


def simular(h1, sen, umbral, margen, cost):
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
        sl, tp = e - lado * consenso.SL_ATR * s.atr, e + lado * consenso.TP_ATR * s.atr
        riesgo = consenso.SL_ATR * s.atr
        res, k = None, j
        for k in range(j, min(len(h1), j + 24 * 20)):          # máx. 20 días
            alto, bajo = (hi[k], lo[k]) if lado > 0 else (hi[k] + cost.spread, lo[k] + cost.spread)
            if (lado > 0 and bajo <= sl) or (lado < 0 and alto >= sl):
                res = -1.0 - cost.slip / riesgo
                break
            if (lado > 0 and alto >= tp) or (lado < 0 and bajo <= tp):
                res = (abs(tp - e)) / riesgo
                break
        if res is None:
            px = h1.close.iat[k] + (0 if lado > 0 else cost.spread)
            res = (px - e) * lado / riesgo
        noches = (idx[k].normalize() - idx[j].normalize()).days
        sw = (cost.swap_largo if lado > 0 else cost.swap_corto) * noches
        ops.append((idx[j], lado, res + min(sw, 0) / riesgo))
        libre_desde, ult_ent = k + 1, idx[j]
    return pd.DataFrame(ops, columns=["t", "lado", "r"])


def resumen(t):
    if not len(t):
        return "n=0"
    r = t.r.to_numpy()
    g, p = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = (np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max()
    return (f"n={len(r):4d}  aciertos={np.mean(r > 0) * 100:5.1f}%  PF={g / p if p else 99:5.2f}  "
            f"R medio={r.mean():+.3f}  total={r.sum():+7.1f} R  caída máx={dd:5.1f} R")


def main(argv):
    sym = argv[0] if argv else "US100Cash"
    h1 = cargar(ROOT / "data" / ARCH[sym])
    cost = costes(sym)
    sen = senales(h1, VENTANA["H1"])
    print(f"{sym} H1 {h1.index[0]:%Y-%m-%d} -> {h1.index[-1]:%Y-%m-%d}  ({len(sen)} velas evaluadas)")
    mitad = h1.index[len(h1) // 2]
    for umbral in (35, 40, 45, 50, 55, 60, 70):
        t = simular(h1, sen, umbral, consenso.MARGEN, cost)
        print(f"umbral {umbral}: TODO {resumen(t)}")
        print(f"            1ª mitad {resumen(t[t.t < mitad])}")
        print(f"            2ª mitad {resumen(t[t.t >= mitad])}")
        print(f"            ventas   {resumen(t[t.lado < 0])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
