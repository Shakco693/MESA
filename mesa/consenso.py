"""Modo CONSENSO EXPERIMENTAL (pedido del usuario 2026-12-06): cuando la estrategia del instrumento no da señal,
cada agente vota con su punto de vista y el Jefe opera si el consenso es claro.

NO es una estrategia validada: ninguna prueba histórica respalda estos votos. Por eso:
- solo con MODO=demo y CONSENSO=1; riesgo 0,10 %; todos los filtros duros y la política de cartera siguen activos;
- SL 1,5 ATR H1 y TP 3 ATR H1 (RR 2); espera entre entradas de consenso del mismo instrumento configurable con
  ESPERA_CONSENSO_HORAS (0 = sin espera, el valor por defecto en demo; ESPERA_H = 4 h es la de siempre);
- regla de corte propia en vigilancia (se apaga sola si pierde).
"""
from __future__ import annotations

from dataclasses import dataclass

from .strategy import Graficos, Propuesta, Radar

UMBRAL = 70          # puntos a favor (de 100) para proponer = confianza mínima del Jefe. Es el valor POR DEFECTO:
MARGEN = 45          # a favor − en contra.  cada instrumento puede traer el suyo (config: UMBRAL/MARGEN_CONSENSO_<SIMBOLO>,
                     # solo en demo y nunca en BTCUSD) y se pasa a puntuar()/proponer() en `umbral`/`margen`.
RIESGO_PCT = 0.10
# Geometría corregida el 10-dic-2026 tras la auditoría de las pérdidas (ADR-0015).
# El stop de 1,5 ATR estaba DENTRO del ruido: las ocho posiciones de Oro y Nasdaq del 10-dic se
# cerraron por stop entre las 07:20 y las 08:37 y, ya fuera, el mercado hizo lo que la señal decía
# (llegaron a +0,61 y +1,22 R). Ninguna alcanzó su TP, que estaba a 2 R.
# Barrido de 16 combinaciones sobre 10 años, total y caída máxima:
#   Oro       1,5/3,0 -> -237,5 R (caída 264,6)  ·  2,5/4,5 -> -82,9 R (caída 106,6)
#   Nasdaq    1,5/3,0 -> -742,0 R (caída 747,0)  ·  2,5/4,5 -> -253,5 R (caída 260,2)
# 3,0/4,5 es aún mejor, pero su R:R teórico es 1,50 y el Escéptico exige >= 1,50 ya DESCONTADO el
# spread: se vetaría siempre. 2,5/4,5 da 1,80 y sobrevive al filtro.
SL_ATR, TP_ATR = 2.5, 4.5
MAX_PERSECUCION_ATR = 2.5          # tope general
PERSECUCION_CONGELADA = {"BTCUSD": 2.5}


def max_persecucion(sym: str | None = None) -> float:
    """Cuánto puede haberse alejado el precio de su EMA50 H1, en ATR, y aun así entrar.

    Historia de este número. Estaba en 2,5; el 7-dic-2026 se subió a 3,0 porque medido sobre ~5,5 meses
    duplicaba las señales. Ese mismo día la autopsia de las 10 operaciones del consenso mostró que el filtro
    hacía falta: dos entraron a −2,6 ATR —imposibles con 2,5— y perdieron 118,48 USD, y el fallo de fondo de
    todas ellas era entrar cuando el movimiento ya había ocurrido. Más señales no eran mejores señales.
    Vuelto a 2,5.

    BTCUSD se queda en 2,5: el usuario lo congeló el 2026-12-07 porque funciona, y ningún ajuste hecho para
    Nasdaq, Oro o EURUSD puede cambiarle el comportamiento."""
    return PERSECUCION_CONGELADA.get(sym or "", MAX_PERSECUCION_ATR)
ESPERA_H = 4
FAMILIA = "CONSENSO"


@dataclass
class Voto:
    agente: str
    lado: int          # +1 compra, −1 venta, 0 neutral
    puntos: int
    razon: str


def _t(x: int) -> str:
    return {1: "alcista", -1: "bajista", 0: "neutral"}[x]


def votos(r: Radar, g: Graficos, sesgo_noticias: float | None, fng: int | None, funding: float | None,
          sent: tuple[int, str] | None = None, regimen: bool = False) -> list[Voto]:
    """sent: (lado, razón) del agente de Sentimiento del instrumento; si se da, sustituye la regla F&G/funding.

    `regimen=True`: la tendencia la decide el PAR de medias (`Radar.reg_*`) en vez de exigir además que el
    cierre esté del lado correcto de la rápida. Un retroceso dentro de la tendencia deja de poner el voto en
    0 y de tirar 10-15 puntos. Se activa por instrumento (nunca en BTCUSD); ver mesa/strategy.py::_regimen."""
    h1, h4, d1 = (r.reg_h1, r.reg_h4, r.reg_d1) if regimen else (r.tend_h1, r.tend_h4, r.tend_d1)
    como = "medias EMA50/200" if regimen else "precio vs EMA50/200"
    v = [
        Voto("Radar", h1, 10, f"tendencia H1 {_t(h1)} ({como})"),
        Voto("Radar", h4, 15, f"tendencia H4 {_t(h4)}"),
        Voto("Radar", d1, 10, f"tendencia D1 {_t(d1)} (contexto)"),
        Voto("Gráficos", g.estructura, 20, f"estructura H1 {_t(g.estructura)} (máximos/mínimos)"),
        Voto("Gráficos", g.ruptura, 15, {1: "rompe el máximo de 20 velas H1", -1: "rompe el mínimo de 20 velas H1",
                                         0: "precio dentro del canal de 20 velas"}[g.ruptura]),
    ]
    if g.bb_expansion and g.ruptura:
        v.append(Voto("Gráficos", g.ruptura, 10, "volatilidad en expansión acompañando la ruptura"))
    else:
        v.append(Voto("Gráficos", 0, 10, "sin expansión de volatilidad"))
    if sesgo_noticias is not None and abs(sesgo_noticias) >= 0.3:
        v.append(Voto("Noticias", 1 if sesgo_noticias > 0 else -1, 10, f"titulares con sesgo {sesgo_noticias:+.1f}"))
    else:
        v.append(Voto("Noticias", 0, 10, "sin sesgo claro en los titulares"))
    # Sentimiento: contexto, peso pequeño (no veta)
    if sent is not None:
        v.append(Voto("Sentimiento", int(sent[0]), 10, sent[1] or "sentimiento neutral"))
    elif fng is not None and fng <= 25:
        v.append(Voto("Sentimiento", 1, 10, f"miedo extremo (F&G {fng}): contexto contrario favorece compras"))
    elif fng is not None and fng >= 75:
        v.append(Voto("Sentimiento", -1, 10, f"codicia extrema (F&G {fng}): contexto contrario favorece ventas"))
    elif funding is not None and abs(funding) >= 0.0005:
        v.append(Voto("Sentimiento", -1 if funding > 0 else 1, 10, f"funding {funding*100:.3f}% saturado"))
    else:
        v.append(Voto("Sentimiento", 0, 10, "sentimiento neutral o no aplica"))
    return v


def puntuar(vs: list[Voto], umbral: int | None = None, margen: int | None = None) -> tuple[int, int, int]:
    """(lado, puntos a favor, puntos en contra). Lado 0 si no hay consenso.

    `umbral`/`margen`: los de ESTE instrumento (config.Settings.umbral_consenso/margen_consenso).
    None = los globales UMBRAL/MARGEN, que son los que usa BTCUSD siempre."""
    u = UMBRAL if umbral is None else int(umbral)
    m = MARGEN if margen is None else int(margen)
    comp = sum(x.puntos for x in vs if x.lado > 0)
    vent = sum(x.puntos for x in vs if x.lado < 0)
    lado = 1 if comp > vent else -1 if vent > comp else 0
    favor, contra = (comp, vent) if lado > 0 else (vent, comp)
    if lado == 0 or favor < u or favor - contra < m:
        return 0, favor, contra
    return lado, favor, contra


def proponer(r: Radar, g: Graficos, vs: list[Voto], horas_desde_ultima: float | None,
             espera_h: float | None = None, sym: str | None = None,
             umbral: int | None = None, margen: int | None = None) -> Propuesta:
    """`espera_h`: horas entre entradas de consenso del mismo instrumento (ESPERA_CONSENSO_HORAS).
    0 = sin espera (por defecto en demo); None = la de siempre (ESPERA_H).
    `umbral`/`margen`: los de ESTE instrumento; None = los globales (70/45)."""
    espera_h = ESPERA_H if espera_h is None else float(espera_h)
    u = UMBRAL if umbral is None else int(umbral)
    m = MARGEN if margen is None else int(margen)
    lado, favor, contra = puntuar(vs, u, m)
    resumen = [f"{x.agente}: {'COMPRA' if x.lado > 0 else 'VENTA' if x.lado < 0 else '—'} ({x.puntos}) {x.razon}" for x in vs]
    if lado == 0:
        falta = max(u - favor, m - (favor - contra), 0)
        return Propuesta("ESPERAR", confianza=0, radar=r, graficos=g, motivos=[
            f"consenso insuficiente: {favor} a favor / {contra} en contra (necesita ≥ {u} y margen ≥ {m}; faltan {falta})"]
            + resumen)
    if espera_h > 0 and horas_desde_ultima is not None and horas_desde_ultima < espera_h:
        return Propuesta("ESPERAR", confianza=0, radar=r, graficos=g, motivos=[
            f"consenso {'COMPRA' if lado > 0 else 'VENTA'} {favor}, pero hubo una entrada de consenso hace "
            f"{horas_desde_ultima:.1f} h (espera {espera_h:g} h)"] + resumen)
    tope_pers = max_persecucion(sym)
    if lado * r.ext_atr > tope_pers:
        return Propuesta("ESPERAR", confianza=0, radar=r, graficos=g, motivos=[
            f"consenso {'COMPRA' if lado > 0 else 'VENTA'} {favor}, pero el precio está a {r.ext_atr:+.1f} ATR de la EMA50 H1: "
            f"no se persigue (máx {tope_pers:g}); re-evaluar cerca de la EMA50 H1"] + resumen)
    if r.atr <= 0:
        return Propuesta("ESPERAR", confianza=0, radar=r, graficos=g, motivos=["ATR H1 no disponible"])
    e = r.precio
    return Propuesta("COMPRA" if lado > 0 else "VENTA", e, e - lado * SL_ATR * r.atr, e + lado * TP_ATR * r.atr,
                     confianza=int(min(100, favor)), rr=TP_ATR / SL_ATR, radar=r, graficos=g,
                     motivos=[f"CONSENSO EXPERIMENTAL {favor} a favor / {contra} en contra"] + resumen)
