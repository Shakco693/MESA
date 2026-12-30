"""Recorte de riesgo por volatilidad diaria (ADR-0031). Solo baja el tamaño: nunca lo sube ni quita operaciones.

Idea de `exponential_volatility` de gs-quant (Apache-2.0) reescrita en pandas: la Mesa no depende de gs-quant.
Medido en research/gs_quant_20261229: las rupturas que entran con el activo más agitado de lo normal rinden mucho menos.
"""
from __future__ import annotations

import math

import pandas as pd

BETA = 0.94              # memoria de la volatilidad exponencial (unos 16 días)
REF_DIAS = 252           # lo «normal» es la mediana de este tramo
MIN_DIAS = 126           # con menos historia no se recorta
PESO_MIN = 0.5
VELAS_D1 = 420
FAMILIAS = ("DON", "MOM_H1", "ORB_LON_GOLD")      # solo donde se midió


def peso(cierres_d1: pd.Series | None) -> float:
    """Factor entre 0,5 y 1 para el riesgo. `cierres_d1`: días CERRADOS, el último es ayer. Ante la duda, 1 (no toca nada)."""
    if cierres_d1 is None:
        return 1.0
    r = pd.Series(cierres_d1, dtype=float).pct_change().dropna()
    vol = r.ewm(alpha=1 - BETA, adjust=False).std().dropna()
    if len(vol) < MIN_DIAS:
        return 1.0
    ahora, normal = float(vol.iloc[-1]), float(vol.iloc[-REF_DIAS:].median())
    if not (math.isfinite(ahora) and math.isfinite(normal)) or ahora <= 0 or normal <= 0:
        return 1.0
    return min(1.0, max(PESO_MIN, normal / ahora))
