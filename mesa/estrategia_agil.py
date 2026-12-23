"""Familia AGIL: motor cuantitativo intradia M15/H1 bidireccional para los 4 instrumentos."""
from __future__ import annotations
from dataclasses import dataclass
import pandas as pd
from .indicators import atr as calc_atr, ema as calc_ema

FAMILIA = "AGIL"
VELAS_M15 = 80
DONCHIAN_M15 = 10
SL_ATR = 1.6
RR_OBJETIVO = 2.0
MIN_SL_SPREADS = 5.0
MAX_MOV_ATR = 0.75          # maximo avance en la direccion de la senal tras cierre M15 (anti-tarde)
MAX_RETROCESO_ATR = 0.90    # retroceso maximo en contra antes de invalidar la senal
MAX_EXT_PREV_ATR = 2.60     # anti-agotamiento: no perseguir si la vela previa ya estaba muy extendida sobre EMA20 M15
MAX_RANGO_VELA_ATR = 2.20   # anti-climax: no perseguir velas senal con rango excesivo (>2.20 ATR M15)
MAX_EXT_ACTUAL_ATR = 2.10   # anti-persecucion: no entrar si el precio actual ya esta >2.10 ATR M15 de EMA20 M15
MAX_MECHA_CONTRA = 0.35     # calidad de cierre: mecha de rechazo en contra <= 35% del rango
BE_R = 0.75                 # proteccion rapida a break-even en +0.75R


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
    h1_plano = abs(diff_h1) <= 0.20 * atr_h1

    atr_m15 = float(calc_atr(m15, 14).iloc[-1])
    ema8_s = calc_ema(m15["close"], 8)
    ema20_s = calc_ema(m15["close"], 20)
    ema8_m15, ema8_prev = float(ema8_s.iloc[-1]), float(ema8_s.iloc[-2])
    ema20_m15, ema20_prev = float(ema20_s.iloc[-1]), float(ema20_s.iloc[-2])
    if pd.isna(ema8_m15) or pd.isna(ema20_m15) or pd.isna(atr_m15) or atr_m15 <= 0:
        return None, "ATR M15 nulo"

    prev_high = float(m15["high"].iloc[-(DONCHIAN_M15 + 1):-1].max())
    prev_low = float(m15["low"].iloc[-(DONCHIAN_M15 + 1):-1].min())
    vela = m15.iloc[-1]
    prev_c = float(m15["close"].iloc[-2])
    t = m15.index[-1]
    o, h, l, c = float(vela["open"]), float(vela["high"]), float(vela["low"]), float(vela["close"])
    cuerpo = abs(c - o)
    rango = max(h - l, 1e-9)

    if f"{sym}|{t}" in usadas:
        return None, f"vela M15 {t} ya evaluada (1 senal = 1 trade)"

    bias_m15 = 1 if (ema8_m15 > ema20_m15 and c > ema20_m15) else (-1 if (ema8_m15 < ema20_m15 and c < ema20_m15) else 0)
    tend_m15_alc = bias_m15 > 0 and (ema8_m15 - ema20_m15) >= 0.12 * atr_m15
    tend_m15_baj = bias_m15 < 0 and (ema20_m15 - ema8_m15) >= 0.12 * atr_m15
    cierre_fuerte_alc = (h - c) <= MAX_MECHA_CONTRA * rango
    cierre_fuerte_baj = (c - l) <= MAX_MECHA_CONTRA * rango

    lado, patron, motivo = 0, "", ""
    # 1. Ruptura de canal M15 (acepta sesgo H1 alineado, H1 plano o estructura M15 ya girada; exige cierre fuerte)
    if c > prev_high and c > o and cuerpo >= 0.30 * atr_m15 and cierre_fuerte_alc and (bias_h1 >= 0 or h1_plano or bias_m15 > 0):
        lado, patron = 1, "RUPTURA_M15"
        motivo = f"ruptura alcista canal {DONCHIAN_M15} M15 ({prev_high:,.5g}) sesgo {'H1 alcista' if bias_h1 > 0 else 'M15 alcista'}"
    elif c < prev_low and c < o and cuerpo >= 0.30 * atr_m15 and cierre_fuerte_baj and (bias_h1 <= 0 or h1_plano or bias_m15 < 0):
        lado, patron = -1, "RUPTURA_M15"
        motivo = f"ruptura bajista canal {DONCHIAN_M15} M15 ({prev_low:,.5g}) sesgo {'H1 bajista' if bias_h1 < 0 else 'M15 bajista'}"
    # 2. Pullback a EMA20 M15 (nunca contra tendencia H1 clara; exige cierre fuerte)
    elif (((tend_clara and bias_h1 > 0) or tend_m15_alc) and not (tend_clara and bias_h1 < 0)
          and l <= ema20_m15 + 0.35 * atr_m15 and c > ema20_m15 and c > o and cuerpo >= 0.20 * atr_m15 and cierre_fuerte_alc):
        lado, patron = 1, "PULLBACK_M15"
        motivo = f"pullback alcista EMA20 M15 ({ema20_m15:,.5g})"
    elif (((tend_clara and bias_h1 < 0) or tend_m15_baj) and not (tend_clara and bias_h1 > 0)
          and h >= ema20_m15 - 0.35 * atr_m15 and c < ema20_m15 and c < o and cuerpo >= 0.20 * atr_m15 and cierre_fuerte_baj):
        lado, patron = -1, "PULLBACK_M15"
        motivo = f"pullback bajista EMA20 M15 ({ema20_m15:,.5g})"
    # 3. Giro / cambio de impulso M15 (cruce EMA8/20 o quiebre limpio de EMA20 con cuerpo fuerte)
    elif (c > o and cuerpo >= 0.35 * atr_m15 and cierre_fuerte_alc and c > ema8_m15 and c > ema20_m15
          and ((ema8_prev <= ema20_prev and ema8_m15 > ema20_m15) or (prev_c <= ema20_prev and c > ema20_m15))):
        lado, patron = 1, "GIRO_M15"
        motivo = f"giro alcista M15 sobre EMA20 ({ema20_m15:,.5g})"
    elif (c < o and cuerpo >= 0.35 * atr_m15 and cierre_fuerte_baj and c < ema8_m15 and c < ema20_m15
          and ((ema8_prev >= ema20_prev and ema8_m15 < ema20_m15) or (prev_c >= ema20_prev and c < ema20_m15))):
        lado, patron = -1, "GIRO_M15"
        motivo = f"giro bajista M15 bajo EMA20 ({ema20_m15:,.5g})"

    if lado == 0:
        stxt = {1: "alcista", -1: "bajista", 0: "plano"}[bias_h1]
        mtxt = {1: "alcista", -1: "bajista", 0: "neutro"}[bias_m15]
        return None, f"sin patron M15 (H1 {stxt}, M15 {mtxt}, canal {prev_low:,.5g}-{prev_high:,.5g})"

    rango_atr = rango / atr_m15
    if rango_atr > MAX_RANGO_VELA_ATR:
        return None, f"climax: {patron} vela de rango {rango_atr:.2f} ATR M15 (max {MAX_RANGO_VELA_ATR:.2f})"

    ext_prev_atr = lado * (prev_c - ema20_prev) / atr_m15
    if ext_prev_atr > MAX_EXT_PREV_ATR:
        return None, f"agotamiento: {patron} ya extendido {ext_prev_atr:.2f} ATR M15 sobre EMA20 (max {MAX_EXT_PREV_ATR:.2f})"

    avance_atr = lado * (precio_actual - c) / atr_m15
    if avance_atr > MAX_MOV_ATR:
        return None, f"tarde: {patron} ya movio {avance_atr:.2f} ATR M15 (max {MAX_MOV_ATR:.2f})"
    if avance_atr < -MAX_RETROCESO_ATR:
        return None, f"invalidada: {patron} retrocedio {-avance_atr:.2f} ATR M15 en contra (max {MAX_RETROCESO_ATR:.2f})"

    ext_actual_atr = lado * (precio_actual - ema20_m15) / atr_m15
    if ext_actual_atr > MAX_EXT_ACTUAL_ATR:
        return None, f"extendido: {patron} precio actual a {ext_actual_atr:.2f} ATR M15 de EMA20 (max {MAX_EXT_ACTUAL_ATR:.2f})"

    dist_sl = max(SL_ATR * atr_m15, MIN_SL_SPREADS * max(float(spread), 0.0))
    dist_tp = RR_OBJETIVO * dist_sl
    entrada = float(precio_actual)
    return SenalAgil(t=t, lado=lado, patron=patron, entrada=entrada,
                     stop=entrada - lado * dist_sl, tp=entrada + lado * dist_tp,
                     atr_m15=atr_m15, motivo=motivo), f"{patron} {'COMPRA' if lado > 0 else 'VENTA'}"
