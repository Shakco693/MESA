"""Roles deterministas: 1 Radar, 4 Gráficos, 5 Escéptico + propuesta base del Jefe.

La MISMA función `analizar` alimenta el backtest y el ciclo en vivo, para que lo que se
valida en histórico sea exactamente lo que se opera.
Todos los DataFrames deben contener SOLO velas cerradas.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from .indicators import atr, bollinger, donchian, ema

# Velas cerradas que se pasan a `analizar` (iguales en backtest y en vivo: las EMAs dependen de la ventana)
VENTANA = {"H1": 900, "H4": 260, "D1": 120}


@dataclass(frozen=True)
class Params:
    # Por defecto = variante E (ronda 2, elegida por PF in-sample según regla pre-registrada).
    # OJO: en 2019-2026 la misma variante da PF 1.03 (38 ops): ventaja NO demostrada. Ver README.
    familia: str = "ema_h4"        # donchian_h1 | ema_h4 (cruce EMA20/80 H4) | ema_h4_pullback
    ema_rapida: int = 20
    ema_lenta: int = 80
    atr_tf: str = "H4"             # ATR para SL/TP: H1 o H4
    donchian_n: int = 20
    donchian_largo: int = 200      # el canal que opera DON
    atr_n: int = 14
    sl_atr: float = 1.5
    tp_atr: float = 3.0
    max_ext_atr: float = 3.0       # no perseguir: distancia máx. a EMA50 H1 en ATRs
    bb_n: int = 20


@dataclass
class Radar:
    precio: float
    atr: float
    tend_h1: int
    tend_h4: int
    tend_d1: int
    ext_atr: float                 # (close - EMA50 H1) / ATR
    atr_h4: float = 0.0
    ema_h4: int = 0                # +1 EMA rápida > lenta en H4, -1 al revés
    cruce_h4: int = 0              # +1/-1 si el cruce ocurrió en la vela H4 que ACABA de cerrar
    pullback_h1: int = 0           # +1/-1 si H1 recupera la EMA20 tras retroceso, a favor de ema_h4
    # Tendencia de RÉGIMEN: la decide el par de medias, sin exigir que el cierre esté del lado correcto.
    # Solo la usa el voto del consenso de los instrumentos ajustados; tend_* sigue mandando en todo lo demás.
    reg_h1: int = 0
    reg_h4: int = 0
    reg_d1: int = 0


@dataclass
class Graficos:
    dc_alto: float
    dc_bajo: float
    ruptura: int                   # +1 alcista, -1 bajista, 0 nada
    bb_sup: float
    bb_inf: float
    bb_expansion: bool
    estructura: int                # +1 HH/HL, -1 LH/LL, 0 mixta
    soporte: float
    resistencia: float
    # Canal LARGO (200 velas): es el que dispara la familia DON, la única con ventaja demostrada
    # (PF 1,68-1,87 en BTCUSD, ETHUSD, GOLD y US100Cash, percentil 99-100 contra el azar).
    # Sin esto el agente informaba de un canal de 20 velas que ninguna estrategia opera.
    dc_alto_largo: float = 0.0
    dc_bajo_largo: float = 0.0
    dist_ruptura_atr: float = 0.0  # cuánto falta para romper el máximo largo, en ATR (<0 = ya roto)


@dataclass
class Propuesta:
    accion: str                    # COMPRA / VENTA / ESPERAR
    entrada: float = 0.0
    sl: float = 0.0
    tp: float = 0.0
    confianza: int = 0
    rr: float = 0.0
    motivos: list[str] = field(default_factory=list)
    vetos: list[str] = field(default_factory=list)
    radar: Radar | None = None
    graficos: Graficos | None = None

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- Rol 1: Radar
def _regimen(df: pd.DataFrame, fast: int, slow: int) -> int:
    """Tendencia por el PAR de medias: +1 si EMA rápida > EMA lenta, −1 al revés, 0 si no hay datos.

    `_tendencia` exige además que el CIERRE esté del lado correcto de la media rápida, así que cualquier
    retroceso dentro de una tendencia la pone en 0 y tira 10-15 puntos del consenso. El 7-dic-2026 el Oro
    pasó el día entero con H4 y D1 en 0 por eso: su par de medias llevaba todo el día bajista (EMA50 H4
    3.687 < EMA200 3.816 y EMA20 D1 3.747 < EMA50 3.914) mientras el precio rebotaba por encima de la
    rápida. Medido sobre ~5,5 meses, usar el régimen sube las señales de 1,36 a 1,79 al día en el Oro,
    de 1,13 a 1,35 en el Nasdaq y de 1,31 a 1,56 en EURUSD."""
    if len(df) < slow + 2:
        return 0
    c = df["close"]
    f, s = ema(c, fast).iloc[-1], ema(c, slow).iloc[-1]
    if np.isnan(f) or np.isnan(s):
        return 0
    return 1 if f > s else -1 if f < s else 0


def _tendencia(df: pd.DataFrame, fast: int, slow: int) -> int:
    if len(df) < slow + 2:
        return 0
    c = df["close"]
    f, s = ema(c, fast).iloc[-1], ema(c, slow).iloc[-1]
    if np.isnan(f) or np.isnan(s):
        return 0
    last = c.iloc[-1]
    if last > f > s:
        return 1
    if last < f < s:
        return -1
    return 0


def radar(h1: pd.DataFrame, h4: pd.DataFrame, d1: pd.DataFrame, p: Params = Params()) -> Radar:
    a = float(atr(h1, p.atr_n).iloc[-1])
    e50 = float(ema(h1["close"], 50).iloc[-1])
    c = float(h1["close"].iloc[-1])
    a4, est, cruce, pb = 0.0, 0, 0, 0
    if len(h4) > p.ema_lenta + 2:
        a4 = float(atr(h4, p.atr_n).iloc[-1])
        diff = ema(h4["close"], p.ema_rapida) - ema(h4["close"], p.ema_lenta)
        d0, d1_ = float(diff.iloc[-1]), float(diff.iloc[-2])
        est = 1 if d0 > 0 else (-1 if d0 < 0 else 0)
        # el cruce solo "cuenta" en el ciclo horario en que cierra esa vela H4 (una sola señal)
        h4_recien_cerrada = h1.index[-1] + pd.Timedelta(hours=1) == h4.index[-1] + pd.Timedelta(hours=4)
        if h4_recien_cerrada and not np.isnan(d1_) and np.sign(d0) != np.sign(d1_) and est != 0:
            cruce = est
    if est != 0 and len(h1) > 30:
        e20 = ema(h1["close"], 20)
        cl = h1["close"]
        cruzo = (cl.iloc[-1] - e20.iloc[-1]) * est > 0 and (cl.iloc[-2] - e20.iloc[-2]) * est <= 0
        retrocedio = bool((((cl.iloc[-6:-1] - e20.iloc[-6:-1]) * est) < 0).any())
        pb = est if (cruzo and retrocedio) else 0
    return Radar(
        precio=c,
        atr=a,
        tend_h1=_tendencia(h1, 50, 200),
        tend_h4=_tendencia(h4, 50, 200),
        tend_d1=_tendencia(d1, 20, 50),
        reg_h1=_regimen(h1, 50, 200),
        reg_h4=_regimen(h4, 50, 200),
        reg_d1=_regimen(d1, 20, 50),
        ext_atr=(c - e50) / a if a > 0 else 0.0,
        atr_h4=a4,
        ema_h4=est,
        cruce_h4=cruce,
        pullback_h1=pb,
    )


# ------------------------------------------------------------- Rol 4: Gráficos
def _swings(df: pd.DataFrame, k: int = 3) -> tuple[list[float], list[float]]:
    h, l = df["high"].to_numpy(), df["low"].to_numpy()
    highs, lows = [], []
    for i in range(k, len(df) - k):
        if h[i] == h[i - k : i + k + 1].max():
            highs.append(float(h[i]))
        if l[i] == l[i - k : i + k + 1].min():
            lows.append(float(l[i]))
    return highs, lows


def graficos(h1: pd.DataFrame, p: Params = Params()) -> Graficos:
    dch, dcl = donchian(h1, p.donchian_n)
    c = float(h1["close"].iloc[-1])
    hi, lo = float(dch.iloc[-1]), float(dcl.iloc[-1])
    ruptura = 1 if c > hi else (-1 if c < lo else 0)
    bl, _, bu = bollinger(h1["close"], p.bb_n)
    width = (bu - bl)
    exp = bool(width.iloc[-1] > width.rolling(100).mean().iloc[-1]) if len(h1) > 120 else False
    sh, sl = _swings(h1.iloc[-120:])
    estructura = 0
    if len(sh) >= 2 and len(sl) >= 2:
        if sh[-1] > sh[-2] and sl[-1] > sl[-2]:
            estructura = 1
        elif sh[-1] < sh[-2] and sl[-1] < sl[-2]:
            estructura = -1
    soporte = max([x for x in sl if x < c], default=lo)
    resistencia = min([x for x in sh if x > c], default=hi)
    # canal largo: lo que mira DON. `dist_ruptura_atr` es la distancia al disparo en ATR, que es la
    # forma honesta de decir "cerca" o "lejos" sin depender de la escala del instrumento.
    n_l = min(p.donchian_largo, len(h1) - 1)
    hi_l = float(h1["high"].iloc[-(n_l + 1):-1].max()) if n_l > 1 else hi
    lo_l = float(h1["low"].iloc[-(n_l + 1):-1].min()) if n_l > 1 else lo
    a = float(atr(h1, p.atr_n).iloc[-1])
    dist = (hi_l - float(h1["close"].iloc[-1])) / a if a > 0 else 0.0
    return Graficos(hi, lo, ruptura, float(bu.iloc[-1]), float(bl.iloc[-1]), exp, estructura, soporte, resistencia,
                    dc_alto_largo=hi_l, dc_bajo_largo=lo_l, dist_ruptura_atr=round(dist, 2))


# ---------------------------------------------------------- Propuesta + score
def proponer(r: Radar, g: Graficos, p: Params = Params()) -> Propuesta:
    """Señal base según la familia. SL/TP por ATR. Score de confianza común a todas las familias."""
    if p.familia == "donchian_h1":
        lado, gatillo = g.ruptura, f"ruptura Donchian{p.donchian_n} H1"
    elif p.familia == "ema_h4":
        lado, gatillo = r.cruce_h4, f"cruce EMA{p.ema_rapida}/{p.ema_lenta} H4"
    elif p.familia == "ema_h4_pullback":
        lado, gatillo = r.pullback_h1, f"pullback H1 a EMA20 con EMA{p.ema_rapida}/{p.ema_lenta} H4"
    else:
        raise ValueError(p.familia)
    a = r.atr_h4 if p.atr_tf == "H4" else r.atr
    if lado == 0 or a <= 0:
        return Propuesta("ESPERAR", confianza=0, motivos=[f"sin gatillo ({gatillo})"], radar=r, graficos=g)
    accion = "COMPRA" if lado > 0 else "VENTA"
    entrada = r.precio
    sl = entrada - lado * p.sl_atr * a
    tp = entrada + lado * p.tp_atr * a
    conf, mot = 40, [f"{gatillo} {'alcista' if lado > 0 else 'bajista'}"]
    for nombre, t, pts in (("H4", r.tend_h4, 20), ("D1", r.tend_d1, 10), ("H1", r.tend_h1, 10)):
        if t == lado:
            conf += pts
            mot.append(f"tendencia {nombre} a favor")
    if g.estructura == lado:
        conf += 10
        mot.append("estructura de mercado a favor")
    if g.bb_expansion:
        conf += 5
        mot.append("Bollinger en expansión")
    if lado * r.ext_atr > p.max_ext_atr:
        conf -= 20
        mot.append(f"precio extendido {r.ext_atr:+.1f} ATR de EMA50 (persecución)")
    return Propuesta(accion, entrada, sl, tp, int(max(0, min(100, conf))), p.tp_atr / p.sl_atr, mot, [], r, g)


# ------------------------------------------------------------ Rol 5: Escéptico
def esceptico(prop: Propuesta, spread_usd: float, max_spread: float = 80.0, min_rr: float = 1.5,
              noticia_alto_impacto: bool = False, veto_tendencia: bool = True) -> Propuesta:
    """Busca razones para NO operar. Los vetos son duros: la acción pasa a ESPERAR."""
    if prop.accion == "ESPERAR":
        return prop
    lado = 1 if prop.accion == "COMPRA" else -1
    r = prop.radar
    v = []
    if spread_usd > max_spread:
        v.append(f"spread {spread_usd:g} > {max_spread:g}")
    if noticia_alto_impacto:
        v.append("noticia de alto impacto reciente")
    if veto_tendencia and r is not None and (r.tend_h4 == -lado or r.tend_d1 == -lado):
        v.append("contra tendencia (H4/D1)")
    # R:R efectivo descontando el spread (se paga al entrar)
    riesgo = abs(prop.entrada - prop.sl) + spread_usd
    premio = abs(prop.tp - prop.entrada) - spread_usd
    rr = premio / riesgo if riesgo > 0 else 0.0
    prop.rr = round(rr, 2)
    if rr < min_rr:
        v.append(f"R:R efectivo {rr:.2f} < {min_rr}")
    prop.vetos.extend(v)
    if v:
        prop.motivos.append("Escéptico veta: " + "; ".join(v))
        prop.accion = "ESPERAR"
    return prop


def analizar(h1: pd.DataFrame, h4: pd.DataFrame, d1: pd.DataFrame, spread_usd: float,
             p: Params = Params(), max_spread: float = 80.0, min_rr: float = 1.5,
             noticia_alto_impacto: bool = False) -> Propuesta:
    r = radar(h1, h4, d1, p)
    g = graficos(h1, p)
    return esceptico(proponer(r, g, p), spread_usd, max_spread, min_rr, noticia_alto_impacto)
