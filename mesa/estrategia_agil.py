"""Familia AGIL: motor cuantitativo intradia M15/H1 bidireccional para los 4 instrumentos."""
from __future__ import annotations
from dataclasses import dataclass
import pandas as pd
from .indicators import atr as calc_atr, ema as calc_ema

FAMILIA = "AGIL"
VELAS_M15 = 80
DONCHIAN_M15 = 12
SL_ATR = 1.8
RR_OBJETIVO = 1.85
MIN_SL_SPREADS = 5.0
MAX_MOV_ATR = 0.25
BE_R = 1.0


@dataclass(frozen=True)
class SenalAgil:
    t: pd.Timestamp
    lado: int
    patron: str
    entrada: float
    stop: float
    tp: float
    atr_m15: float
    motivo: str


def evaluar(m15: pd.DataFrame, h1: pd.DataFrame, precio_actual: float, spread: float, sym: str, usadas: set[str]) -> tuple[SenalAgil | None, str]:
    if m15 is None or len(m15) < max(35, DONCHIAN_M15 + 15):
        return None, "pocas velas M15"
    if h1 is None or len(h1) < 55:
        return None, "pocas velas H1"

    ema20_h1 = float(calc_ema(h1["close"], 20).iloc[-1])
    ema50_h1 = float(calc_ema(h1["close"], 50).iloc[-1])
    atr_h1 = float(calc_atr(h1, 14).iloc[-1])
    if pd.isna(ema20_h1) or pd.isna(ema50_h1) or pd.isna(atr_h1) or atr_h1 <= 0:
        return None, "ATR H1 nulo"

    diff_h1 = ema20_h1 - ema50_h1
    bias_h1 = 1 if diff_h1 > 0 else (-1 if diff_h1 < 0 else 0)
    tend_clara = abs(diff_h1) >= 0.20 * atr_h1
    h1_plano = abs(diff_h1) <= 0.15 * atr_h1

    atr_m15 = float(calc_atr(m15, 14).iloc[-1])
    ema20_m15 = float(calc_ema(m15["close"], 20).iloc[-1])
    if pd.isna(ema20_m15) or pd.isna(atr_m15) or atr_m15 <= 0:
        return None, "ATR M15 nulo"

    prev_high = float(m15["high"].iloc[-(DONCHIAN_M15 + 1):-1].max())
    prev_low = float(m15["low"].iloc[-(DONCHIAN_M15 + 1):-1].min())
    vela = m15.iloc[-1]
    t = m15.index[-1]
    o, h, l, c = float(vela["open"]), float(vela["high"]), float(vela["low"]), float(vela["close"])
    cuerpo = abs(c - o)

    if f"{sym}|{t}" in usadas:
        return None, f"vela M15 {t} ya evaluada (1 senal = 1 trade)"

    lado, patron, motivo = 0, "", ""
    if c > prev_high and c > o and cuerpo >= 0.35 * atr_m15 and (bias_h1 >= 0 or h1_plano):
        lado, patron = 1, "RUPTURA_M15"
        motivo = f"ruptura alcista canal {DONCHIAN_M15} M15 ({prev_high:,.5g}) sesgo H1 {'alcista' if bias_h1 > 0 else 'plano'}"
    elif c < prev_low and c < o and cuerpo >= 0.35 * atr_m15 and (bias_h1 <= 0 or h1_plano):
        lado, patron = -1, "RUPTURA_M15"
        motivo = f"ruptura bajista canal {DONCHIAN_M15} M15 ({prev_low:,.5g}) sesgo H1 {'bajista' if bias_h1 < 0 else 'plano'}"
    elif tend_clara and bias_h1 > 0 and l <= ema20_m15 + 0.30 * atr_m15 and c > ema20_m15 and c > o and cuerpo >= 0.25 * atr_m15:
        lado, patron = 1, "PULLBACK_M15"
        motivo = f"pullback alcista EMA20 M15 ({ema20_m15:,.5g}) tendencia H1 alcista"
    elif tend_clara and bias_h1 < 0 and h >= ema20_m15 - 0.30 * atr_m15 and c < ema20_m15 and c < o and cuerpo >= 0.25 * atr_m15:
        lado, patron = -1, "PULLBACK_M15"
        motivo = f"pullback bajista EMA20 M15 ({ema20_m15:,.5g}) tendencia H1 bajista"

    if lado == 0:
        stxt = {1: "alcista", -1: "bajista", 0: "plano"}[bias_h1]
        return None, f"sin patron M15 (sesgo H1 {stxt}, canal {prev_low:,.5g}-{prev_high:,.5g})"

    mov_atr = abs(precio_actual - c) / atr_m15
    if mov_atr > MAX_MOV_ATR:
        return None, f"tarde: {patron} ya movio {mov_atr:.2f} ATR M15 (max {MAX_MOV_ATR:.2f})"

    dist_sl = max(SL_ATR * atr_m15, MIN_SL_SPREADS * max(float(spread), 0.0))
    dist_tp = RR_OBJETIVO * dist_sl
    entrada = float(precio_actual)
    return SenalAgil(t=t, lado=lado, patron=patron, entrada=entrada,
                     stop=entrada - lado * dist_sl, tp=entrada + lado * dist_tp,
                     atr_m15=atr_m15, motivo=motivo), f"{patron} {'COMPRA' if lado > 0 else 'VENTA'}"
