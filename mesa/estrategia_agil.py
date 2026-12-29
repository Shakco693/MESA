"""Familia AGIL: motor cuantitativo intradia M15/H1 bidireccional para los 4 instrumentos."""
from __future__ import annotations
from dataclasses import dataclass
import pandas as pd
from .indicators import adx as calc_adx, atr as calc_atr, ema as calc_ema

FAMILIA = "AGIL"
RIESGO_MAX_PCT = 0.10          # tope por operacion mientras no llegue a t >= 2, tambien en A+ (ADR-0029)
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
DERISK_R = 1.0              # en +1.0R reducir riesgo moviendo SL a -0.35R (recorta 65% sin ahogar pullback)
DERISK_SL_R = -0.35         # nivel de SL en R al aplicar de-risk (-0.35R respecto a entrada)
BE_R = 1.40                 # proteccion a break-even en +1.40R (alineado con toma parcial)
BE_BUFFER_R = 0.15          # colchon positivo (+0.15R) al mover a BE para cubrir spread/deslizamiento
PARCIAL_R = 1.40            # toma parcial en +1.40R del riesgo inicial
PARCIAL_FRACCION = 0.40     # cerrar 40% del volumen en +1.40R y dejar 60% runner
RUNNER_TP_R = 4.5           # expandir TP del runner a 4.5R al tomar parcial
MAX_SALTO_EJECUCION_R = 0.25  # rechazo anti-slippage si precio vivo se desvia adversamente > 25% de dist_sl de la senal
TRAIL_EMA_ATR = 0.30        # colchon ATR bajo/sobre EMA20 M15 para trailing estructural
TRAIL_SWING_ATR = 0.15      # colchon ATR bajo/sobre swing de ultimas 3 velas M15 cerradas
TRAIL_SWING_VELAS = 3       # velas M15 cerradas para calcular el swing estructural
PROFIT_LOCK_ESCALONES = (
    (1.80, 0.80),           # si max_r >= +1.80R -> piso minimo de SL en +0.80R
    (2.60, 1.60),           # si max_r >= +2.60R -> piso minimo de SL en +1.60R
    (3.50, 2.40),           # si max_r >= +3.50R -> piso minimo de SL en +2.40R
)
EMA8_PERIODO = 8            # EMA rapida M15 para detectar perdida de impulso tras parcial
EMA8_BUFFER_ATR = 0.05      # colchon minimo en ATR M15 bajo/sobre la vela M15 cerrada al perder EMA8
TIMESTOP_VELAS = 8          # 8 velas M15 (2 h) sin despegar -> cierre por estancamiento
TIMESTOP_MIN_R = 0.40       # progreso minimo esperado en R para no cortar por tiempo
GOLD_ROLLOVER_HORAS_UTC = (21, 22)  # 21:00-22:59 UTC (15:00-16:59 UTC-6): cierre diario y reapertura iliquida de oro en XM
GOLD_MAX_SPREAD_ATR_M15 = 0.30      # no abrir GOLD si el spread consume > 30% del ATR M15 (sesion muerta o pico de spread)
GOLD_RUPTURA_ASIA_HORAS_UTC = (0, 1, 2, 3, 4, 5, 6)  # 00:00-06:59 UTC (18:00-00:59 UTC-6): sesion asiatica iliquida para rupturas M15 en GOLD
US100_BLOQUEO_HORAS_UTC = (3, 4, 5, 6, 7)  # 03:00-07:59 UTC (21:00-01:59 UTC-6): sesion asiatica iliquida para US100Cash
US100_PB_ADX_MAX = 20.0          # US100Cash compra PULLBACK_M15: ADX H1 debil (validado IS/OOS 2024-2026)
US100_PB_ADX_CAIDA_VELAS_H1 = 4  # comparar ADX H1 actual con el de hace 4 velas H1
GOLD_PRE_ROLLOVER_MIERCOLES_MIN_R = 0.60  # miercoles 21:50-21:58 UTC (15:50-15:58 UTC-6): proteger BUY GOLD antes de triple swap
GOLD_PRE_ROLLOVER_MIERCOLES_INICIO_MIN = 21 * 60 + 50
GOLD_PRE_ROLLOVER_MIERCOLES_FIN_MIN = 21 * 60 + 58

# Perfil cuantitativo validado H1-ATR golazos: escala ATR H1 + alineacion H1/H4 + trailing amplio (sin time-stop 2h)
# Backtest 2024-2026 (IS+OOS, spreads reales XM):
# - BTCUSD: PF 0.74 -> 1.30 (+111.2R, IS 1.32, OOS 1.29, DD 21.4R, 57 golazos >=3R)
# - ETHUSD: PF 0.69 -> 1.09 (+38.9R, 55 golazos >=3R)
# - GOLD: PF 0.93 (-98.0R, DD 142.1R) -> PF 1.42 (+85.4R, IS 1.67, OOS 1.12, DD 19.1R, 41 golazos >=3R)
# - US100Cash (solo compras): PF 0.98 (-27.4R, DD 60.4R) -> PF 1.12 (+14.4R, IS 1.00, OOS 1.39, DD 16.5R, 13 golazos >=3R)
CRIPTO_SIMBOLOS = ("BTCUSD", "ETHUSD")
PERFIL_H1_SIMBOLOS = ("BTCUSD", "ETHUSD", "GOLD", "US100Cash")
AGIL_SOLO_COMPRAS_SIMBOLOS = ("US100Cash",)
# GOLD: backtest IS/OOS 2024-2026 (50k velas M15 + 1.5x spread, bloqueo 1 pos/simbolo con tridente H1):
# habilitar AGIL PULLBACK_M15 bidireccional (BUY+SELL) con RUPTURA_M15 y GIRO_M15 apagadas sube el portafolio
# de +47.9R (PF OOS 0.810, DD 15.9R, 13 golazos >=4R) a +78.5R (PF IS 1.553 / OOS 1.164, DD 14.1R, 26 golazos >=4R).
AGIL_SOLO_PULLBACK_SIMBOLOS = ("GOLD",)
# US100Cash: RUPTURA_M15 acumula perdidas historicas (-$421.71, ej. #658550508 pre-apertura NY -$111.32),
# mientras PULLBACK_M15 suma +$600.85 (PF 2.31). Se desactiva RUPTURA_M15 manteniendo PULLBACK_M15 activo.
AGIL_SIN_RUPTURA_SIMBOLOS = ("US100Cash",)
CRIPTO_SL_ATR_H1 = 1.50
CRIPTO_RR_OBJETIVO = 12.0
CRIPTO_BE_R = 2.00
CRIPTO_TRAIL_ATR_H1 = 5.0
# ETHUSD: no vender en el 30% inferior de las ultimas 10 velas M15 cerradas.
ETH_VENTA_RANGO_VELAS = 10
ETH_VENTA_RANGO_MIN = 0.30

REGIMEN_TENDENCIA = "TENDENCIA_FUERTE"
REGIMEN_TRANSICION = "TRANSICION"
REGIMEN_RANGO = "RANGO"
CALIDAD_APLUS = "A+"
CALIDAD_ESTANDAR = "ESTANDAR"


@dataclass(frozen=True)
class RegimenH1:
    regimen: str
    adx_h1: float
    atr_ratio: float
    pendiente_ema: float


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
    regimen: str = REGIMEN_TRANSICION
    calidad: str = CALIDAD_ESTANDAR
    h1_alineado: bool = False
    atr_h1: float = 0.0


def clasificar_regimen_h1(h1: pd.DataFrame | None) -> RegimenH1:
    """Clasifica el regimen de mercado en H1 cerrado usando ADX(14), expansion ATR y pendiente EMA20/50."""
    if h1 is None or len(h1) < 55:
        return RegimenH1(REGIMEN_TRANSICION, 0.0, 1.0, 0.0)
    ema20 = float(calc_ema(h1["close"], 20).iloc[-1])
    ema50 = float(calc_ema(h1["close"], 50).iloc[-1])
    atr_s = calc_atr(h1, 14)
    atr_14 = float(atr_s.iloc[-1])
    atr_media20 = float(atr_s.rolling(20, min_periods=5).mean().iloc[-1])
    adx_s = calc_adx(h1, 14)
    adx_val = float(adx_s.iloc[-1]) if pd.notna(adx_s.iloc[-1]) else 0.0
    if pd.isna(ema20) or pd.isna(ema50) or pd.isna(atr_14) or atr_14 <= 0:
        return RegimenH1(REGIMEN_TRANSICION, round(adx_val, 2), 1.0, 0.0)
    atr_ratio = (atr_14 / atr_media20) if (pd.notna(atr_media20) and atr_media20 > 0) else 1.0
    pendiente_ema = abs(ema20 - ema50) / atr_14
    if adx_val >= 25.0 and pendiente_ema >= 0.35 and atr_ratio >= 0.90:
        regimen = REGIMEN_TENDENCIA
    elif (adx_val < 18.0 and pendiente_ema < 0.25) or (atr_ratio < 0.70 and adx_val < 20.0):
        regimen = REGIMEN_RANGO
    else:
        regimen = REGIMEN_TRANSICION
    return RegimenH1(
        regimen=regimen,
        adx_h1=round(adx_val, 2),
        atr_ratio=round(atr_ratio, 3),
        pendiente_ema=round(pendiente_ema, 3),
    )


def riesgo_pct_agil(s, calidad: str) -> float:
    """Devuelve el % de riesgo para una entrada AGIL segun calidad de setup y configuracion dinamica."""
    base = float(getattr(s, "riesgo_pct", 0.25))
    if not getattr(s, "agil_riesgo_dinamico", True):
        return base
    if calidad == CALIDAD_APLUS:
        return min(float(getattr(s, "agil_riesgo_aplus_pct", 0.25)), base)
    return min(float(getattr(s, "agil_riesgo_estandar_pct", 0.15)), base)


def _hora_utc(t, tz_velas=None) -> int:
    """Devuelve la hora UTC (0..23) de un timestamp de vela, convirtiendo desde tz_velas si viene naive."""
    ts = pd.Timestamp(t)
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC")
    elif tz_velas is not None:
        loc = ts.tz_localize(tz_velas, ambiguous="NaT", nonexistent="shift_forward")
        if pd.notna(loc):
            ts = loc.tz_convert("UTC")
    return int(ts.hour)


def _evaluar_base(
    m15: pd.DataFrame,
    h1: pd.DataFrame,
    precio_actual: float,
    spread: float,
    sym: str,
    usadas: set[str],
    us100_bloqueo_horas_utc: tuple[int, ...] | None = None,
    gold_ruptura_asia_horas_utc: tuple[int, ...] | None = None,
    tz_velas=None,
    tend_h1: int | None = None,
    tend_h4: int | None = None,
) -> tuple[SenalAgil | None, str]:
    if m15 is None or len(m15) < max(35, DONCHIAN_M15 + 15):
        return None, "pocas velas M15"
    if h1 is None or len(h1) < 55:
        return None, "pocas velas H1"

    ema20_h1 = float(calc_ema(h1["close"], 20).iloc[-1])
    ema50_h1 = float(calc_ema(h1["close"], 50).iloc[-1])
    atr_h1 = float(calc_atr(h1, 14).iloc[-1])
    if pd.isna(ema20_h1) or pd.isna(ema50_h1) or pd.isna(atr_h1) or atr_h1 <= 0:
        return None, "ATR H1 nulo"

    reg = clasificar_regimen_h1(h1)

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

    hora_utc = _hora_utc(t, tz_velas)

    if sym == "GOLD":
        if hora_utc in GOLD_ROLLOVER_HORAS_UTC:
            return None, f"rollover GOLD: hora {hora_utc:02d} UTC bloqueada (cierre/reapertura iliquida)"
        if float(spread) > 0 and (float(spread) / atr_m15) > GOLD_MAX_SPREAD_ATR_M15:
            return None, f"spread/ATR GOLD alto: {float(spread):.2f}/{atr_m15:.2f} = {float(spread)/atr_m15:.2f} > {GOLD_MAX_SPREAD_ATR_M15:.2f}"

    if sym == "US100Cash":
        horas_bloqueo = US100_BLOQUEO_HORAS_UTC if us100_bloqueo_horas_utc is None else tuple(us100_bloqueo_horas_utc)
        if horas_bloqueo and hora_utc in horas_bloqueo:
            return None, f"sesion asiatica US100Cash: hora {hora_utc:02d} UTC bloqueada (21:00-02:00 UTC-6 iliquida)"

    bias_m15 = 1 if (ema8_m15 > ema20_m15 and c > ema20_m15) else (-1 if (ema8_m15 < ema20_m15 and c < ema20_m15) else 0)
    tend_m15_alc = bias_m15 > 0 and (ema8_m15 - ema20_m15) >= 0.12 * atr_m15
    tend_m15_baj = bias_m15 < 0 and (ema20_m15 - ema8_m15) >= 0.12 * atr_m15
    cierre_fuerte_alc = (h - c) <= MAX_MECHA_CONTRA * rango
    cierre_fuerte_baj = (c - l) <= MAX_MECHA_CONTRA * rango

    sym_u = str(sym or "").strip().upper()
    solo_pullback = sym_u in {s.upper() for s in AGIL_SOLO_PULLBACK_SIMBOLOS}
    sin_ruptura = sym_u in {s.upper() for s in AGIL_SIN_RUPTURA_SIMBOLOS}

    es_pb_alc = (
        ((tend_clara and bias_h1 > 0) or tend_m15_alc)
        and l <= ema20_m15 + 0.35 * atr_m15 and c > ema20_m15 and c > o
        and cuerpo >= 0.20 * atr_m15 and cierre_fuerte_alc
    )
    es_pb_baj = (
        ((tend_clara and bias_h1 < 0) or tend_m15_baj)
        and h >= ema20_m15 - 0.35 * atr_m15 and c < ema20_m15 and c < o
        and cuerpo >= 0.20 * atr_m15 and cierre_fuerte_baj
    )
    es_rup_alc = (
        c > prev_high and c > o and cuerpo >= 0.30 * atr_m15
        and cierre_fuerte_alc and (bias_h1 >= 0 or h1_plano or bias_m15 > 0)
    )
    es_rup_baj = (
        c < prev_low and c < o and cuerpo >= 0.30 * atr_m15
        and cierre_fuerte_baj and (bias_h1 <= 0 or h1_plano or bias_m15 < 0)
    )
    es_giro_alc = (
        c > o and cuerpo >= 0.35 * atr_m15 and cierre_fuerte_alc and c > ema8_m15 and c > ema20_m15
        and ((ema8_prev <= ema20_prev and ema8_m15 > ema20_m15) or (prev_c <= ema20_prev and c > ema20_m15))
    )
    es_giro_baj = (
        c < o and cuerpo >= 0.35 * atr_m15 and cierre_fuerte_baj and c < ema8_m15 and c < ema20_m15
        and ((ema8_prev >= ema20_prev and ema8_m15 < ema20_m15) or (prev_c >= ema20_prev and c < ema20_m15))
    )

    lado, patron, motivo = 0, "", ""
    if solo_pullback:
        # En simbolos solo-pullback (GOLD), priorizar PULLBACK_M15 para que RUPTURA_M15 nunca lo opaque.
        if es_pb_alc:
            lado, patron = 1, "PULLBACK_M15"
            h1_txt = "H1 alineado" if bias_h1 > 0 else ("H1 plano" if h1_plano else "H1 rezagado")
            motivo = f"pullback alcista EMA20 M15 ({ema20_m15:,.5g}, {h1_txt})"
        elif es_pb_baj:
            lado, patron = -1, "PULLBACK_M15"
            h1_txt = "H1 alineado" if bias_h1 < 0 else ("H1 plano" if h1_plano else "H1 rezagado")
            motivo = f"pullback bajista EMA20 M15 ({ema20_m15:,.5g}, {h1_txt})"
        elif es_rup_alc or es_rup_baj:
            return None, f"{sym} solo PULLBACK_M15 en AGIL: RUPTURA_M15 bloqueada (validado IS/OOS 2024-2026)"
        elif es_giro_alc or es_giro_baj:
            return None, f"{sym} solo PULLBACK_M15 en AGIL: GIRO_M15 bloqueada (validado IS/OOS 2024-2026)"
    elif sin_ruptura:
        # En simbolos sin RUPTURA_M15 (US100Cash), priorizar PULLBACK_M15 y bloquear RUPTURA_M15.
        if es_pb_alc:
            lado, patron = 1, "PULLBACK_M15"
            h1_txt = "H1 alineado" if bias_h1 > 0 else ("H1 plano" if h1_plano else "H1 rezagado")
            motivo = f"pullback alcista EMA20 M15 ({ema20_m15:,.5g}, {h1_txt})"
            if sym_u == "US100CASH" and len(h1) > US100_PB_ADX_CAIDA_VELAS_H1:
                adx_s = calc_adx(h1, 14)
                if adx_s is not None and len(adx_s) > US100_PB_ADX_CAIDA_VELAS_H1:
                    adx_actual = float(adx_s.iloc[-1])
                    adx_previo = float(adx_s.iloc[-1 - US100_PB_ADX_CAIDA_VELAS_H1])
                    if (
                        not pd.isna(adx_actual) and not pd.isna(adx_previo)
                        and abs(adx_actual) != float("inf") and abs(adx_previo) != float("inf")
                        and adx_actual < US100_PB_ADX_MAX and adx_actual < adx_previo
                    ):
                        return None, (
                            f"US100 PULLBACK: tendencia H1 agotándose "
                            f"(ADX {adx_actual:.1f}<{US100_PB_ADX_MAX:g} y cayendo)"
                        )
        elif es_pb_baj:
            lado, patron = -1, "PULLBACK_M15"
            h1_txt = "H1 alineado" if bias_h1 < 0 else ("H1 plano" if h1_plano else "H1 rezagado")
            motivo = f"pullback bajista EMA20 M15 ({ema20_m15:,.5g}, {h1_txt})"
        elif es_giro_alc:
            lado, patron = 1, "GIRO_M15"
            motivo = f"giro alcista M15 sobre EMA20 ({ema20_m15:,.5g})"
        elif es_giro_baj:
            lado, patron = -1, "GIRO_M15"
            motivo = f"giro bajista M15 bajo EMA20 ({ema20_m15:,.5g})"
        elif es_rup_alc or es_rup_baj:
            return None, f"{sym} sin RUPTURA_M15 en AGIL: RUPTURA_M15 bloqueada (PULLBACK_M15 activo)"
    else:
        # 1. Ruptura de canal M15 (acepta sesgo H1 alineado, H1 plano o estructura M15 ya girada; exige cierre fuerte)
        if es_rup_alc:
            lado, patron = 1, "RUPTURA_M15"
            motivo = f"ruptura alcista canal {DONCHIAN_M15} M15 ({prev_high:,.5g}) sesgo {'H1 alcista' if bias_h1 > 0 else 'M15 alcista'}"
        elif es_rup_baj:
            lado, patron = -1, "RUPTURA_M15"
            motivo = f"ruptura bajista canal {DONCHIAN_M15} M15 ({prev_low:,.5g}) sesgo {'H1 bajista' if bias_h1 < 0 else 'M15 bajista'}"
        # 2. Pullback a EMA20 M15: permite giro intradia M15 con H1 rezagado (riesgo ESTANDAR 0.15%)
        #    y reserva riesgo A+ (0.25%) para cuando H1 acompaña en TENDENCIA_FUERTE; exige cierre fuerte.
        elif es_pb_alc:
            lado, patron = 1, "PULLBACK_M15"
            h1_txt = "H1 alineado" if bias_h1 > 0 else ("H1 plano" if h1_plano else "H1 rezagado")
            motivo = f"pullback alcista EMA20 M15 ({ema20_m15:,.5g}, {h1_txt})"
        elif es_pb_baj:
            lado, patron = -1, "PULLBACK_M15"
            h1_txt = "H1 alineado" if bias_h1 < 0 else ("H1 plano" if h1_plano else "H1 rezagado")
            motivo = f"pullback bajista EMA20 M15 ({ema20_m15:,.5g}, {h1_txt})"
        # 3. Giro / cambio de impulso M15 (cruce EMA8/20 o quiebre limpio de EMA20 con cuerpo fuerte)
        elif es_giro_alc:
            lado, patron = 1, "GIRO_M15"
            motivo = f"giro alcista M15 sobre EMA20 ({ema20_m15:,.5g})"
        elif es_giro_baj:
            lado, patron = -1, "GIRO_M15"
            motivo = f"giro bajista M15 bajo EMA20 ({ema20_m15:,.5g})"

    if lado == 0:
        stxt = {1: "alcista", -1: "bajista", 0: "plano"}[bias_h1]
        mtxt = {1: "alcista", -1: "bajista", 0: "neutro"}[bias_m15]
        return None, f"sin patron M15 (H1 {stxt}, M15 {mtxt}, regimen {reg.regimen}, canal {prev_low:,.5g}-{prev_high:,.5g})"

    if patron == "RUPTURA_M15" and reg.regimen == REGIMEN_RANGO:
        return None, f"espera: ruptura pausada en regimen {REGIMEN_RANGO} (ADX={reg.adx_h1:.1f}, ATR_ratio={reg.atr_ratio:.2f})"

    if patron == "RUPTURA_M15" and reg.regimen == REGIMEN_TENDENCIA and bias_h1 != 0 and not h1_plano and lado != bias_h1:
        dir_h1 = "alcista" if bias_h1 > 0 else "bajista"
        return None, (
            f"contratendencia fuerte: RUPTURA_M15 bloqueada contra H1 {dir_h1} "
            f"en regimen {REGIMEN_TENDENCIA} (ADX={reg.adx_h1:.1f})"
        )

    if patron == "GIRO_M15":
        h1_contra = (tend_h1 == -lado) or (tend_clara and bias_h1 == -lado)
        h4_contra = (tend_h4 == -lado)
        if h1_contra and h4_contra:
            dir_contra = "alcistas" if lado < 0 else "bajistas"
            return None, f"contratendencia fuerte: GIRO_M15 bloqueado contra H1+H4 {dir_contra}"
        if reg.regimen == REGIMEN_TENDENCIA and bias_h1 != 0 and not h1_plano and lado != bias_h1:
            dir_h1 = "alcista" if bias_h1 > 0 else "bajista"
            return None, (
                f"contratendencia fuerte: GIRO_M15 bloqueado contra H1 {dir_h1} "
                f"en regimen {REGIMEN_TENDENCIA} (ADX={reg.adx_h1:.1f})"
            )

    if sym == "GOLD" and patron == "RUPTURA_M15":
        horas_asia_gold = (
            GOLD_RUPTURA_ASIA_HORAS_UTC
            if gold_ruptura_asia_horas_utc is None
            else tuple(gold_ruptura_asia_horas_utc)
        )
        if horas_asia_gold and hora_utc in horas_asia_gold:
            return None, (
                f"sesion asiatica GOLD: RUPTURA_M15 bloqueada en hora {hora_utc:02d} UTC "
                "(18:00-00:59 UTC-6 baja liquidez; pullback/giro permitidos)"
            )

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

    calidad = (
        CALIDAD_APLUS
        if (reg.regimen == REGIMEN_TENDENCIA and bias_h1 == lado and bias_m15 == lado and reg.atr_ratio >= 1.0)
        else CALIDAD_ESTANDAR
    )

    sym_u = str(sym).upper()
    # US100Cash: GIRO_M15 vendedor solo con H1 bajista; el filtro H4 de abajo sigue vigente.
    giro_vendedor_us100 = (sym_u == "US100CASH" and lado < 0 and patron == "GIRO_M15" and bias_h1 == -1)
    if sym_u in {s.upper() for s in AGIL_SOLO_COMPRAS_SIMBOLOS} and lado < 0 and not giro_vendedor_us100:
        return None, f"{sym} solo compras en AGIL: venta {patron} bloqueada (sesgo estructural alcista)"

    usa_perfil_h1 = sym_u in {s.upper() for s in PERFIL_H1_SIMBOLOS}
    if sym_u == "ETHUSD" and lado < 0:
        ventana = m15.iloc[-ETH_VENTA_RANGO_VELAS:]
        minimo = float(ventana["low"].min())
        maximo = float(ventana["high"].max())
        if maximo > minimo:
            posicion = (c - minimo) / (maximo - minimo)
            if posicion < ETH_VENTA_RANGO_MIN:
                return None, (
                    f"ETHUSD venta cerca del minimo del rango M15: {patron} "
                    f"en {posicion:.0%} del rango de {ETH_VENTA_RANGO_VELAS} velas "
                    f"(minimo {ETH_VENTA_RANGO_MIN:.0%})"
                )
    # ETHUSD: compra por ruptura M15 anticipada aunque EMA20/50 H1 sigan rezagadas.
    # Conserva los vetos de rango y tendencia fuerte, la regla anti-tarde y el filtro H4.
    ruptura_anticipada_eth = sym_u == "ETHUSD" and lado == 1 and patron == "RUPTURA_M15"
    if usa_perfil_h1:
        if bias_h1 != lado and not ruptura_anticipada_eth:
            dir_h1 = {1: "alcista", -1: "bajista", 0: "plano"}[bias_h1]
            return None, f"{sym} perfil H1 requiere alineacion H1: {patron} contra H1 {dir_h1}"
        if tend_h4 is not None and int(tend_h4) == -lado:
            dir_h4 = {1: "alcista", -1: "bajista", 0: "neutro"}.get(int(tend_h4), str(tend_h4))
            return None, f"{sym} perfil H1 requiere alineacion H4: {patron} contra H4 {dir_h4}"
        dist_sl = max(CRIPTO_SL_ATR_H1 * atr_h1, MIN_SL_SPREADS * max(float(spread), 0.0))
        dist_tp = CRIPTO_RR_OBJETIVO * dist_sl
    else:
        dist_sl = max(SL_ATR * atr_m15, MIN_SL_SPREADS * max(float(spread), 0.0))
        dist_tp = RR_OBJETIVO * dist_sl

    entrada = float(precio_actual)
    return SenalAgil(
        t=t,
        lado=lado,
        patron=patron,
        entrada=entrada,
        stop=entrada - lado * dist_sl,
        tp=entrada + lado * dist_tp,
        atr_m15=atr_m15,
        motivo=motivo,
        regimen=reg.regimen,
        calidad=calidad,
        h1_alineado=(bias_h1 == lado),
        atr_h1=(atr_h1 if usa_perfil_h1 else 0.0),
    ), f"{patron} {'COMPRA' if lado > 0 else 'VENTA'} [{calidad} | {reg.regimen}]"


def _compra_recuperacion_eth(
    m15: pd.DataFrame, h1: pd.DataFrame, precio_actual: float, spread: float,
    usadas: set[str], tend_h4: int | None,
) -> SenalAgil | None:
    """Compra de recuperacion ETHUSD cuando EMA20/EMA50 H1 aun muestran el sesgo bajista anterior.
    Exige recuperacion confirmada por las EMAs rapidas H1 y la estructura M15."""
    if m15 is None or len(m15) < max(50, DONCHIAN_M15 + 15) or h1 is None or len(h1) < 55:
        return None
    if tend_h4 is not None and int(tend_h4) == -1:
        return None
    t = m15.index[-1]
    if f"ETHUSD|{t}" in usadas:
        return None
    e20h = calc_ema(h1["close"], 20)
    e8h = float(calc_ema(h1["close"], 8).iloc[-1])
    e50h = float(calc_ema(h1["close"], 50).iloc[-1])
    eh = float(e20h.iloc[-1])
    atr_h1 = float(calc_atr(h1, 14).iloc[-1])
    atr_m15 = float(calc_atr(m15, 14).iloc[-1])
    e8 = float(calc_ema(m15["close"], 8).iloc[-1])
    e20 = float(calc_ema(m15["close"], 20).iloc[-1])
    e50 = float(calc_ema(m15["close"], 50).iloc[-1])
    vals = (e8h, eh, e50h, float(e20h.iloc[-4]), atr_h1, atr_m15, e8, e20, e50)
    if any(pd.isna(v) for v in vals) or atr_h1 <= 0 or atr_m15 <= 0:
        return None
    hc = float(h1["close"].iloc[-1])
    if not (eh < e50h and e8h > eh and hc > eh and eh > float(e20h.iloc[-4])):
        return None
    v = m15.iloc[-1]
    o, h, l, c = float(v["open"]), float(v["high"]), float(v["low"]), float(v["close"])
    cuerpo = c - o
    rango = max(h - l, 1e-9)
    if not (
        cuerpo > 0 and cuerpo >= 0.25 * atr_m15
        and (h - c) <= MAX_MECHA_CONTRA * rango
        and rango / atr_m15 <= MAX_RANGO_VELA_ATR
        and e8 > e20 > e50 and c > e20
        and l <= e20 + 0.35 * atr_m15
    ):
        return None
    precio = float(precio_actual)
    avance = (precio - c) / atr_m15
    if avance > MAX_MOV_ATR or avance < -MAX_RETROCESO_ATR:
        return None
    if (precio - e20) / atr_m15 > MAX_EXT_ACTUAL_ATR or (c - e20) / atr_m15 > MAX_EXT_ACTUAL_ATR:
        return None
    dist_sl = max(CRIPTO_SL_ATR_H1 * atr_h1, MIN_SL_SPREADS * max(float(spread), 0.0))
    reg = clasificar_regimen_h1(h1)
    return SenalAgil(
        t=t, lado=1, patron="PULLBACK_M15", entrada=precio,
        stop=precio-dist_sl, tp=precio+CRIPTO_RR_OBJETIVO*dist_sl,
        atr_m15=atr_m15,
        motivo=f"recuperacion alcista ETHUSD EMA20 M15 ({e20:,.5g}, H1 rapido y M15 alcistas; EMA20/50 H1 rezagadas)",
        regimen=reg.regimen, calidad=CALIDAD_ESTANDAR, h1_alineado=False, atr_h1=atr_h1,
    )


def evaluar(
    m15: pd.DataFrame,
    h1: pd.DataFrame,
    precio_actual: float,
    spread: float,
    sym: str,
    usadas: set[str],
    us100_bloqueo_horas_utc: tuple[int, ...] | None = None,
    gold_ruptura_asia_horas_utc: tuple[int, ...] | None = None,
    tz_velas=None,
    tend_h1: int | None = None,
    tend_h4: int | None = None,
    cargar_m15_sweep=None,
) -> tuple[SenalAgil | None, str]:
    sig, motivo = _evaluar_base(
        m15, h1, precio_actual, spread, sym, usadas,
        us100_bloqueo_horas_utc=us100_bloqueo_horas_utc,
        gold_ruptura_asia_horas_utc=gold_ruptura_asia_horas_utc,
        tz_velas=tz_velas, tend_h1=tend_h1, tend_h4=tend_h4,
    )
    # US100Cash 03:00-07:59 UTC: habilitar solo compras PULLBACK_M15, con todos los demás filtros.
    if (sig is None and sym == "US100Cash" and motivo.startswith("sesion asiatica US100Cash:")
            and (us100_bloqueo_horas_utc is None or tuple(us100_bloqueo_horas_utc) == US100_BLOQUEO_HORAS_UTC)):
        alternativa, _ = _evaluar_base(
            m15, h1, precio_actual, spread, sym, usadas,
            us100_bloqueo_horas_utc=(),
            gold_ruptura_asia_horas_utc=gold_ruptura_asia_horas_utc,
            tz_velas=tz_velas, tend_h1=tend_h1, tend_h4=tend_h4,
        )
        if alternativa is not None and alternativa.patron == "PULLBACK_M15" and alternativa.lado == 1:
            return alternativa, f"{alternativa.patron} COMPRA [{alternativa.calidad} | {alternativa.regimen}]"
        return None, motivo
    if sig is None and str(sym or "").strip().upper() == "ETHUSD":
        # Mantener la misma clave de deduplicacion que usa el motor base y el runner.
        clave_usada = m15 is not None and len(m15) > 0 and f"{sym}|{m15.index[-1]}" in usadas
        if not clave_usada:
            recuperacion = _compra_recuperacion_eth(m15, h1, precio_actual, spread, usadas, tend_h4)
            if recuperacion is not None:
                return recuperacion, f"{recuperacion.patron} COMPRA [{recuperacion.calidad} | {recuperacion.regimen}]"
    if sig is None and m15 is not None and len(m15) > 0:
        from . import estrategia_sweep as sweep
        # GOLD: conservar cualquier PULLBACK_M15 valido; SWEEP_M15 solo agrega oportunidades.
        if sweep.activo(sym) and f"{sym}|{m15.index[-1]}" not in usadas:
            datos = m15
            if cargar_m15_sweep is not None:
                try:
                    ampliado = cargar_m15_sweep()
                    if ampliado is not None and len(ampliado) >= len(m15) and ampliado.index[-1] == m15.index[-1]:
                        datos = ampliado
                except Exception:
                    datos = m15
            barrido, mot_barrido = sweep.evaluar(datos, h1, precio_actual, spread, sym, usadas)
            if barrido is not None:
                return barrido, mot_barrido
            if mot_barrido:
                motivo = f"{motivo} | {mot_barrido}"
    return sig, motivo


def verificar_anti_salto_ejecucion(
    lado: int,
    precio_senal: float,
    precio_ejec: float,
    dist_sl: float,
    max_salto_r: float = MAX_SALTO_EJECUCION_R,
    spread_usd: float = 0.0,
) -> tuple[bool, str]:
    """Rechaza aperturas a mercado solo si el precio vivo (Ask en COMPRA, Bid en VENTA) se desvio
    ADVERSAMENTE mas de max_salto_r * dist_sl respecto al precio de la senal (descontando el spread
    normal en COMPRA porque las velas/senal usan BID). Nunca bloquea un precio mejor (favorable)."""
    if max_salto_r <= 0 or dist_sl <= 0 or precio_senal <= 0 or precio_ejec <= 0:
        return True, ""
    spr = max(0.0, float(spread_usd or 0.0))
    if lado > 0:
        desv_adversa = max(0.0, (float(precio_ejec) - float(precio_senal)) - spr)
    else:
        desv_adversa = max(0.0, float(precio_senal) - float(precio_ejec))
    ratio = desv_adversa / float(dist_sl)
    if ratio > float(max_salto_r):
        dir_txt = "COMPRA" if lado > 0 else "VENTA"
        return False, (
            f"desviacion precio señal->vivo / anti-salto ejecucion ({dir_txt}: señal {precio_senal:,.5g} "
            f"vs vivo {precio_ejec:,.5g}, desv adversa {desv_adversa:,.5g} = {ratio * 100:.0f}% dist_sl > "
            f"{max_salto_r * 100:.0f}%)"
        )
    return True, ""


def calcular_trailing_estructural(
    m15: pd.DataFrame | None,
    lado: int,
    entrada: float,
    sl_actual: float,
    precio_actual: float,
    dist_min: float = 0.0,
) -> float | None:
    """Calcula un nuevo SL estructural en M15 (EMA20 + swing de ultimas 3 velas cerradas).
    Solo devuelve un valor si mejora estrictamente el SL actual, nunca queda por debajo de BE
    y respeta la distancia minima respecto al precio actual."""
    if m15 is None or len(m15) < max(25, TRAIL_SWING_VELAS + 14) or lado not in (1, -1):
        return None
    ema20_m15 = float(calc_ema(m15["close"], 20).iloc[-1])
    atr_m15 = float(calc_atr(m15, 14).iloc[-1])
    if pd.isna(ema20_m15) or pd.isna(atr_m15) or atr_m15 <= 0:
        return None
    dist = max(float(dist_min or 0.0), 0.0)
    if lado > 0:
        min_low = float(m15["low"].iloc[-TRAIL_SWING_VELAS:].min())
        cand = min(ema20_m15 - TRAIL_EMA_ATR * atr_m15, min_low - TRAIL_SWING_ATR * atr_m15)
        if cand < entrada:
            return None
        if sl_actual > 0 and cand <= sl_actual:
            return None
        if cand >= precio_actual - dist:
            return None
        return float(cand)
    max_high = float(m15["high"].iloc[-TRAIL_SWING_VELAS:].max())
    cand = max(ema20_m15 + TRAIL_EMA_ATR * atr_m15, max_high + TRAIL_SWING_ATR * atr_m15)
    if cand > entrada:
        return None
    if sl_actual > 0 and cand >= sl_actual:
        return None
    if cand <= precio_actual + dist:
        return None
    return float(cand)

def calcular_profit_lock_sl(
    lado: int,
    entrada: float,
    dist_r: float,
    max_r: float,
    sl_actual: float,
    precio_actual: float,
    dist_min: float = 0.0,
    escalones: tuple[tuple[float, float], ...] = PROFIT_LOCK_ESCALONES,
) -> float | None:
    """Calcula el piso minimo de SL por profit-lock progresivo segun el MFE (max_r) del runner.
    Solo devuelve un valor si mejora estrictamente el SL actual y queda del lado seguro del precio."""
    if lado not in (1, -1) or dist_r <= 0:
        return None
    piso_r = None
    for umbral_r, nivel_r in escalones:
        if max_r >= umbral_r:
            piso_r = nivel_r
    if piso_r is None:
        return None
    cand = float(entrada) + lado * float(piso_r) * float(dist_r)
    dist = max(float(dist_min or 0.0), 0.0)
    if lado > 0:
        if cand >= precio_actual - dist:
            if dist <= 0:
                return None
            cand = precio_actual - dist
        if cand < entrada:
            return None
        if sl_actual > 0 and cand <= sl_actual:
            return None
        return float(cand)
    if cand <= precio_actual + dist:
        if dist <= 0:
            return None
        cand = precio_actual + dist
    if cand > entrada:
        return None
    if sl_actual > 0 and cand >= sl_actual:
        return None
    return float(cand)


def calcular_ajuste_ema8_m15(
    m15: pd.DataFrame | None,
    lado: int,
    entrada: float,
    sl_actual: float,
    precio_actual: float,
    dist_min: float = 0.0,
    buffer_atr: float = EMA8_BUFFER_ATR,
) -> float | None:
    """Si la ultima vela M15 cerrada pierde EMA8 M15 en contra del runner, aprieta el SL
    al low (COMPRA) o high (VENTA) de esa vela con un pequeno colchon ATR."""
    if m15 is None or len(m15) < max(20, EMA8_PERIODO + 14) or lado not in (1, -1):
        return None
    ema8_m15 = float(calc_ema(m15["close"], EMA8_PERIODO).iloc[-1])
    atr_m15 = float(calc_atr(m15, 14).iloc[-1])
    if pd.isna(ema8_m15) or pd.isna(atr_m15) or atr_m15 <= 0:
        return None
    ultima = m15.iloc[-1]
    cierre = float(ultima["close"])
    buf = max(float(buffer_atr), 0.0) * atr_m15
    dist = max(float(dist_min or 0.0), 0.0)
    if lado > 0:
        if cierre >= ema8_m15:
            return None
        cand = float(ultima["low"]) - buf
        if cand >= precio_actual - dist:
            if dist <= 0:
                return None
            cand = precio_actual - dist
        if cand < entrada:
            return None
        if sl_actual > 0 and cand <= sl_actual:
            return None
        return float(cand)
    if cierre <= ema8_m15:
        return None
    cand = float(ultima["high"]) + buf
    if cand <= precio_actual + dist:
        if dist <= 0:
            return None
        cand = precio_actual + dist
    if cand > entrada:
        return None
    if sl_actual > 0 and cand >= sl_actual:
        return None
    return float(cand)


def calcular_sl_runner(
    m15: pd.DataFrame | None,
    lado: int,
    entrada: float,
    dist_r: float,
    max_r: float,
    sl_actual: float,
    precio_actual: float,
    dist_min: float = 0.0,
) -> tuple[float | None, str | None]:
    """Combina trailing estructural M15, profit-lock progresivo y perdida de EMA8 M15,
    devolviendo el SL mas protector que mejore estrictamente el SL actual."""
    cands: list[tuple[float, str]] = []
    sl_trail = calcular_trailing_estructural(m15, lado, entrada, sl_actual, precio_actual, dist_min=dist_min)
    if sl_trail is not None:
        cands.append((sl_trail, "trailing_estructural"))
    sl_lock = calcular_profit_lock_sl(lado, entrada, dist_r, max_r, sl_actual, precio_actual, dist_min=dist_min)
    if sl_lock is not None:
        cands.append((sl_lock, "profit_lock"))
    sl_ema8 = calcular_ajuste_ema8_m15(m15, lado, entrada, sl_actual, precio_actual, dist_min=dist_min)
    if sl_ema8 is not None:
        cands.append((sl_ema8, "perdida_ema8_m15"))
    if not cands:
        return None, None
    best = max(cands, key=lambda c: c[0]) if lado > 0 else min(cands, key=lambda c: c[0])
    return best[0], best[1]


def calcular_trailing_cripto_h1(
    lado: int,
    entrada: float,
    dist_r: float,
    atr_h1: float,
    max_precio: float,
    max_r: float,
    sl_actual: float,
    precio_actual: float,
    dist_min: float = 0.0,
    be_r: float = CRIPTO_BE_R,
    be_buffer_r: float = BE_BUFFER_R,
    trail_atr_h1: float = CRIPTO_TRAIL_ATR_H1,
) -> tuple[float | None, str | None]:
    """Gestion de runners AGIL para cripto (BTCUSD/ETHUSD) en escala ATR H1:
    - Break-even protegido (+0.15R) al alcanzar +2.0R (sin parcial temprano ni time-stop 2h).
    - Trailing amplio de 5.0 * ATR_H1 desde el extremo favorable alcanzado para dejar correr golazos >=3R.
    Devuelve (nuevo_sl, motivo) solo si mejora estrictamente sl_actual y respeta dist_min."""
    if lado not in (1, -1) or dist_r <= 0:
        return None, None
    dist = max(float(dist_min or 0.0), 0.0)
    cands: list[tuple[float, str]] = []

    if be_r > 0 and max_r >= be_r:
        cand_be = float(entrada) + lado * float(be_buffer_r) * float(dist_r)
        if lado > 0:
            if cand_be < precio_actual - dist and (sl_actual <= 0 or cand_be > sl_actual):
                cands.append((cand_be, "be_cripto_h1"))
        else:
            if cand_be > precio_actual + dist and (sl_actual <= 0 or cand_be < sl_actual):
                cands.append((cand_be, "be_cripto_h1"))

    if atr_h1 > 0 and trail_atr_h1 > 0 and max_precio > 0:
        cand_tr = float(max_precio) - lado * float(trail_atr_h1) * float(atr_h1)
        if lado > 0:
            if cand_tr < precio_actual - dist and (sl_actual <= 0 or cand_tr > sl_actual):
                cands.append((cand_tr, "trailing_cripto_h1"))
        else:
            if cand_tr > precio_actual + dist and (sl_actual <= 0 or cand_tr < sl_actual):
                cands.append((cand_tr, "trailing_cripto_h1"))

    if not cands:
        return None, None
    best = max(cands, key=lambda c: c[0]) if lado > 0 else min(cands, key=lambda c: c[0])
    return float(best[0]), best[1]
