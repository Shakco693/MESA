"""Familia DON — ruptura Donchian 200 H1, solo compras, con trailing ATR.

Hipótesis: las rupturas del máximo de 200 velas H1 continúan, porque entran compradores tardíos y saltan
stops. La ventaja está en DEJAR CORRER con un trailing, no en acertar: se gana el 27 % de las veces y las
ganadoras valen ~4 R.

De dónde sale. Búsqueda del 7/8-dic-2026: 396 backtests de 11 familias clásicas sobre 10 años descartaron
todo lo demás (la reversión a la media pierde en los tres instrumentos; las ventas no aportan en ninguno).
Revalidado después con la historia larga de BRAIN —Oro 22,5 años, Nasdaq 12,6— y con la estructura del
`BTC_H1_BREAKOUT` que ya corre en producción, que usa trailing en vez de TP fijo.

Evidencia (Donchian 200, solo compras, SL 1,5 ATR, trail 6 ATR, 120 velas, spread real descontado):

    instrumento   n    PF   acierto  R medio  caída   racha    t    vs 400 carteras al azar
    US100Cash    372  1,69   28,8%   +0,499   18,7R    12   +3,28   percentil 100 %
    GOLD         398  1,71   26,1%   +0,532   36,4R    14   +2,89   percentil 100 %

La prueba contra el azar es la que manda: una estrategia solo-compras en un activo que sube puede estar
capturando la deriva. Con Donchian 50 el Oro salía indistinguible del azar (percentil 48); con 200, los dos
lo baten. La ruptura de 200 velas sí aporta por encima de estar largo.

Lo que NO está medido todavía (ver research/don/PROTOCOLO.md): walk-forward, deslizamiento, por sesión.
Por eso nace en EXPERIMENTAL con riesgo 0,10 %, no en ACTIVA.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ESTADOS_OPERA = ("ACTIVA", "EXPERIMENTAL")
DESPLIEGUE = Path(__file__).resolve().parent.parent / "research" / "don" / "despliegue.json"
VELAS_H1 = 1200           # 200 del canal + 200 de la EMA + margen


@dataclass(frozen=True)
class ParamsDON:
    donchian_n: int = 150       # el máximo que hay que romper (8-dic: era 200, ver canal_150 del despliegue)
    ema_regimen: int = 200      # solo se compra por encima de esta EMA (sobre velas H1)
    regimen_dias: int = 0       # >0: el régimen lo decide una EMA de ESTE nº de velas DIARIAS.
                                # 0 = comportamiento de siempre (EMA200 sobre H1 ≈ 8 días de mercado).
                                # En Oro, 200 días. Ver `evaluar` y research/familias/ORO.md.
    atr_n: int = 14
    sl_atr: float = 1.5         # stop inicial
    trail_atr: float = 6.0      # el stop sigue al máximo a esta distancia (ATR de la entrada)
    tp_atr: float = 12.0        # TP de seguridad: la Mesa exige SL y TP; la salida real es el trailing
    max_velas: int = 120        # salida por tiempo (5 días en H1)
    solo_compras: bool = True   # las ventas no aportan en ninguno de los dos (PF 0,96 y 1,02)
    max_chase_atr: float = 0.0
    max_spread_atr: float = 0.0  # 0 = apagado. Con 0,12 la ventaja de BTCUSD y ETHUSD desaparece (ADR-0026)


@dataclass
class SenalDON:
    lado: int                   # siempre +1 mientras solo_compras
    t: pd.Timestamp             # vela H1 que rompió
    entrada: float
    stop: float
    tp: float
    atr: float
    maximo: float               # el máximo de 200 velas que se rompió
    motivo: str


def despliegue() -> dict:
    try:
        return json.loads(DESPLIEGUE.read_text(encoding="utf-8"))
    except Exception:
        return {"estado": "SOMBRA", "simbolos": [], "params": {}}


def params_desplegados(simbolo: str | None = None) -> ParamsDON:
    """Params del despliegue, con el ajuste de ESE instrumento encima si lo tiene.

    `params_por_simbolo` existe porque el canal no rinde igual en todos. Al acortarlo a 150 el 8-dic para
    abrir mas operaciones, GOLD cayo al percentil 91 contra 400 carteras aleatorias y BTCUSD al 93, por
    debajo del liston de 95 del proyecto; US100Cash (98) y ETHUSD (99) lo mantuvieron. Asi que acortan
    solo esos dos y los otros siguen a 200, que es donde los cuatro daban 98-100.

    Sin instrumento devuelve los globales: vale para lo que no depende del canal (trailing, max_velas)."""
    d = despliegue()
    base = dict(d.get("params") or {})
    if simbolo:
        base.update((d.get("params_por_simbolo") or {}).get(simbolo) or {})
    try:
        return ParamsDON(**{k: v for k, v in base.items() if k in ParamsDON.__dataclass_fields__})
    except Exception:
        return ParamsDON()


def atr(h1: pd.DataFrame, n: int) -> float:
    h, l, c = h1["high"], h1["low"], h1["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    v = float(tr.rolling(n).mean().iloc[-1])
    return v if v == v and v > 0 else 0.0


def evaluar(h1: pd.DataFrame, p: ParamsDON, usadas: set | None = None,
            d1: pd.DataFrame | None = None) -> tuple[SenalDON | None, str]:
    """Mira la ÚLTIMA vela H1 cerrada. Devuelve (señal lista para entrar, motivo) o (None, motivo).

    Mismo código en la investigación y en vivo: lo único que cambia es de dónde vienen las velas.

    `d1` solo hace falta si el instrumento usa `regimen_dias` (hoy, Oro). Se pasan velas DIARIAS
    CERRADAS: el régimen se decide con el último día completo, nunca con el que está en curso."""
    usadas = usadas or set()
    falta = p.donchian_n + p.ema_regimen + p.atr_n + 5
    if len(h1) < falta:
        return None, f"faltan velas H1 ({len(h1)} de {falta})"
    c = h1["close"]
    t = h1.index[-1]
    if str(t) in usadas:
        return None, f"la vela H1 de {t:%d-%b %H:%M} ya se evaluó"
    cierre = float(c.iloc[-1])
    if p.regimen_dias:
        # El régimen medido en DÍAS, no en horas. La EMA200 sobre H1 son ocho días de mercado: en un
        # activo que se mueve por ciclos de años eso no es el régimen, es ruido reciente. Medido sobre
        # 25,5 años de Oro, cambiarlo sube el percentil contra el azar del 93,0 % al 96,2 % —cruza por
        # primera vez el listón de 95 del proyecto—, baja la caída de 36,4 a 27,1 R y sube el R por
        # unidad de caída de 5,81 a 6,62. Cuesta operaciones: 304 en vez de 403.
        if d1 is None or len(d1) < p.regimen_dias + 2:
            return None, (f"faltan velas D1 para el régimen de {p.regimen_dias} días "
                          f"({0 if d1 is None else len(d1)})")
        cd = d1["close"]
        ema = float(cd.ewm(span=p.regimen_dias, adjust=False).mean().iloc[-1])
        ref = float(cd.iloc[-1])              # el último día CERRADO, no el precio de ahora
        if ref <= ema:
            return None, (f"régimen diario bajista: cierre del {d1.index[-1]:%d-%b} {ref:,.5g} "
                          f"≤ EMA{p.regimen_dias}d {ema:,.5g}")
    else:
        ema = float(c.ewm(span=p.ema_regimen, adjust=False).mean().iloc[-1])
        if p.solo_compras and cierre <= ema:
            return None, f"régimen bajista: cierre {cierre:,.5g} ≤ EMA{p.ema_regimen} {ema:,.5g}"
    a = atr(h1, p.atr_n)
    if a <= 0:
        return None, "ATR no disponible"
    if "spread_px" in h1.columns and p.max_spread_atr > 0:
        sp = float(h1["spread_px"].iloc[-1])
        if sp > 0 and (sp / a) > p.max_spread_atr:
            return None, f"bloqueo Edge407: spread/ATR {sp / a:.2%} > {p.max_spread_atr:.0%}"
    maximo = float(h1["high"].iloc[-(p.donchian_n + 1):-1].max())      # máximo SIN la vela actual
    minimo = float(h1["low"].iloc[-(p.donchian_n + 1):-1].min())
    if cierre > maximo and (p.regimen_dias or cierre > ema):
        chase = (cierre - maximo) / a
        if p.max_chase_atr > 0 and chase > p.max_chase_atr:
            return None, f"entrada tardía bloqueada: exceso {chase:.2f} ATR > {p.max_chase_atr:g} ATR"
        stop = cierre - p.sl_atr * a
        tp = cierre + p.tp_atr * a
        return SenalDON(1, t, cierre, stop, tp, a, maximo,
                        f"ruptura del máximo de {p.donchian_n} velas H1 ({maximo:,.5g}) con régimen alcista"
                        f"{f' (EMA{p.regimen_dias} diaria)' if p.regimen_dias else ''}; "
                        f"stop {p.sl_atr:g} ATR, trailing {p.trail_atr:g} ATR"), "señal DON lista"
    if not p.solo_compras and cierre < minimo and not p.regimen_dias and cierre < ema:
        chase = (minimo - cierre) / a
        if p.max_chase_atr > 0 and chase > p.max_chase_atr:
            return None, f"entrada bajista tardía bloqueada: exceso {chase:.2f} ATR > {p.max_chase_atr:g} ATR"
        stop = cierre + p.sl_atr * a
        tp = cierre - p.tp_atr * a
        return SenalDON(-1, t, cierre, stop, tp, a, minimo,
                        f"ruptura bajista Donchian {p.donchian_n} H1 ({minimo:,.5g}); "
                        f"stop {p.sl_atr:g} ATR, trailing {p.trail_atr:g} ATR"), "señal DON lista"
    return None, (f"sin ruptura: cierre {cierre:,.5g} ≤ máximo de {p.donchian_n} velas {maximo:,.5g} "
                  f"(falta {maximo - cierre:,.5g})")


def trailing(entrada: float, atr_entrada: float, maximo_desde_entrada: float, p: ParamsDON, lado: int = 1) -> float:
    """Stop que sigue al máximo alcanzado desde la entrada. Nunca por debajo del inicial, nunca baja.

    El ATR es el de la ENTRADA, no el actual: si no, una subida de volatilidad alejaría el stop de golpe."""
    if lado < 0:
        return min(entrada + p.sl_atr * atr_entrada, maximo_desde_entrada + p.trail_atr * atr_entrada)
    return max(entrada - p.sl_atr * atr_entrada, maximo_desde_entrada - p.trail_atr * atr_entrada)
