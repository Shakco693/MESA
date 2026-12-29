"""Familia PA (acción del precio) — research/pa/PROTOCOLO.md.

El MISMO código detecta las señales en la investigación y en vivo (paridad). Solo velas CERRADAS:
la señal de la vela M15 j usa datos hasta su cierre; la confirmación M5 usa velas M5 cerradas después de ese cierre.
Los detectores son genéricos (cualquier símbolo); los parámetros de costes vienen de fuera.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from research.oro.sim import atr, ema, remuestrear

PATRONES = ("RR", "BL", "EP", "IB")
# ACTIVA = aprobó el protocolo. EXPERIMENTAL = el usuario pidió operarla en demo SIN haber aprobado (2026-12-06, opción 1:
# TP con R:R efectivo >= 1,52 y Escéptico sin cambios); regla de corte por patrón en mesa/vigilancia.py. Otro = SOMBRA.
ESTADOS_OPERA = ("ACTIVA", "EXPERIMENTAL")
NOMBRE = {"RR": "ruptura y retesteo", "BL": "barrida de liquidez", "EP": "envolvente/pin bar en zona clave",
          "IB": "inside bar breakout"}
DESPLIEGUE = Path(__file__).resolve().parent.parent / "research" / "pa" / "despliegue.json"


@dataclass(frozen=True)
class ParamsPA:
    n: int = 20                  # velas M15 del extremo
    atr_n: int = 14
    ret_tol: float = 0.2         # tolerancia del retesteo (ATR)
    ret_max: int = 8             # velas para el retesteo
    margen_sl: float = 0.1       # margen del stop tras la estructura (ATR)
    sl_min_atr: float = 1.0
    sl_max_atr: float = 3.0
    tp_r: float = 1.5
    tp_min_spreads: float = 3.0
    be_r: float = 1.0
    max_horas: float = 8.0
    confirm_m5: int = 3
    rr_ef_min: float = 0.0       # >0: TP lo bastante lejos para que el R:R EFECTIVO (con spread) del Escéptico sea >= esto


@dataclass
class SenalPA:
    patron: str
    lado: int
    t: pd.Timestamp              # APERTURA de la vela M15 de señal (cierra en t + 15 min)
    cierre: float
    stop: float
    atr: float
    motivo: str
    evidencias: list = field(default_factory=list)
    t_confirm: object = None       # APERTURA de la vela M5 que confirmó (la regla anti-entrada tardía la fecha ahí)


def tendencia_h1(m15: pd.DataFrame) -> np.ndarray:
    """Signo EMA50−EMA200 de la última H1 CERRADA al cierre de cada vela M15."""
    h1 = remuestrear(m15[["open", "high", "low", "close"]], "1h")
    t = np.sign(ema(h1.close, 50) - ema(h1.close, 200)).to_numpy().copy()
    t[:200] = 0
    pos = np.searchsorted((h1.index + pd.Timedelta(hours=1)).values,
                          (m15.index + pd.Timedelta(minutes=15)).values, side="right") - 1
    return np.where(pos >= 0, t[np.clip(pos, 0, None)], 0).astype(int)


def detectar(m15: pd.DataFrame, p: ParamsPA = ParamsPA(), patrones=PATRONES, desde: int = 0) -> list[SenalPA]:
    """Todas las señales (a favor de la tendencia H1) en velas j >= desde."""
    o, h, l, c = (m15[x].to_numpy(dtype=float) for x in ("open", "high", "low", "close"))
    idx, n = m15.index, len(m15)
    at = atr(m15, p.atr_n).to_numpy()
    tend = tendencia_h1(m15)
    hh = pd.Series(h).rolling(p.n).max().shift().to_numpy()      # máximo de las N anteriores (sin j)
    ll = pd.Series(l).rolling(p.n).min().shift().to_numpy()
    out: list[SenalPA] = []

    def add(pat, j, lado, stop, motivo, ev):
        a = at[j]
        stop = min(stop, c[j] - p.sl_min_atr * a) if lado > 0 else max(stop, c[j] + p.sl_min_atr * a)
        if abs(c[j] - stop) > p.sl_max_atr * a:
            return
        out.append(SenalPA(pat, lado, idx[j], float(c[j]), float(stop), float(a), motivo, ev))

    # RR: rupturas pendientes de retesteo
    pend: list[tuple[int, int, float]] = []          # (barra de ruptura, lado, nivel)
    for j in range(max(p.n + 2, desde - p.ret_max - 1, 2), n):
        a = at[j]
        if not np.isfinite(a) or not np.isfinite(hh[j]) or a <= 0:
            continue
        t = tend[j]
        rango = h[j] - l[j]
        cuerpo = abs(c[j] - o[j])
        emitir = j >= desde
        # --- RR: primero resolver retesteos pendientes, luego registrar rupturas nuevas
        if "RR" in patrones:
            vivas = []
            for b, lado, L in pend:
                if j - b > p.ret_max:
                    continue
                if (lado > 0 and c[j] < L - 0.5 * a) or (lado < 0 and c[j] > L + 0.5 * a):
                    continue                                   # cancelada
                toca = (l[j] <= L + p.ret_tol * a and c[j] > L and c[j] > o[j]) if lado > 0 else \
                       (h[j] >= L - p.ret_tol * a and c[j] < L and c[j] < o[j])
                if toca:
                    if emitir and t == lado:
                        ext = l[b + 1:j + 1].min() if lado > 0 else h[b + 1:j + 1].max()
                        add("RR", j, lado, ext - lado * p.margen_sl * a,
                            f"ruptura de {L:,.2f} y retesteo con cierre {'sobre' if lado > 0 else 'bajo'} el nivel",
                            [f"ruptura en {idx[b]}", f"retesteo {j - b} velas después"])
                    continue
                vivas.append((b, lado, L))
            pend = vivas
            if c[j] > hh[j]:
                pend.append((j, 1, hh[j]))
            elif c[j] < ll[j]:
                pend.append((j, -1, ll[j]))
        if not emitir or t == 0:
            continue
        # --- BL
        if "BL" in patrones:
            if t > 0 and l[j] < ll[j] < c[j] and c[j] >= l[j] + 0.5 * rango:
                add("BL", j, 1, l[j] - p.margen_sl * a, f"barre el mínimo de {p.n} velas ({ll[j]:,.2f}) y cierra adentro",
                    ["mecha bajo el mínimo", "cierre en la mitad superior"])
            elif t < 0 and h[j] > hh[j] > c[j] and c[j] <= h[j] - 0.5 * rango:
                add("BL", j, -1, h[j] + p.margen_sl * a, f"barre el máximo de {p.n} velas ({hh[j]:,.2f}) y cierra adentro",
                    ["mecha sobre el máximo", "cierre en la mitad inferior"])
        # --- EP
        if "EP" in patrones and rango > 0:
            if t > 0 and l[j] <= ll[j] + 0.5 * a:
                env = c[j] > o[j] and o[j - 1] > c[j - 1] and c[j] >= o[j - 1] and o[j] <= c[j - 1]
                mecha = min(o[j], c[j]) - l[j]
                pin = mecha >= 2 * cuerpo and mecha >= 0.6 * rango
                if env or pin:
                    add("EP", j, 1, l[j] - p.margen_sl * a, ("envolvente alcista" if env else "pin bar alcista")
                        + f" en zona de soporte (mín. {p.n} velas {ll[j]:,.2f})", ["zona clave: mínimo reciente"])
            elif t < 0 and h[j] >= hh[j] - 0.5 * a:
                env = c[j] < o[j] and o[j - 1] < c[j - 1] and c[j] <= o[j - 1] and o[j] >= c[j - 1]
                mecha = h[j] - max(o[j], c[j])
                pin = mecha >= 2 * cuerpo and mecha >= 0.6 * rango
                if env or pin:
                    add("EP", j, -1, h[j] + p.margen_sl * a, ("envolvente bajista" if env else "pin bar bajista")
                        + f" en zona de resistencia (máx. {p.n} velas {hh[j]:,.2f})", ["zona clave: máximo reciente"])
        # --- IB
        if "IB" in patrones and j >= 3:
            dentro = h[j - 1] < h[j - 2] and l[j - 1] > l[j - 2]
            if dentro and t > 0 and c[j] > h[j - 2]:
                add("IB", j, 1, l[j - 2] - p.margen_sl * a, "cierre sobre el máximo de la vela madre (inside bar)", [])
            elif dentro and t < 0 and c[j] < l[j - 2]:
                add("IB", j, -1, h[j - 2] + p.margen_sl * a, "cierre bajo el mínimo de la vela madre (inside bar)", [])
    return out


def confirmacion_m5(m5: pd.DataFrame, s: SenalPA, p: ParamsPA = ParamsPA()) -> int | None:
    """Índice de la vela M5 que confirma (cerrada tras el cierre de la M15 de señal), o None.
    Confirma la primera de las `confirm_m5` velas M5 siguientes que cierre a favor."""
    t0 = s.t + pd.Timedelta(minutes=15)
    i0 = int(np.searchsorted(m5.index.values, t0.to_datetime64(), side="left"))
    for i in range(i0, min(len(m5), i0 + p.confirm_m5)):
        if m5.index[i] >= t0 + pd.Timedelta(minutes=5 * p.confirm_m5):
            break
        if (m5.close.iat[i] - m5.open.iat[i]) * s.lado > 0:
            return i
    return None


def objetivo(entrada: float, stop: float, lado: int, spread: float, p: ParamsPA = ParamsPA()) -> float:
    r = abs(entrada - stop)
    d = max(p.tp_r * r, p.tp_min_spreads * spread)
    if p.rr_ef_min > 0:          # misma fórmula que strategy.esceptico: (dist_tp − spread) / (r + spread)
        d = max(d, p.rr_ef_min * (r + spread) + spread)
    return entrada + lado * d


def despliegue() -> dict:
    """{"estado": "ACTIVA"|"SOMBRA", "patrones": [...], "params": {...}} — decidido por el backtest pre-registrado."""
    try:
        d = json.loads(DESPLIEGUE.read_text(encoding="utf-8"))
    except Exception:
        d = {}
    return {"estado": d.get("estado", "SOMBRA"), "patrones": d.get("patrones", []), "params": d.get("params", {}),
            "simbolo": d.get("simbolo", "BTCUSD")}


def params_desplegados() -> ParamsPA:
    return ParamsPA(**despliegue()["params"])


VELAS_M15, VELAS_M5 = 3000, 60          # ~31 días M15 (≥ 750 H1 para la EMA200) y 5 h de M5


def velas_m15_de_la_ventana(p: ParamsPA = ParamsPA()) -> int:
    """Cuántas velas M15 puede abarcar la ventana de confirmación (5 · confirm_m5 minutos tras el cierre)."""
    return int(np.ceil(5 * p.confirm_m5 / 15))


def evaluar_vivo(m15: pd.DataFrame, m5: pd.DataFrame, p: ParamsPA, usadas: set) -> tuple[SenalPA | None, str]:
    """Velas CERRADAS. Devuelve (señal confirmada lista para entrar ahora, motivo) o (None, motivo).
    Misma detección que la investigación sobre la última M15 cerrada; confirma con la última M5 cerrada.

    La ventana de confirmación dura 5 · confirm_m5 minutos DESDE EL CIERRE de la M15 de la señal, así que
    puede seguir abierta cuando la M15 siguiente ya cerró. Mirando solo la última M15 cerrada, con
    confirm_m5 = 3 la ventana terminaba justo al cerrar la vela siguiente y la TERCERA vela M5 no se veía
    NUNCA: en vivo quedaban 2 de las 3 de la investigación (en 10 días de BTCUSD, 9 de 108 confirmaciones
    se perdían y el mensaje «sin confirmación M5 … cancelado» era inalcanzable). Por eso, si la última M15
    cerrada no trae patrón, se mira hacia atrás lo que la ventana abarca. Nada más cambia: la regla
    anti-entrada tardía, el «no se persigue» de abajo y una señal = una operación siguen igual."""
    j = len(m15) - 1
    atras = velas_m15_de_la_ventana(p)
    todas = detectar(m15, p, desde=max(0, j - atras))
    s = next((x for x in todas if x.t == m15.index[j]), None)
    if s is None and len(m5):
        for i in range(j - 1, max(-1, j - atras - 1), -1):
            c = next((x for x in todas if x.t == m15.index[i]), None)
            if c is not None and m5.index[-1] < c.t + pd.Timedelta(minutes=15 + 5 * p.confirm_m5):
                s = c                      # su ventana de confirmación sigue abierta
                break
    if s is None:
        t = int(tendencia_h1(m15)[j])
        return None, f"sin patrón en la vela M15 de {m15.index[j]:%H:%M} (tendencia H1 {'alcista' if t > 0 else 'bajista' if t < 0 else 'neutral'})"
    clave = f"{s.patron}|{s.t}"
    if clave in usadas:
        return None, f"{s.patron} de {s.t:%H:%M} ya evaluado"
    k = confirmacion_m5(m5, s, p)
    t0 = s.t + pd.Timedelta(minutes=15)
    cerradas = int((m5.index >= t0).sum())
    if k is None:
        if cerradas >= p.confirm_m5:
            return None, f"{s.patron} ({NOMBRE[s.patron]}) sin confirmación M5 en {p.confirm_m5} velas: cancelado"
        return None, f"{s.patron} ({NOMBRE[s.patron]}) {'COMPRA' if s.lado > 0 else 'VENTA'} esperando confirmación M5 ({cerradas}/{p.confirm_m5})"
    if k < len(m5) - 2:
        return None, f"{s.patron} confirmado en M5 {m5.index[k]:%H:%M} pero ya pasó: no se persigue"
    s.t_confirm = m5.index[k]
    return s, f"{s.patron} {NOMBRE[s.patron]} {'COMPRA' if s.lado > 0 else 'VENTA'}: {s.motivo}; confirmado en M5 {m5.index[k]:%H:%M}"
