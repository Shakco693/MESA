"""SWEEP_M15 para GOLD: SW20_CLOSE_H1M15 + RUNNER_ATR.
Replica research/sweep_golazo_lab/backtest_sweep_m15.py sobre velas cerradas.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

PATRON = "SWEEP_M15"
PERFIL = "sweep_runner_atr"
COMENTARIO = "mesa_agil_sweep"
SIMBOLOS = ("GOLD",)
VELAS_M15 = 400
LOOKBACK = 20
MIN_SW_ATR = 0.05
MAX_SW_ATR = 1.25
SL_BUF_ATR = 0.20
SPREAD_FLOOR = 0.35
SPREAD_CAP = 1.20
# El backtest filtra directamente la hora guardada en las velas (hora del servidor XM).
HORAS_BLOQUEO_SERVIDOR = (21, 22)
BE_R = 1.50
BE_BUFFER_R = 0.05
TRAIL_ATR = 2.50
TP_R = 12.0                 # MESA exige SL y TP; el TP lejano deja correr el runner.
MAX_VELAS = 192


def activo(sym) -> bool:
    return str(sym or "").strip().upper() in SIMBOLOS


def es_posicion(meta: dict, pos=None) -> bool:
    return (
        meta.get("perfil") == PERFIL
        or meta.get("patron") == PATRON
        or str(getattr(pos, "comment", "") or "").startswith(COMENTARIO)
    )


def ema_ultimo(arr, n: int) -> float:
    valores = pd.Series(np.asarray(arr, dtype=np.float64))
    return float(valores.ewm(span=n, adjust=False).mean().iloc[-1])


def atr_ultimo(df: pd.DataFrame, n: int = 14) -> float:
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    if len(c) < n:
        return float("nan")
    tr = np.empty_like(c)
    tr[0] = h[0] - l[0]
    tr[1:] = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
    v = float(np.mean(tr[:n]))
    for x in tr[n:]:
        v = (v * (n - 1) + float(x)) / n
    return v


def h1_causal(h1: pd.DataFrame, t) -> pd.DataFrame:
    """Mismas H1 que el backtest: la anterior a la H1 en la que abre la vela M15.
    De ese modo tampoco se usa una H1 que aun no haya cerrado."""
    t = pd.Timestamp(t)
    idx = h1.index
    if isinstance(idx, pd.DatetimeIndex) and not idx.empty:
        hasta = int(idx.searchsorted(t, side="right"))
        h1 = h1.iloc[:hasta]
        if h1.empty:
            return h1
        ultima = pd.Timestamp(h1.index[-1])
        # La ultima M15 de cada hora cierra a la vez que su H1. El backtest, con H1 desplazada
        # una vela respecto del inicio de la M15, sigue usando la H1 anterior.
        if ultima + pd.Timedelta(hours=1) > t and ultima + pd.Timedelta(hours=1) <= t + pd.Timedelta(minutes=15):
            return h1.iloc[:-1]
        return h1
    return h1


def detectar(m15: pd.DataFrame | None, h1: pd.DataFrame | None, spread: float, sym: str) -> dict | None:
    """Detecta el patron en la ultima vela M15 cerrada."""
    if not activo(sym):
        return None
    if m15 is None or len(m15) < 61 or h1 is None or len(h1) < 14:
        return None
    t = pd.Timestamp(m15.index[-1])
    if int(t.hour) in HORAS_BLOQUEO_SERVIDOR:
        return None

    vela = m15.iloc[-1]
    o, h, l, c = (float(vela[k]) for k in ("open", "high", "low", "close"))
    prev = m15.iloc[-(LOOKBACK + 1):-1]
    swh, swl = float(prev["high"].max()), float(prev["low"].min())
    # Descarte rapido antes de calcular indicadores.
    if not (h > swh or l < swl):
        return None

    hh = h1_causal(h1, t)
    if hh is None or len(hh) < 14:
        return None
    atr = atr_ultimo(m15, 14)
    atrh = atr_ultimo(hh, 14)
    if not (np.isfinite(atr) and atr > 0 and np.isfinite(atrh) and atrh > 0):
        return None

    sp = float(spread)
    if not np.isfinite(sp) or sp < 0:
        return None
    sp = float(np.clip(sp, SPREAD_FLOOR, SPREAD_CAP * 2.0))
    if (sp / atr) > 0.30 or sp > SPREAD_CAP:
        return None

    diff_h1 = ema_ultimo(hh["close"], 20) - ema_ultimo(hh["close"], 50)
    if not np.isfinite(diff_h1):
        return None
    e8 = ema_ultimo(m15["close"], 8)
    e20 = ema_ultimo(m15["close"], 20)
    allow_buy = diff_h1 >= 0.15 * atrh and e8 > e20
    allow_sell = diff_h1 <= -0.15 * atrh and e8 < e20
    rng = max(h - l, 1e-9)
    if not (np.isfinite(swh) and np.isfinite(swl)):
        return None

    if allow_sell:
        sw_dist = h - swh
        if MIN_SW_ATR * atr <= sw_dist <= MAX_SW_ATR * atr:
            upper_wick = h - max(o, c)
            if (c < swh) and ((c < o) or (upper_wick >= 0.35 * rng)):
                sl = h + SL_BUF_ATR * atr
                if (sl - c) < 0.50 * atr:
                    sl = c + 0.50 * atr
                return dict(t=m15.index[-1], lado=-1, stop=float(sl), atr_m15=atr, atr_h1=atrh,
                            nivel=swh, barrido_atr=float(sw_dist / atr))

    if allow_buy:
        sw_dist = swl - l
        if MIN_SW_ATR * atr <= sw_dist <= MAX_SW_ATR * atr:
            lower_wick = min(o, c) - l
            if (c > swl) and ((c > o) or (lower_wick >= 0.35 * rng)):
                sl = l - SL_BUF_ATR * atr
                if (c - sl) < 0.50 * atr:
                    sl = c - 0.50 * atr
                return dict(t=m15.index[-1], lado=1, stop=float(sl), atr_m15=atr, atr_h1=atrh,
                            nivel=swl, barrido_atr=float(sw_dist / atr))
    return None


def ajustar_ejecucion(lado: int, stop: float, bid: float, ask: float):
    """Distancia desde el precio ejecutable hasta el SL estructural absoluto."""
    precio = float(ask) if lado > 0 else float(bid)
    return (precio - float(stop)) * lado


def evaluar(m15, h1, precio_actual: float, spread: float, sym: str, usadas: set[str]):
    from . import estrategia_agil as agil

    if not activo(sym) or m15 is None or len(m15) == 0:
        return None, ""
    t = m15.index[-1]
    if f"{sym}|{t}" in (usadas or set()):
        return None, ""
    d = detectar(m15, h1, spread, sym)
    if d is None:
        return None, ""
    lado, stop, atr = d["lado"], d["stop"], d["atr_m15"]
    precio = float(precio_actual)
    c = float(m15["close"].iloc[-1])
    avance = lado * (precio - c) / atr
    if avance > agil.MAX_MOV_ATR:
        return None, f"tarde: {PATRON} ya movio {avance:.2f} ATR M15 (max {agil.MAX_MOV_ATR:.2f})"
    if avance < -agil.MAX_RETROCESO_ATR:
        return None, f"invalidada: {PATRON} retrocedio {-avance:.2f} ATR M15 en contra"
    sp = max(float(spread), 0.0)
    riesgo = ajustar_ejecucion(lado, stop, precio, precio + sp)
    if not math.isfinite(riesgo) or riesgo <= max(sp * 1.5, 1e-9):
        return None, f"invalidada: {PATRON} precio demasiado cerca del SL estructural o mas alla"
    reg = agil.clasificar_regimen_h1(h1_causal(h1, t))
    calidad = (
        agil.CALIDAD_APLUS
        if reg.regimen == agil.REGIMEN_TENDENCIA and reg.atr_ratio >= 1.0
        else agil.CALIDAD_ESTANDAR
    )
    zona = "minimo" if lado > 0 else "maximo"
    motivo = (
        f"barrido del {zona} de {LOOKBACK} velas M15 ({d['nivel']:,.5g}) "
        f"por {d['barrido_atr']:.2f} ATR y cierre de rechazo; H1/M15 alineados"
    )
    sig = agil.SenalAgil(
        t=t, lado=lado, patron=PATRON, entrada=precio, stop=stop,
        # El TP se recalcula en la ejecucion desde el precio real; aqui debe superar el minimo R:R.
        tp=precio + lado * TP_R * riesgo,
        atr_m15=atr, motivo=motivo, regimen=reg.regimen, calidad=calidad,
        h1_alineado=True, atr_h1=d["atr_h1"],
    )
    return sig, f"{PATRON} {'COMPRA' if lado > 0 else 'VENTA'} [{calidad} | {reg.regimen}]"


def calcular_trailing(
    lado: int, entrada: float, dist_r: float, mejor: float, max_r: float,
    atr_m15: float, sl_actual: float, precio_actual: float, be_activo: bool = False,
    dist_min: float = 0.0,
) -> tuple[float | None, str | None, bool]:
    if lado not in (1, -1) or dist_r <= 0:
        return None, None, be_activo
    be_activo = bool(be_activo or max_r >= BE_R)
    if not be_activo:
        return None, None, False
    cands = [(float(entrada) + lado * BE_BUFFER_R * float(dist_r), "be_sweep")]
    if np.isfinite(atr_m15) and atr_m15 > 0:
        cands.append((float(mejor) - lado * TRAIL_ATR * float(atr_m15), "trailing_sweep_atr"))
    validos = []
    for cand, fuente in cands:
        mejora = sl_actual <= 0 or (cand - sl_actual) * lado > 1e-9
        ejecutable = (precio_actual - cand) * lado > max(float(dist_min), 0.0)
        if mejora and ejecutable:
            validos.append((float(cand), fuente))
    if not validos:
        return None, None, be_activo
    mejor_cand = max(validos, key=lambda z: z[0] * lado)
    return mejor_cand[0], mejor_cand[1], be_activo
