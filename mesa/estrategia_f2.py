"""F2 en vivo: régimen EMA50/200 D1 + stop chandelier 3 ATR(22) D1 (research/instrumentos/PROTOCOLO.md).

Usa EXACTAMENTE los mismos indicadores y la misma re-muestra H1->D1 que la investigación (research.oro.sim),
y un test compara la señal en vivo con la del simulador día a día.
Diferencia obligada respecto del simulador: TP de seguridad a 10 ATR (el filtro duro exige SL y TP);
medido en IS: oro PF 1.31 -> 1.29, NAS igual, BTC 3.87 -> 3.66.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from research.oro.sim import atr, ema, remuestrear

RAPIDA, LENTA, ATR_N, EXTREMO_N = 50, 200, 22, 20
SL_ATR, TP_ATR = 3.0, 10.0
CONFIANZA = 80                     # la regla de la estrategia se cumplió; sentimiento/noticias pueden bajarla
VELAS_H1 = 20_000                  # ~3 años: el arranque de la EMA200 D1 queda despreciable
MAX_RETRASO_H1 = 23                # velas H1 de retraso admitidas (un día): un reinicio no hace perder la señal diaria
DESPLIEGUE = Path(__file__).resolve().parent.parent / "research" / "instrumentos" / "despliegue.json"


def despliegue(sym: str) -> dict:
    """Estado por instrumento decidido por la regla pre-registrada. Sin archivo o sin entrada: solo analiza."""
    try:
        d = json.loads(DESPLIEGUE.read_text(encoding="utf-8")).get(sym)
    except Exception:
        d = None
    return d or {"estado": "SOLO_ANALIZA", "familia": None, "riesgo_pct": 0.0}


@dataclass
class EstadoF2:
    dia: pd.Timestamp              # última vela D1 COMPLETA
    reg: int                       # +1 / -1 / 0  (EMA50 vs EMA200 D1)
    reg_prev: int
    cierre: float
    max20: float                   # máximo de los 20 días anteriores (sin el último)
    min20: float
    atr: float
    d1: pd.DataFrame
    velas_desde_cierre: int = 0    # velas H1 cerradas después de que terminó el día `dia`

    @property
    def vigente(self) -> bool:
        """La simulación entra a la apertura siguiente al cierre del día; en vivo se admite hasta MAX_RETRASO_H1 (23) velas H1 de retraso
        (reinicios, cortes). Más tarde sería otra operación (otro precio) y no se entra."""
        return self.velas_desde_cierre <= MAX_RETRASO_H1

    @property
    def senal(self) -> int:
        if self.reg == 0:
            return 0
        if self.reg != self.reg_prev:
            return self.reg
        if (self.reg > 0 and self.cierre > self.max20) or (self.reg < 0 and self.cierre < self.min20):
            return self.reg
        return 0

    def motivo(self) -> str:
        s = self.senal
        if s == 0:
            reg = {1: "alcista", -1: "bajista", 0: "neutro"}[self.reg]
            obj = (f"cierre > {self.max20:,.5g} (máx. 20 días)" if self.reg > 0 else
                   f"cierre < {self.min20:,.5g} (mín. 20 días)" if self.reg < 0 else "un régimen definido")
            return f"régimen D1 {reg}; sin señal: espera cambio de régimen o {obj}"
        if self.reg != self.reg_prev:
            return f"cambio de régimen D1 a {'alcista' if s > 0 else 'bajista'} (EMA50/200)"
        return f"nuevo {'máximo' if s > 0 else 'mínimo'} de 20 días a favor del régimen D1"


def calcular(h1: pd.DataFrame, hoy_servidor: date) -> EstadoF2:
    d1 = remuestrear(h1[["open", "high", "low", "close"]], "1D")
    d1 = d1[d1.index.date < hoy_servidor]                 # solo días completos
    if len(d1) < LENTA + 5:
        raise ValueError(f"pocas velas D1 ({len(d1)}) para F2")
    reg = np.sign(ema(d1.close, RAPIDA) - ema(d1.close, LENTA)).to_numpy()
    at = atr(d1, ATR_N).to_numpy()
    hh = d1.high.rolling(EXTREMO_N).max().shift().to_numpy()
    ll = d1.low.rolling(EXTREMO_N).min().shift().to_numpy()
    j = len(d1) - 1
    tras = int((h1.index >= d1.index[j] + pd.Timedelta(days=1)).sum())
    return EstadoF2(d1.index[j], int(reg[j]), int(reg[j - 1]), float(d1.close.iloc[j]), float(hh[j]), float(ll[j]),
                    float(at[j]), d1, tras)


def gestion(e: EstadoF2, lado: int, precio_entrada: float, t_entrada: pd.Timestamp) -> dict:
    """Para una posición abierta: girar si cambió el régimen; si no, stop chandelier (solo a favor)."""
    if e.reg != lado:
        return {"accion": "cerrar", "motivo": "el régimen D1 cambió en contra"}
    desde = e.d1[e.d1.index >= t_entrada.normalize()]
    if lado > 0:
        ext = max([precio_entrada] + desde.high.tolist())
    else:
        ext = min([precio_entrada] + desde.low.tolist())
    return {"accion": "stop", "sl": ext - lado * SL_ATR * e.atr, "extremo": ext}
