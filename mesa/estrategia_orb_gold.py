"""Familia ORB_LON_GOLD — ruptura del rango asiatico (00-06) antes y durante la apertura de Londres (07-11) para GOLD.

Las horas son del SERVIDOR XM (Europe/Athens), no UTC: asi se valido en research/gold_lab, cuyo CSV viene
en hora de servidor aunque sus comentarios digan UTC. En UTC la regla no bate al azar (ADR-0025).

Validada en research/gold_lab/ (60,000 velas H1 XM, 10.2 anos, IS 60% / OOS 40% + confirmacion 25 anos):
- Solo compras sobre EMA100 H1 (shorts H1 destruyeron capital en las 5 familias probadas en GOLD).
- PF IS 1.473 / OOS 1.553, +184.26R, MaxDD 24.86R, R/DD 7.41, 74 golazos >=3R (~5.3 ops/mes).
- Meseta robusta 246/256 (96.1%), estres 1.5x spread OOS 1.506, percentil 100.0% vs azar.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd

TZ_SERVIDOR = ZoneInfo("Europe/Athens")
FAMILIA = "ORB_LON_GOLD"
SIMBOLOS_ACTIVOS = ("GOLD",)
VELAS_H1_MIN = 150


@dataclass(frozen=True)
class ParamsORB:
    asia_horas: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    min_velas_asia: int = 4
    londres_horas: tuple[int, ...] = (7, 8, 9, 10, 11)
    ema_tendencia: int = 100
    atr_n: int = 14
    sl_atr: float = 1.5
    be_r: float = 1.5
    be_buffer_r: float = 0.10
    trail_atr: float = 6.0
    tp_r: float = 12.0
    max_chase_atr: float = 2.0
    min_sl_spreads: float = 4.0
    max_hold_horas: int = 24
    riesgo_pct: float = 0.10
    max_edad_min: float = 15.0


@dataclass
class SenalORB:
    simbolo: str
    lado: int                   # siempre +1 (solo compras)
    t: pd.Timestamp             # vela H1 cerrada que disparo la senal
    dia: str                    # YYYY-MM-DD del servidor (max 1 disparo por dia)
    entrada: float
    stop: float
    tp: float
    atr: float
    dist_sl: float
    asian_high: float
    asian_low: float
    velas_asia: int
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


def _indice_servidor(idx: pd.Index) -> pd.DatetimeIndex:
    """Horas del servidor XM. Las velas de MT5 ya vienen asi (naive); solo se convierte si traen zona."""
    dt_idx = pd.DatetimeIndex(idx)
    return dt_idx.tz_convert(TZ_SERVIDOR).tz_localize(None) if dt_idx.tz is not None else dt_idx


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
    p: ParamsORB | None = None,
) -> tuple[SenalORB | None, str]:
    """Evalua la ultima vela H1 CERRADA sin lookahead para ruptura asiatica en Londres (solo compras)."""
    p = p or ParamsORB()
    sym = str(simbolo or "").strip().upper()
    if not simbolo_activo(sym):
        return None, f"simbolo {sym or '?'} fuera de {FAMILIA} ({', '.join(SIMBOLOS_ACTIVOS)})"

    min_velas = max(p.ema_tendencia + 5, p.atr_n + 5)
    if h1 is None or len(h1) < min_velas:
        n_act = 0 if h1 is None else len(h1)
        return None, f"faltan velas H1 ({n_act} de {min_velas})"

    idx = _indice_servidor(h1.index)
    t_srv = idx[-1]
    if pd.isna(t_srv):
        return None, "timestamp H1 invalido"

    t = h1.index[-1]
    dia = t_srv.strftime("%Y-%m-%d")
    usadas_set = usadas or set()
    clave_vela = f"{sym}|{t}"
    clave_dia = f"{sym}|{dia}"
    if str(t) in usadas_set or clave_vela in usadas_set or clave_dia in usadas_set:
        return None, f"ya evaluada/usada hoy ({dia}, 1 senal = 1 trade/dia)"

    hora = int(t_srv.hour)
    if hora not in p.londres_horas:
        return (
            None,
            f"fuera de ventana Londres ({hora:02d}; activa {min(p.londres_horas):02d}-{max(p.londres_horas):02d}, hora servidor)",
        )

    # Rango asiatico del MISMO dia (velas previas a la vela cerrada actual, 00:00-06:59)
    prev = idx[:-1]
    mask_asia = (
        prev.notna()
        & (prev.strftime("%Y-%m-%d") == dia)
        & prev.hour.isin(p.asia_horas)
    )
    asia_df = h1.iloc[:-1].loc[mask_asia]
    n_asia = len(asia_df)
    if n_asia < p.min_velas_asia:
        return (
            None,
            f"rango asiatico incompleto ({n_asia} de {p.min_velas_asia} velas H1 00-06 en {dia})",
        )

    asian_high = float(asia_df["high"].max())
    asian_low = float(asia_df["low"].min())

    c = h1["close"]
    cierre = float(c.iloc[-1])
    ema = float(c.ewm(span=p.ema_tendencia, adjust=False).mean().iloc[-1])
    a = atr(h1, p.atr_n)
    if a <= 0:
        return None, "ATR14 H1 no disponible"

    dist_sl = p.sl_atr * a
    sp = float(spread_px or 0.0)
    if sp > 0 and dist_sl < p.min_sl_spreads * sp:
        return (
            None,
            f"SL insuficiente vs spread ({dist_sl:,.5g} < {p.min_sl_spreads:g}x{sp:,.5g})",
        )

    if cierre <= asian_high:
        return (
            None,
            f"sin ruptura rango asiatico {dia} "
            f"(cierre {cierre:,.5g} <= max Asia {asian_high:,.5g}, min {asian_low:,.5g})",
        )

    if cierre <= ema:
        return (
            None,
            f"ruptura asiatica bloqueada contra EMA{p.ema_tendencia} ({cierre:,.5g} <= {ema:,.5g})",
        )

    chase = (cierre - asian_high) / a
    if p.max_chase_atr > 0 and chase > p.max_chase_atr:
        return (
            None,
            f"anti-chase ORB: exceso {chase:.2f} ATR > {p.max_chase_atr:g} ATR",
        )

    stop = cierre - dist_sl
    tp = cierre + p.tp_r * dist_sl
    mot = (
        f"ruptura max Asia {dia} ({cierre:,.5g} > {asian_high:,.5g}, "
        f"{n_asia}v Asia, {hora:02d}, EMA{p.ema_tendencia} {ema:,.5g}, chase {chase:.2f} ATR)"
    )
    return (
        SenalORB(
            simbolo=sym,
            lado=1,
            t=t,
            dia=dia,
            entrada=cierre,
            stop=stop,
            tp=tp,
            atr=a,
            dist_sl=dist_sl,
            asian_high=asian_high,
            asian_low=asian_low,
            velas_asia=n_asia,
            ema=ema,
            chase_atr=chase,
            motivo=mot,
        ),
        mot,
    )


def calcular_stop_gestion(
    entrada: float,
    lado: int,
    atr_entrada: float,
    dist_sl_inicial: float,
    sl_actual: float,
    mejor_precio: float,
    p: ParamsORB | None = None,
) -> tuple[float | None, str]:
    """Calcula el nuevo SL protector (BE en +1.5R con colchon +0.10R, y trailing 6.0 ATR H1).

    Siempre monotonico: nunca retrocede el SL actual. Devuelve (nuevo_sl | None, evento).
    """
    p = p or ParamsORB()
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
    ahora: datetime,
    p: ParamsORB | None = None,
) -> bool:
    """Devuelve True si la posicion alcanzo o supero max_hold_horas (24 h)."""
    p = p or ParamsORB()
    t_ent = _a_utc(ts_entrada_utc)
    t_aho = _a_utc(ahora)
    return (t_aho - t_ent).total_seconds() >= float(p.max_hold_horas) * 3600.0
