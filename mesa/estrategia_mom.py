"""Familia MOM_H1 — ruptura bidireccional Donchian 30 H1 + filtro EMA100 H1 para BTCUSD y ETHUSD.

Validada en research/cripto_lab/ (49,140 velas H1 por activo, 2021-2026, IS 60% / OOS 40%, spreads reales XM):
- BTCUSD: PF IS 1.210 / OOS 1.184, +98.25R, MaxDD 25.50R, 69 golazos >=3R (~11.8 trades/mes).
- ETHUSD: PF IS 1.236 / OOS 1.200, +108.05R, MaxDD 43.21R, 76 golazos >=3R (~11.8 trades/mes).
- Opera compras y ventas sin exigir H4 tendencial (~40% de sus entradas ocurren con H4 lateral).
- NO aplica filtro spread/ATR <= 0.15 (en cripto corta rupturas desde compresión); usa solo el piso natural
  dist_sl >= 4.0 * spread_px y el max_spread del instrumento.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import pandas as pd

FAMILIA = "MOM_H1"
SIMBOLOS_ACTIVOS = ("BTCUSD", "ETHUSD", "GOLD")
SOLO_COMPRAS_SIMBOLOS = ("GOLD",)
# No abren nuevas (ADR-0028). `evaluar` los sigue midiendo y el runner sigue gestionando lo que ya esté abierto.
SIMBOLOS_PAUSADOS = ("ETHUSD", "GOLD")
HORAS_BLOQUEADAS_UTC: dict[str, tuple[int, ...]] = {"GOLD": (20, 21, 22, 23)}
VELAS_H1_MIN = 150


@dataclass(frozen=True)
class ParamsMOM:
    donchian_n: int = 30
    ema_tendencia: int = 100
    atr_n: int = 14
    sl_atr: float = 2.2
    be_r: float = 1.5
    be_buffer_r: float = 0.10
    trail_atr: float = 6.0
    tp_r: float = 12.0
    max_chase_atr: float = 2.0
    min_sl_spreads: float = 4.0
    max_hold_horas: int = 168
    riesgo_pct: float = 0.10
    max_edad_min: float = 15.0


@dataclass
class SenalMOM:
    simbolo: str
    lado: int                   # +1 compra, -1 venta
    t: pd.Timestamp             # vela H1 cerrada que disparó la señal
    entrada: float
    stop: float
    tp: float
    atr: float
    dist_sl: float
    nivel_roto: float
    ema: float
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


def _hora_utc(ts, tz_velas=None) -> int:
    t = pd.Timestamp(ts)
    if t.tzinfo is not None:
        return int(t.tz_convert("UTC").hour)
    if tz_velas is not None:
        loc = t.tz_localize(tz_velas, ambiguous="NaT", nonexistent="shift_forward")
        if not pd.isna(loc):
            return int(loc.tz_convert("UTC").hour)
    return int(t.hour)


def simbolo_activo(simbolo: str | None) -> bool:
    return str(simbolo or "").strip().upper() in SIMBOLOS_ACTIVOS


def atr(h1: pd.DataFrame, n: int = 14) -> float:
    h, l, c = h1["high"], h1["low"], h1["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    v = float(tr.rolling(n).mean().iloc[-1])
    return v if v == v and v > 0 else 0.0


def evaluar(
    h1: pd.DataFrame,
    spread_px: float,
    simbolo: str,
    usadas: set | None = None,
    p: ParamsMOM | None = None,
    tz_velas=None,
) -> tuple[SenalMOM | None, str]:
    """Evalúa la última vela H1 CERRADA sin lookahead.

    Devuelve (SenalMOM, motivo) o (None, motivo).
    """
    p = p or ParamsMOM()
    sym = str(simbolo or "").strip().upper()
    if not simbolo_activo(sym):
        return None, f"símbolo {sym or '?'} fuera de {FAMILIA} ({', '.join(SIMBOLOS_ACTIVOS)})"

    min_velas = max(p.donchian_n + 2, p.ema_tendencia + 5, p.atr_n + 5)
    if h1 is None or len(h1) < min_velas:
        n_act = 0 if h1 is None else len(h1)
        return None, f"faltan velas H1 ({n_act} de {min_velas})"

    t = h1.index[-1]
    usadas_set = usadas or set()
    clave_sym = f"{sym}|{t}"
    if str(t) in usadas_set or clave_sym in usadas_set:
        return None, f"vela H1 {t} ya evaluada (1 señal = 1 trade)"

    horas_bloq = HORAS_BLOQUEADAS_UTC.get(sym, ())
    if horas_bloq:
        hora_utc = _hora_utc(t, tz_velas=tz_velas)
        if hora_utc in horas_bloq:
            return None, f"hora muerta {sym} ({hora_utc:02d} UTC bloqueada en {FAMILIA})"

    c = h1["close"]
    cierre = float(c.iloc[-1])
    ema = float(c.ewm(span=p.ema_tendencia, adjust=False).mean().iloc[-1])
    a = atr(h1, p.atr_n)
    if a <= 0:
        return None, "ATR14 H1 no disponible"

    # Canal Donchian de las N velas H1 PREVIAS a la vela cerrada actual (sin lookahead)
    maximo = float(h1["high"].iloc[-(p.donchian_n + 1):-1].max())
    minimo = float(h1["low"].iloc[-(p.donchian_n + 1):-1].min())

    dist_sl = p.sl_atr * a
    sp = float(spread_px or 0.0)
    if sp > 0 and dist_sl < p.min_sl_spreads * sp:
        return (
            None,
            f"SL insuficiente vs spread ({dist_sl:,.5g} < {p.min_sl_spreads:g}×{sp:,.5g})",
        )

    # Ruptura alcista
    if cierre > maximo:
        if cierre <= ema:
            return (
                None,
                f"ruptura alcista bloqueada contra EMA{p.ema_tendencia} ({cierre:,.5g} <= {ema:,.5g})",
            )
        chase = (cierre - maximo) / a
        if p.max_chase_atr > 0 and chase > p.max_chase_atr:
            return (
                None,
                f"anti-chase alcista: exceso {chase:.2f} ATR > {p.max_chase_atr:g} ATR",
            )
        stop = cierre - dist_sl
        tp = cierre + p.tp_r * dist_sl
        mot = (
            f"ruptura máx {p.donchian_n}v H1 ({cierre:,.5g} > {maximo:,.5g}, "
            f"EMA{p.ema_tendencia} {ema:,.5g}, chase {chase:.2f} ATR)"
        )
        return (
            SenalMOM(
                simbolo=sym,
                lado=1,
                t=t,
                entrada=cierre,
                stop=stop,
                tp=tp,
                atr=a,
                dist_sl=dist_sl,
                nivel_roto=maximo,
                ema=ema,
                chase_atr=chase,
                motivo=mot,
            ),
            mot,
        )

    # Ruptura bajista
    if cierre < minimo:
        if sym in SOLO_COMPRAS_SIMBOLOS:
            return (
                None,
                f"{sym} solo compras en {FAMILIA} (ruptura bajista {cierre:,.5g} < {minimo:,.5g} ignorada)",
            )
        if cierre >= ema:
            return (
                None,
                f"ruptura bajista bloqueada contra EMA{p.ema_tendencia} ({cierre:,.5g} >= {ema:,.5g})",
            )
        chase = (minimo - cierre) / a
        if p.max_chase_atr > 0 and chase > p.max_chase_atr:
            return (
                None,
                f"anti-chase bajista: exceso {chase:.2f} ATR > {p.max_chase_atr:g} ATR",
            )
        stop = cierre + dist_sl
        tp = cierre - p.tp_r * dist_sl
        mot = (
            f"ruptura mín {p.donchian_n}v H1 ({cierre:,.5g} < {minimo:,.5g}, "
            f"EMA{p.ema_tendencia} {ema:,.5g}, chase {chase:.2f} ATR)"
        )
        return (
            SenalMOM(
                simbolo=sym,
                lado=-1,
                t=t,
                entrada=cierre,
                stop=stop,
                tp=tp,
                atr=a,
                dist_sl=dist_sl,
                nivel_roto=minimo,
                ema=ema,
                chase_atr=chase,
                motivo=mot,
            ),
            mot,
        )

    return (
        None,
        f"sin ruptura Donchian {p.donchian_n} H1 "
        f"(cierre {cierre:,.5g} en [{minimo:,.5g}, {maximo:,.5g}], EMA{p.ema_tendencia} {ema:,.5g})",
    )


def calcular_stop_gestion(
    entrada: float,
    lado: int,
    atr_entrada: float,
    dist_sl_inicial: float,
    sl_actual: float,
    mejor_precio: float,
    p: ParamsMOM | None = None,
) -> tuple[float | None, str]:
    """Calcula el nuevo SL protector (BE en +1.5R con colchón +0.10R, y trailing 6.0 ATR H1).

    Siempre monotónico: nunca retrocede el SL actual. Devuelve (nuevo_sl | None, evento).
    """
    p = p or ParamsMOM()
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
    p: ParamsMOM | None = None,
) -> bool:
    """Devuelve True si la posición alcanzó o superó max_hold_horas (168 h = 7 días)."""
    p = p or ParamsMOM()
    t_ent = _a_utc(ts_entrada_utc)
    t_aho = _a_utc(ahora_utc)
    return (t_aho - t_ent).total_seconds() >= float(p.max_hold_horas) * 3600.0
