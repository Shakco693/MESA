"""Familia DIA — tendencia en velas DIARIAS: cruce EMA 20/50 en D1 más ruptura del canal de 20 días.

Hipótesis: más lento es menos ruido. DON mira H1 y entra en la ruptura de 150-200 velas; DIA mira el
día completo, exige que las medias diarias estén cruzadas Y que el día cierre fuera del canal de 20
días. Opera **los dos lados**, que es lo que DON no puede hacer: DON solo compra, así que no abre
nada mientras el régimen es bajista — y Oro y Bitcoin lo están casi la mitad del tiempo.

De dónde sale. Búsqueda del 13-dic-2026 (research/familias/PROTOCOLO.md): cinco familias con las
hipótesis fijadas ANTES de medir, 13 variantes × 2 instrumentos. Murieron cuatro —el retroceso en
tendencia no replica, la reversión a la media pierde con t −3,93 en Bitcoin, la compresión no llega
en los dos y la ruptura del rango de apertura falla en ambos—. Sobrevivió esta.

Evidencia (EMA 20/50 D1 + canal 20 días, SL 1,5 ATR H1, trail 6 ATR, 120 velas, spread descontado):

    instrumento   n    PF   acierto  R medio   caída    t     percentil   walk-forward   meseta
    BTCUSD       228  2,50   33,8%   +1,187   17,0R  +3,63     100 %       5 de 5        24/24
    GOLD         312  1,51   24,4%   +0,381   22,8R  +2,24      99,5 %     6 de 9        24/24

**Solo opera BTCUSD.** Oro pasa la estadística pero falla el walk-forward: tres bloques negativos de
nueve (2010-2012, 2016-2018, 2022-2024), todos tramos de rango lateral prolongado donde un sistema de
tendencia se desangra. Quitarle el lado corto lo deja en 7 de 9, mejor pero todavía no es 9 de 9, y
además le quita justo lo que aportaba de diversificación. Queda en grado C y en SOLO_ANALIZA.

Lo que hay que seguir mirando: el lado corto —la parte realmente nueva— es la más débil (t +1,32 en
Bitcoin y +0,69 en Oro), y el 44,7 % de sus operaciones nacen con una de DON ya abierta. Pasa el
listón del 50 % que tumbó a la versión H4 (86-91 %), pero DIA no es independiente de DON: es una
prima lejana.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ESTADOS_OPERA = ("ACTIVA", "EXPERIMENTAL")
FAMILIA = "DIA"
DESPLIEGUE = Path(__file__).resolve().parent.parent / "research" / "familias" / "despliegue.json"
VELAS_H1 = 3600           # ~150 días. La EMA50 DIARIA necesita margen para converger: con 100
                          # días el valor inicial todavía pesa un 0,25 %, con 150 baja a 0,03 %.
                          # El ciclo solo trae 900 velas (le bastan a DON), así que DIA pide las suyas.


@dataclass(frozen=True)
class ParamsDIA:
    ema_rapida: int = 20        # medias sobre velas DIARIAS, no H1
    ema_lenta: int = 50
    canal_dias: int = 20        # el día tiene que cerrar fuera del canal de estos días
    atr_n: int = 14             # el ATR sigue siendo de H1: es el que dimensiona el stop
    sl_atr: float = 1.5
    trail_atr: float = 6.0
    tp_atr: float = 12.0        # TP de seguridad; la salida real es el trailing
    max_velas: int = 120


@dataclass
class SenalDIA:
    lado: int                   # +1 compra, −1 venta
    t: pd.Timestamp             # día D1 que generó la señal
    entrada: float
    stop: float
    tp: float
    atr: float
    nivel: float                # el extremo del canal que se rompió
    motivo: str


def despliegue() -> dict:
    try:
        return json.loads(DESPLIEGUE.read_text(encoding="utf-8"))
    except Exception:
        return {"estado": "SOMBRA", "simbolos": [], "params": {}}


def opera(simbolo: str) -> bool:
    """La familia opera ese instrumento. Oro queda fuera a propósito: ver la cabecera."""
    d = despliegue()
    return d.get("estado") in ESTADOS_OPERA and simbolo in (d.get("simbolos") or [])


def params_desplegados(simbolo: str | None = None) -> ParamsDIA:
    d = despliegue()
    base = dict(d.get("params") or {})
    if simbolo:
        base.update((d.get("params_por_simbolo") or {}).get(simbolo) or {})
    try:
        return ParamsDIA(**{k: v for k, v in base.items() if k in ParamsDIA.__dataclass_fields__})
    except Exception:
        return ParamsDIA()


def atr_h1(h1: pd.DataFrame, n: int) -> float:
    h, l, c = h1["high"], h1["low"], h1["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    v = float(tr.rolling(n).mean().iloc[-1])
    return v if v == v and v > 0 else 0.0


def diarias(h1: pd.DataFrame) -> pd.DataFrame:
    """Velas diarias a partir de las H1 CERRADAS, descartando el día en curso.

    El último día del remuestreo está a medias salvo que la última vela H1 sea la que cierra el día.
    Operar con un día incompleto sería mirar el futuro al revés: se decidiría con una vela que aún
    puede cambiar. Se descarta siempre el último.
    """
    d1 = h1[["open", "high", "low", "close"]].resample("1D").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return d1.iloc[:-1]


def evaluar(h1: pd.DataFrame, p: ParamsDIA, usadas: set | None = None) -> tuple[SenalDIA | None, str]:
    """Mira el ÚLTIMO DÍA COMPLETO. Devuelve (señal lista para entrar, motivo) o (None, motivo).

    Mismo criterio que la investigación: la señal del día D se opera al día siguiente, y `usadas`
    impide que el mismo día dispare más de una vez durante las 24 h en que sigue siendo el último.
    """
    usadas = usadas or set()
    falta = (p.ema_lenta + p.canal_dias + 5) * 24
    if len(h1) < falta:
        return None, f"faltan velas H1 ({len(h1)} de ~{falta})"
    d1 = diarias(h1)
    if len(d1) < p.ema_lenta + p.canal_dias + 2:
        return None, f"faltan días completos ({len(d1)} de {p.ema_lenta + p.canal_dias + 2})"

    dia = d1.index[-1]
    if str(dia.date()) in usadas:
        return None, f"el día {dia:%d-%b} ya se evaluó"

    c = d1["close"]
    rapida = float(c.ewm(span=p.ema_rapida, adjust=False).mean().iloc[-1])
    lenta = float(c.ewm(span=p.ema_lenta, adjust=False).mean().iloc[-1])
    cierre = float(c.iloc[-1])
    techo = float(d1["high"].iloc[-(p.canal_dias + 1):-1].max())      # el canal NO incluye el día de la señal
    suelo = float(d1["low"].iloc[-(p.canal_dias + 1):-1].min())

    if rapida > lenta and cierre > techo:
        lado, nivel, texto = 1, techo, f"máximo de {p.canal_dias} días ({techo:,.5g})"
    elif rapida < lenta and cierre < suelo:
        lado, nivel, texto = -1, suelo, f"mínimo de {p.canal_dias} días ({suelo:,.5g})"
    else:
        cruce = "alcista" if rapida > lenta else "bajista"
        dentro = techo >= cierre >= suelo
        return None, (f"día {dia:%d-%b}: medias {cruce} pero "
                      + ("el cierre sigue dentro del canal" if dentro
                         else "la ruptura va contra el cruce de medias"))

    a = atr_h1(h1, p.atr_n)
    if a <= 0:
        return None, "ATR H1 no disponible"
    precio = float(h1["close"].iloc[-1])
    stop = precio - lado * p.sl_atr * a
    tp = precio + lado * p.tp_atr * a
    return SenalDIA(lado, dia, precio, stop, tp, a, nivel,
                    f"cierre diario rompe el {texto} con medias EMA{p.ema_rapida}/{p.ema_lenta} "
                    f"{'alcistas' if lado > 0 else 'bajistas'}; stop {p.sl_atr:g} ATR, "
                    f"trailing {p.trail_atr:g} ATR"), "señal DIA lista"


def trailing(entrada: float, atr_entrada: float, extremo_desde_entrada: float, lado: int,
             p: ParamsDIA) -> float:
    """Stop que sigue al extremo alcanzado. Nunca afloja; el ATR es el de la ENTRADA.

    Para una compra el extremo es el máximo y el stop sube; para una venta es el mínimo y baja.
    """
    inicial = entrada - lado * p.sl_atr * atr_entrada
    seguido = extremo_desde_entrada - lado * p.trail_atr * atr_entrada
    return max(inicial, seguido) if lado > 0 else min(inicial, seguido)
