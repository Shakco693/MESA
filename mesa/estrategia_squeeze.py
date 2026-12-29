"""Familia SQUEEZE_H1 — compresión Bollinger + ruptura Donchian 12 H1 para BTCUSD y ETHUSD.

Validada en research/cripto_lab/lab_intradia_4fam.py (config B_SQZ|N12|BB_COMP|NONE|BOTH|RUN_22_55,
99,000 velas M15 / ~24,750 velas H1 por activo, IS 60% / OOS 40%, spreads reales XM, sin lookahead):
- BTCUSD: PF IS 1.142 / OOS 1.368 (1.5x spread 1.340, permutación p=0.030; M15 intravela OOS PF 1.225, +23.17R).
- ETHUSD: PF IS 1.247 / OOS 1.130 (1.5x spread 1.153; M15 intravela OOS PF 1.049, +5.26R).
- Opera compras y ventas al cierre de vela H1 tras compresión de volatilidad (BB width < mediana 50v en la vela previa).
- Gestión runner: SL = max(2.2 ATR14 H1, 4.0 * spread), BE +1.5R (+0.10R), Trail 5.5 ATR14 H1, TP 12R, max_hold 168 h.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd

FAMILIA = "SQUEEZE_H1"
SIMBOLOS_ACTIVOS = ("BTCUSD", "ETHUSD")
# No abren nuevas, diga lo que diga SQUEEZE_H1 en el .env (ADR-0028). Lo que ya esté abierto se sigue gestionando.
SIMBOLOS_PAUSADOS = ("BTCUSD", "ETHUSD")
VELAS_H1_MIN = 100


@dataclass(frozen=True)
class ParamsSQZ:
    donchian_n: int = 12
    bb_n: int = 20
    bb_std: float = 2.0
    bb_med_n: int = 50
    atr_n: int = 14
    sl_atr: float = 2.2
    be_r: float = 1.5
    be_buffer_r: float = 0.10
    trail_atr: float = 5.5
    tp_r: float = 12.0
    max_chase_atr: float = 2.0
    min_sl_spreads: float = 4.0
    max_hold_horas: int = 168
    riesgo_pct: float = 0.10
    max_edad_min: float = 15.0
    bloquear_contratendencia_h4: bool = True
    h4_adx_min: float = 20.0
    h4_ema_rapida: int = 20
    h4_ema_lenta: int = 50
    h4_adx_n: int = 14


@dataclass
class SenalSQZ:
    simbolo: str
    lado: int                   # +1 compra, -1 venta
    t: pd.Timestamp             # vela H1 cerrada que disparó la señal
    entrada: float
    stop: float
    tp: float
    atr: float
    dist_sl: float
    nivel_roto: float
    bb_width: float
    bb_width_med: float
    chase_atr: float
    motivo: str


def _a_utc(ts: datetime | str) -> datetime:
    if isinstance(ts, datetime):
        return ts.astimezone(timezone.utc) if ts.tzinfo is not None else ts.replace(tzinfo=timezone.utc)
    s = str(ts).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    return dt.astimezone(timezone.utc) if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def simbolo_activo(simbolo: str | None, simbolos_activos: tuple[str, ...] | list[str] | None = None) -> bool:
    activos = tuple(str(x).strip().upper() for x in (simbolos_activos if simbolos_activos is not None else SIMBOLOS_ACTIVOS))
    return str(simbolo or "").strip().upper() in activos


def atr(h1: pd.DataFrame, n: int = 14) -> float:
    """ATR(n) Wilder (ewm alpha=1/n, adjust=False), idéntico a lab_intradia_4fam.py."""
    h = h1["high"].astype(float).to_numpy()
    l = h1["low"].astype(float).to_numpy()
    c = h1["close"].astype(float).to_numpy()
    if len(c) < n:
        return 0.0
    prev_c = np.roll(c, 1)
    prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    v = float(pd.Series(tr).ewm(alpha=1.0 / float(n), adjust=False).mean().iloc[-1])
    return v if np.isfinite(v) and v > 0 else 0.0


def direccion_h4(h4: pd.DataFrame | None, p: ParamsSQZ | None = None) -> tuple[int, float]:
    """Dirección tendencial H4 (idéntica a lab_intradia_4fam.py):
    +1 si ADX14 >= h4_adx_min y EMA20 > EMA50; -1 si ADX14 >= h4_adx_min y EMA20 < EMA50; 0 si lateral/sin datos.
    """
    p = p or ParamsSQZ()
    min_h4 = max(p.h4_ema_lenta, p.h4_adx_n * 2)
    if h4 is None or len(h4) < min_h4:
        return 0, 0.0
    h = h4["high"].astype(float).to_numpy()
    l = h4["low"].astype(float).to_numpy()
    c = h4["close"].astype(float).to_numpy()
    prev_c = np.roll(c, 1)
    prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    up = h - np.roll(h, 1)
    up[0] = 0.0
    dn = np.roll(l, 1) - l
    dn[0] = 0.0
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    alpha = 1.0 / float(p.h4_adx_n)
    str_ = pd.Series(tr).ewm(alpha=alpha, adjust=False).mean().to_numpy()
    sp_ = pd.Series(pdm).ewm(alpha=alpha, adjust=False).mean().to_numpy()
    sm_ = pd.Series(mdm).ewm(alpha=alpha, adjust=False).mean().to_numpy()
    pdi = 100.0 * sp_ / np.where(str_ > 0, str_, 1e-9)
    mdi = 100.0 * sm_ / np.where(str_ > 0, str_, 1e-9)
    dx = 100.0 * np.abs(pdi - mdi) / np.where((pdi + mdi) > 0, pdi + mdi, 1e-9)
    adx_val = float(pd.Series(dx).ewm(alpha=alpha, adjust=False).mean().iloc[-1])
    if not np.isfinite(adx_val):
        return 0, 0.0
    sc = pd.Series(c)
    ema_r = float(sc.ewm(span=p.h4_ema_rapida, adjust=False).mean().iloc[-1])
    ema_l = float(sc.ewm(span=p.h4_ema_lenta, adjust=False).mean().iloc[-1])
    if adx_val >= p.h4_adx_min:
        if ema_r > ema_l:
            return 1, adx_val
        if ema_r < ema_l:
            return -1, adx_val
    return 0, adx_val


def evaluar(
    h1: pd.DataFrame,
    spread_px: float,
    simbolo: str,
    usadas: set | None = None,
    p: ParamsSQZ | None = None,
    simbolos_activos: tuple[str, ...] | list[str] | None = None,
    h4: pd.DataFrame | None = None,
) -> tuple[SenalSQZ | None, str]:
    """Evalúa la última vela H1 CERRADA sin lookahead.

    Devuelve (SenalSQZ, motivo) o (None, motivo).
    """
    p = p or ParamsSQZ()
    sym = str(simbolo or "").strip().upper()
    activos = tuple(str(x).strip().upper() for x in (simbolos_activos if simbolos_activos is not None else SIMBOLOS_ACTIVOS))
    if sym not in activos:
        return None, f"símbolo {sym or '?'} fuera de {FAMILIA} ({', '.join(activos)})"

    min_velas = max(p.donchian_n + 2, p.bb_n + p.bb_med_n + 2, p.atr_n + 5)
    if h1 is None or len(h1) < min_velas:
        n_act = 0 if h1 is None else len(h1)
        return None, f"faltan velas H1 ({n_act} de {min_velas})"

    t = h1.index[-1]
    usadas_set = usadas or set()
    clave_sym = f"{sym}|{t}"
    if str(t) in usadas_set or clave_sym in usadas_set:
        return None, f"vela H1 {t} ya evaluada (1 señal = 1 trade)"

    a = atr(h1, p.atr_n)
    if a <= 0:
        return None, "ATR14 H1 no disponible"

    # Compresión Bollinger en la vela INMEDIATAMENTE PREVIA a la ruptura (iloc[-2], sin lookahead)
    sc = h1["close"].astype(float)
    bb_mid = sc.rolling(p.bb_n).mean()
    bb_std = sc.rolling(p.bb_n).std()
    bb_width_s = (2.0 * p.bb_std * bb_std) / bb_mid
    bbw_prev = float(bb_width_s.iloc[-2])
    bbw_med_prev = float(bb_width_s.rolling(p.bb_med_n).median().iloc[-2])
    if not (np.isfinite(bbw_prev) and np.isfinite(bbw_med_prev) and bbw_med_prev > 0):
        return None, "BB width H1 no disponible"
    if not (bbw_prev < bbw_med_prev):
        return (
            None,
            f"sin compresión BB ({bbw_prev:.4f} >= mediana50 {bbw_med_prev:.4f})",
        )

    # Canal Donchian de las N velas H1 PREVIAS a la vela cerrada actual (sin lookahead)
    maximo = float(h1["high"].iloc[-(p.donchian_n + 1):-1].max())
    minimo = float(h1["low"].iloc[-(p.donchian_n + 1):-1].min())
    apertura = float(h1["open"].iloc[-1])
    cierre = float(sc.iloc[-1])

    sp = max(0.0, float(spread_px or 0.0))
    dist_sl = max(p.sl_atr * a, p.min_sl_spreads * sp)

    # Ruptura alcista con vela alcista (close > open)
    if cierre > maximo and cierre > apertura:
        chase = (cierre - maximo) / a
        if p.max_chase_atr > 0 and chase > p.max_chase_atr:
            return (
                None,
                f"anti-chase alcista: exceso {chase:.2f} ATR > {p.max_chase_atr:g} ATR",
            )
        if p.bloquear_contratendencia_h4 and h4 is not None:
            dir_h4, adx_h4 = direccion_h4(h4, p)
            if dir_h4 == -1:
                return (
                    None,
                    f"veto contratendencia H4: compra contra H4 bajista (ADX14={adx_h4:.1f}>={p.h4_adx_min:g})",
                )
        stop = cierre - dist_sl
        tp = cierre + p.tp_r * dist_sl
        mot = (
            f"squeeze BB ({bbw_prev:.4f}<{bbw_med_prev:.4f}) + ruptura máx {p.donchian_n}v H1 "
            f"({cierre:,.5g} > {maximo:,.5g}, chase {chase:.2f} ATR)"
        )
        return (
            SenalSQZ(
                simbolo=sym,
                lado=1,
                t=t,
                entrada=cierre,
                stop=stop,
                tp=tp,
                atr=a,
                dist_sl=dist_sl,
                nivel_roto=maximo,
                bb_width=bbw_prev,
                bb_width_med=bbw_med_prev,
                chase_atr=chase,
                motivo=mot,
            ),
            mot,
        )

    # Ruptura bajista con vela bajista (close < open)
    if cierre < minimo and cierre < apertura:
        chase = (minimo - cierre) / a
        if p.max_chase_atr > 0 and chase > p.max_chase_atr:
            return (
                None,
                f"anti-chase bajista: exceso {chase:.2f} ATR > {p.max_chase_atr:g} ATR",
            )
        if p.bloquear_contratendencia_h4 and h4 is not None:
            dir_h4, adx_h4 = direccion_h4(h4, p)
            if dir_h4 == 1:
                return (
                    None,
                    f"veto contratendencia H4: venta contra H4 alcista (ADX14={adx_h4:.1f}>={p.h4_adx_min:g})",
                )
        stop = cierre + dist_sl
        tp = cierre - p.tp_r * dist_sl
        mot = (
            f"squeeze BB ({bbw_prev:.4f}<{bbw_med_prev:.4f}) + ruptura mín {p.donchian_n}v H1 "
            f"({cierre:,.5g} < {minimo:,.5g}, chase {chase:.2f} ATR)"
        )
        return (
            SenalSQZ(
                simbolo=sym,
                lado=-1,
                t=t,
                entrada=cierre,
                stop=stop,
                tp=tp,
                atr=a,
                dist_sl=dist_sl,
                nivel_roto=minimo,
                bb_width=bbw_prev,
                bb_width_med=bbw_med_prev,
                chase_atr=chase,
                motivo=mot,
            ),
            mot,
        )

    return (
        None,
        f"comprimido BB ({bbw_prev:.4f}<{bbw_med_prev:.4f}) sin ruptura {p.donchian_n}v H1 "
        f"(cierre {cierre:,.5g} en [{minimo:,.5g}, {maximo:,.5g}])",
    )


def calcular_stop_gestion(
    entrada: float,
    lado: int,
    atr_entrada: float,
    dist_sl_inicial: float,
    sl_actual: float,
    mejor_precio: float,
    p: ParamsSQZ | None = None,
) -> tuple[float | None, str]:
    """Calcula el nuevo SL protector (BE en +1.5R con colchón +0.10R, y trailing 5.5 ATR H1).

    Siempre monotónico: nunca retrocede el SL actual. Devuelve (nuevo_sl | None, evento).
    """
    p = p or ParamsSQZ()
    dir_ = 1 if lado > 0 else -1
    if dist_sl_inicial <= 0 or atr_entrada <= 0:
        return None, ""

    avance_r = dir_ * (mejor_precio - entrada) / dist_sl_inicial
    sl_be: float | None = None
    if avance_r + 1e-9 >= p.be_r:
        sl_be = entrada + dir_ * (p.be_buffer_r * dist_sl_inicial)

    sl_trail = mejor_precio - dir_ * (p.trail_atr * atr_entrada)

    if dir_ > 0:
        if sl_be is not None and sl_be >= sl_trail:
            candidato, evento = sl_be, "BE"
        else:
            candidato, evento = sl_trail, ("TRAIL" if sl_be is None else "BE+TRAIL")
        if sl_actual > 0 and candidato <= sl_actual + 1e-9:
            return None, ""
        return float(candidato), evento
    else:
        if sl_be is not None and sl_be <= sl_trail:
            candidato, evento = sl_be, "BE"
        else:
            candidato, evento = sl_trail, ("TRAIL" if sl_be is None else "BE+TRAIL")
        if sl_actual > 0 and candidato >= sl_actual - 1e-9:
            return None, ""
        return float(candidato), evento


def expiro_tiempo(
    ts_entrada_utc: datetime | str,
    ahora_utc: datetime,
    p: ParamsSQZ | None = None,
) -> bool:
    """Devuelve True si la posición alcanzó o superó max_hold_horas (168 h = 7 días)."""
    p = p or ParamsSQZ()
    t_ent = _a_utc(ts_entrada_utc)
    t_aho = _a_utc(ahora_utc)
    return (t_aho - t_ent).total_seconds() >= float(p.max_hold_horas) * 3600.0
