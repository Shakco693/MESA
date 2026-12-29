"""Motor comun para las cinco familias candidatas. Ver PROTOCOLO.md.

Todas se miden con el MISMO ejecutor: entrada a la apertura de la vela siguiente a la señal, stop
inicial en ATR, trailing sobre el extremo alcanzado, tope de velas en posicion, spread real
descontado y una posicion a la vez. Si cada familia trajera su propia ejecucion, las diferencias
entre ellas podrian venir del ejecutor y no de la señal, que es la trampa clasica al comparar
estrategias.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except (AttributeError, ValueError):
    pass

from research.montecarlo.base import carga   # noqa: E402

SIMBOLOS = {"XAUUSD": "GOLD", "BTCUSD": "BTCUSD"}


def ejecutar(d: pd.DataFrame, lados: np.ndarray, sl_atr=1.5, trail=6.0, max_hold=120) -> pd.DataFrame:
    """`lados`: +1 compra, -1 venta, 0 nada, indexado por vela de SEÑAL (se entra en la siguiente).

    Devuelve una fila por operacion con entrada, salida y R. Una posicion a la vez: mientras una
    este viva, las señales nuevas se ignoran (es lo que hace la Mesa en vivo con un hueco por
    instrumento, y evita contar dos veces el mismo movimiento).
    """
    o, h, l, c = (d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy())
    atr, sp, idx = d.atr.to_numpy(), d.spread.to_numpy(), d.index
    n = len(d)
    out, i = [], 1
    while i < n - 1:
        lado = int(lados[i - 1])
        if lado == 0 or not np.isfinite(atr[i - 1]) or atr[i - 1] <= 0:
            i += 1
            continue
        a0 = atr[i - 1]
        rpx = sl_atr * a0
        if rpx <= 0:
            i += 1
            continue
        ent = o[i]
        stop = ent - lado * rpx
        ext = ent                       # extremo a favor alcanzado
        res, j = None, i
        for j in range(i, min(i + max_hold, n)):
            if lado > 0:
                if l[j] <= stop:
                    res = (stop - ent) / rpx
                    break
                ext = max(ext, h[j])
                stop = max(stop, ext - trail * a0)
            else:
                if h[j] >= stop:
                    res = (ent - stop) / rpx
                    break
                ext = min(ext, l[j])
                stop = min(stop, ext + trail * a0)
        if res is None:
            res = (c[j] - ent) * lado / rpx
        out.append(dict(t_ent=idx[i], t_sal=idx[j], lado=lado, r=res - sp[i] / rpx))
        i = j + 1
    return pd.DataFrame(out)


def caida(r: np.ndarray) -> float:
    eq = np.cumsum(r)
    return float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())


def t_stat(r: np.ndarray) -> float:
    if len(r) < 2 or not r.std(ddof=1):
        return 0.0
    return float(r.mean() / (r.std(ddof=1) / np.sqrt(len(r))))


def p_una_cola(t: float) -> float:
    from math import erfc, sqrt
    return 0.5 * erfc(t / sqrt(2))


def metricas(t: pd.DataFrame, anios: float) -> dict:
    if not len(t):
        return {"n": 0}
    r = t.sort_values("t_sal").r.to_numpy()
    g, p = r[r > 0].sum(), -r[r < 0].sum()
    return {"n": len(r), "ops_anio": len(r) / anios, "pf": g / p if p else 99.0,
            "acierto": float(np.mean(r > 0) * 100), "r_medio": float(r.mean()),
            "total": float(r.sum()), "caida": caida(r), "t": t_stat(r)}


def linea(nombre: str, m: dict) -> str:
    if not m.get("n"):
        return f"  {nombre:30} sin operaciones"
    return (f"  {nombre:30} n={m['n']:>5} {m['ops_anio']:>5.0f}/año PF={m['pf']:>5.2f} "
            f"acierto={m['acierto']:>5.1f}% R={m['r_medio']:>+6.3f} tot={m['total']:>+7.1f}R "
            f"caída={m['caida']:>6.1f}R t={m['t']:>+6.2f}")


# ------------------------------------------------------------------ indicadores
def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def datos(sym: str) -> tuple[pd.DataFrame, float]:
    d = carga(sym, "H1")
    d = d.dropna(subset=["atr", "ema200"]).copy()
    anios = (d.index[-1] - d.index[0]).days / 365.25
    return d, anios
