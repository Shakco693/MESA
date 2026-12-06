"""Simulador de la investigación ORO (ver PROTOCOLO.md). Resultados en R (1 R = distancia del stop inicial).

Ejecución sobre velas H1 BID (hora servidor XM). Las señales se deciden al CIERRE de su vela (H1/H4/D1)
y se ejecutan a la APERTURA de la primera vela H1 posterior: sin mirar al futuro.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

SPREAD, SLIP = 0.53, 0.10
SWAP_LARGO, SWAP_CORTO = -0.7475, 0.0          # precio por noche; corto sin crédito (conservador)
DIA_TRIPLE = 2                                  # miércoles (weekday 2) → swap ×3


def cargar(path) -> pd.DataFrame:
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    return df[["open", "high", "low", "close"]].astype(float)


def remuestrear(h1: pd.DataFrame, regla: str) -> pd.DataFrame:
    r = h1.resample(regla, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return r


def ema(x: pd.Series, n: int) -> pd.Series:
    return x.ewm(span=n, adjust=False).mean()


def atr(df: pd.DataFrame, n: int) -> pd.Series:
    pc = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def rsi(x: pd.Series, n: int) -> pd.Series:
    d = x.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


# ------------------------------------------------------------------ operaciones
@dataclass
class Op:
    lado: int
    t_ent: pd.Timestamp
    entrada: float
    stop: float
    riesgo: float
    tp: float | None = None
    t_sal: pd.Timestamp | None = None
    salida: float = 0.0
    swap: float = 0.0
    barras: int = 0                       # velas del marco de decisión transcurridas
    extremo: float = 0.0
    motivo: str = ""

    @property
    def r(self) -> float:
        return ((self.salida - self.entrada) * self.lado + self.swap) / self.riesgo


@dataclass
class Accion:
    """Lo que decide una estrategia al cierre de una vela de su marco."""
    salir: bool = False
    entrar: int = 0                       # +1 / -1
    stop_dist: float = 0.0                # distancia del stop inicial (precio)
    tp_r: float | None = None             # TP en múltiplos de R (None = sin TP)
    tp_dist: float | None = None          # o TP por distancia de precio
    nuevo_stop: float | None = None       # trailing (solo se mueve a favor)
    stop_abs: float | None = None         # stop inicial en precio absoluto (F5)


@dataclass
class Resultado:
    ops: list[Op] = field(default_factory=list)

    def tabla(self) -> pd.DataFrame:
        return pd.DataFrame([{"t": o.t_ent, "lado": o.lado, "r": o.r, "motivo": o.motivo} for o in self.ops])


@dataclass
class Costes:
    spread: float = SPREAD
    slip: float = SLIP
    swap_largo: float = SWAP_LARGO          # precio por noche (negativo = cobro)
    swap_corto: float = SWAP_CORTO
    dia_triple: int | None = DIA_TRIPLE     # weekday de Python de la noche triple (None = sin triple)
    precio_ref: float | None = None         # si se da, el swap se escala con close/precio_ref (protocolo v2)


def simular(h1: pd.DataFrame, estrategia, coste: float = 1.0, cfg: Costes | None = None) -> Resultado:
    """estrategia.decisiones(h1) -> dict {indice de vela de ejecución: función(op_abierta) -> Accion}.
    Sirve para cualquier marco de ejecución (H1, M15...)."""
    cfg = cfg or Costes()
    spread, slip = cfg.spread * coste, cfg.slip * coste
    sw_l, sw_c = min(cfg.swap_largo, 0.0) * coste, min(cfg.swap_corto, 0.0) * coste   # el swap positivo no se acredita
    idx = h1.index
    o, hi, lo = h1["open"].to_numpy(), h1["high"].to_numpy(), h1["low"].to_numpy()
    cl = h1["close"].to_numpy()
    dec = estrategia.decisiones(h1)
    cierre_forzado = getattr(estrategia, "cierre_forzado", None)   # hora servidor
    res = Resultado()
    pos: Op | None = None

    def cerrar(px: float, i: int, motivo: str):
        nonlocal pos
        pos.salida, pos.t_sal, pos.motivo = px, idx[i], motivo
        res.ops.append(pos)
        pos = None

    for i in range(1, len(h1)):
        # swap al cruzar la medianoche de servidor con la posición abierta
        if pos is not None and idx[i].date() != idx[i - 1].date():
            noches = 3 if cfg.dia_triple is not None and idx[i - 1].weekday() == cfg.dia_triple else 1
            escala = cl[i - 1] / cfg.precio_ref if cfg.precio_ref else 1.0
            pos.swap += (sw_l if pos.lado > 0 else sw_c) * noches * escala
        # cierre forzado intradía
        if pos is not None and cierre_forzado is not None and idx[i].hour >= cierre_forzado \
                and pos.t_ent.date() == idx[i].date():
            cerrar(o[i] if pos.lado > 0 else o[i] + spread, i, "hora")
        elif pos is not None and cierre_forzado is not None and pos.t_ent.date() != idx[i].date():
            cerrar(o[i] if pos.lado > 0 else o[i] + spread, i, "hora")
        # decisiones tomadas al cierre de velas que terminan antes de esta apertura
        f = dec.get(i)
        if f is not None:
            a: Accion = f(pos)
            if pos is not None and a.nuevo_stop is not None:
                pos.stop = max(pos.stop, a.nuevo_stop) if pos.lado > 0 else min(pos.stop, a.nuevo_stop)
            if pos is not None and a.salir:
                cerrar(o[i] if pos.lado > 0 else o[i] + spread, i, "señal")
            if pos is None and a.entrar:
                lado = a.entrar
                ent = o[i] + spread + slip if lado > 0 else o[i] - slip
                if a.stop_abs is not None:
                    stop = a.stop_abs
                else:
                    stop = ent - lado * a.stop_dist
                riesgo = (ent - stop) * lado
                if riesgo > 0:
                    tp = None
                    if a.tp_r is not None:
                        tp = ent + lado * a.tp_r * riesgo
                    elif a.tp_dist is not None:
                        tp = ent + lado * a.tp_dist
                    pos = Op(lado, idx[i], ent, stop, riesgo, tp, extremo=ent)
        # stops / TP dentro de la vela (SL primero si ambos)
        if pos is not None:
            if pos.lado > 0:
                if lo[i] <= pos.stop:
                    cerrar(min(o[i], pos.stop) - slip, i, "stop")
                elif pos.tp is not None and hi[i] >= pos.tp:
                    cerrar(pos.tp, i, "tp")
            else:
                if hi[i] + spread >= pos.stop:
                    cerrar(max(o[i] + spread, pos.stop) + slip, i, "stop")
                elif pos.tp is not None and lo[i] + spread <= pos.tp:
                    cerrar(pos.tp, i, "tp")
    return res


def mapa_ejecucion(h1_idx: pd.DatetimeIndex, cierres: pd.DatetimeIndex) -> np.ndarray:
    """Para cada cierre de vela (marco superior), el índice de la primera vela H1 que abre en o después."""
    return np.searchsorted(h1_idx.values, cierres.values, side="left")


# ------------------------------------------------------------------ métricas
def metricas(r: np.ndarray) -> dict:
    if len(r) == 0:
        return {"n": 0, "pf": 0.0, "r_medio": 0.0, "t": 0.0, "dd_r": 0.0, "win": 0.0, "total_r": 0.0}
    g, l = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())
    sd = r.std(ddof=1) if len(r) > 1 else 0.0
    return {"n": int(len(r)), "pf": round(float(g / l), 2) if l > 0 else 99.0, "r_medio": round(float(r.mean()), 3),
            "t": round(float(r.mean() / sd * np.sqrt(len(r))), 2) if sd > 0 else 0.0, "dd_r": round(dd, 1),
            "win": round(float((r > 0).mean() * 100), 1), "total_r": round(float(r.sum()), 1)}
