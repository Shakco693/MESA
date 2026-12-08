"""Calibración del consenso del 2026-12-07 (tarde): Oro 60/40, Nasdaq 55/35, EURUSD 60/40.
Bitcoin congelado en 70/45.

Por la mañana se puso 55/35 a los tres contando sólo CUÁNTAS señales salían. Por la tarde el replay
(`aas_diag/replay_umbral.py`, sólo lectura) volvió a pasar cada vela H1 cerrada por el código REAL del
servicio —`radar`/`graficos`, el voto por RÉGIMEN que ahora usan estos tres instrumentos, el VIX y el USDX
de cada momento, la persecución 3,0 ATR, el escéptico, la regla anti-entrada tardía y «una señal = una
operación»— y además RESOLVIÓ cada señal sobre las velas siguientes con el SL/TP reales (1,5 / 3,0 ATR H1).

Como los titulares del pasado no se pueden recuperar, se midió en dos escenarios que acotan la realidad:
A (Noticias vota 0) y B (Noticias acompaña al lado dominante). Ventana de 32 días, suma de R:

    umbral/margen     70/45        60/40          55/35          50/30
    GOLD        A    4 op  +2R   106 op  +23R   150 op   −7R   153 op   −4R
                B  106 op +23R   153 op   −4R   294 op  +44R   297 op  +50R
    US100Cash   A    7 op +14R    86 op  +14R   102 op  +16R   109 op  +11R
                B   86 op +14R   109 op  +11R   255 op  +72R   263 op  +76R
    EURUSD      A    8 op  +7R    92 op  +55R    92 op  +55R    92 op  +55R
                B   92 op +55R    92 op  +55R   340 op  +72R   349 op  +76R

De ahí sale un umbral por instrumento, que es justo para lo que se hicieron las claves:
  · GOLD 60/40 — con 55/35 el escenario conservador se pone en NEGATIVO (−7R en 150 operaciones).
  · US100Cash 55/35 — es el único de los tres que gana en los dos escenarios al aflojar (+16R / +72R).
  · EURUSD 60/40 — con 60/40 da las MISMAS 92 operaciones y los mismos +55R en los dos escenarios;
    bajar a 55/35 añade 248 operaciones que sólo rinden +0,21R cada una.

70/45 queda descartado para los tres: con los titulares planos dispara 4-8 veces en 32 días (el problema
que se quería arreglar). El suelo duro del código sigue siendo 50/25 y nadie baja de ahí.

Detalle en aas_diag/umbral_replay_report.md y aas_diag/replay_umbral_out.txt.

Las pruebas de abajo reproducen velas H1 REALES del 7-dic-2026 con la calibración elegida.
"""
from types import SimpleNamespace

import pytest

from mesa import consenso
from mesa.config import load_settings
from mesa.risk import Contexto, puede_operar
from mesa.runner import limites

CLAVES = [f"{p}_CONSENSO_{s}" for p in ("UMBRAL", "MARGEN")
          for s in ("GOLD", "US100CASH", "EURUSD", "BTCUSD")]
CALIBRADO = {"UMBRAL_CONSENSO_GOLD": 60, "MARGEN_CONSENSO_GOLD": 40,
             "UMBRAL_CONSENSO_US100CASH": 55, "MARGEN_CONSENSO_US100CASH": 35,
             "UMBRAL_CONSENSO_EURUSD": 60, "MARGEN_CONSENSO_EURUSD": 40}


@pytest.fixture
def s(monkeypatch, tmp_path):
    """Settings con la calibración de producción, sin leer el .env real del usuario."""
    for k in list(CLAVES) + ["MODO", "MIN_CONFIANZA", "SIMBOLOS", "CONSENSO"]:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MODO", "demo")
    for k, v in CALIBRADO.items():
        monkeypatch.setenv(k, str(v))
    monkeypatch.setattr("mesa.config.ROOT", tmp_path)
    (tmp_path / ".env").write_text("", encoding="utf-8")
    return load_settings(tmp_path / ".env")


def R(h1=0, h4=0, d1=0, ext=0.0, precio=100.0, atr=1.0):
    return Radar_(h1, h4, d1, ext, precio, atr)


def Radar_(h1, h4, d1, ext, precio, atr):
    from mesa.strategy import Radar
    return Radar(precio=precio, atr=atr, atr_h4=atr, tend_h1=h1, tend_h4=h4, tend_d1=d1,
                 ema_h4=h4, cruce_h4=0, ext_atr=ext)


def G(estructura=0, ruptura=0, bb=False):
    from mesa.strategy import Graficos
    return Graficos(dc_alto=110.0, dc_bajo=90.0, ruptura=ruptura, bb_sup=108.0, bb_inf=92.0,
                    bb_expansion=bb, estructura=estructura, soporte=90.0, resistencia=110.0)


def propuesta(s, sym, r, g, sent=0):
    vs = consenso.votos(r, g, None, None, None, sent=(sent, ""))
    return consenso.proponer(r, g, vs, None, espera_h=0, sym=sym,
                             umbral=s.umbral_consenso(sym), margen=s.margen_consenso(sym))


# ---------------------------------------------------------------- la calibración
def test_cada_instrumento_tiene_el_suyo_y_bitcoin_no_se_toca(s):
    """Un umbral por instrumento, que es para lo que existen las claves UMBRAL/MARGEN_CONSENSO_<SIMBOLO>."""
    assert (s.umbral_consenso("GOLD"), s.margen_consenso("GOLD")) == (60, 40)
    assert (s.umbral_consenso("US100Cash"), s.margen_consenso("US100Cash")) == (55, 35)
    assert (s.umbral_consenso("EURUSD"), s.margen_consenso("EURUSD")) == (60, 40)
    assert (s.umbral_consenso("BTCUSD"), s.margen_consenso("BTCUSD")) == (70, 45)


def test_ninguno_baja_del_suelo_duro(s):
    """El suelo 50/25 es del código: ni esta calibración ni el .env pueden bajar de ahí."""
    for sym in ("GOLD", "US100Cash", "EURUSD", "BTCUSD"):
        assert s.umbral_consenso(sym) >= 50 and s.margen_consenso(sym) >= 25


def test_el_umbral_del_instrumento_es_su_confianza_minima(s):
    """Si no, una propuesta de 60 puntos en Oro la tumbaría el filtro de riesgo con «confianza 60 < 70»."""
    assert s.min_confianza_de("GOLD") == 60
    assert s.min_confianza_de("US100Cash") == 55
    assert s.min_confianza_de("BTCUSD") == 70
    base = dict(modo="demo", cuenta_demo=True, pausado=False, spread_usd=0.5, posiciones_propias=0,
                ops_hoy=0, pnl_hoy=0.0, balance_inicio_dia=10_000.0)
    assert puede_operar(Contexto(confianza=60, **base), limites(s, 1.0, "GOLD"))[0]
    assert not puede_operar(Contexto(confianza=60, **base), limites(s, 80.0, "BTCUSD"))[0]


# ---------------------------------------------------------------- velas reales del 7-dic-2026
def test_nasdaq_7dic_02h_abre_con_55_y_no_con_70(s):   # el Nasdaq se queda en 55/35
    """Vela H1 de las 02:00: VENTA 60 a favor / 0 en contra, precio a −2,1 ATR de la EMA50.
    Los 60 puntos salen de H4 15 + D1 10 + estructura 20 + ruptura 15 (H1 neutral y VIX plano ese día).
    Con 70/45 se quedaba fuera; con 55/35 abre. Fue una de las 2 operaciones del día."""
    r, g = R(h1=0, h4=-1, d1=-1, ext=-2.1, precio=26782.0, atr=157.0), G(estructura=-1, ruptura=-1)
    p = propuesta(s, "US100Cash", r, g, sent=0)
    assert p.accion == "VENTA" and p.confianza == 60
    assert p.sl > p.entrada > p.tp                                  # SL arriba y TP abajo, como toca
    # el MISMO cuadro en Bitcoin (70/45) sigue sin abrir: está congelado
    assert propuesta(s, "BTCUSD", r, g, sent=0).accion == "ESPERAR"


def test_eurusd_7dic_06h_abre_con_60(s):
    """Vela de las 06:00: VENTA 65 / 0 (H1 10 + H4 15 + D1 10 + estructura 20 + dólar fuerte 10).
    Con 70/45 no llegaba; con el 60/40 elegido entra de sobra."""
    r, g = R(h1=-1, h4=-1, d1=-1, ext=-0.7, precio=1.0817, atr=0.0013), G(estructura=-1)
    p = propuesta(s, "EURUSD", r, g, sent=-1)
    assert p.accion == "VENTA" and p.confianza == 65


def test_nasdaq_7dic_19h_llego_a_70_pero_el_precio_estaba_estirado(s):
    """La única vez que el Nasdaq tocó 70 puntos hoy (19:00) el precio estaba a −3,5 ATR de su EMA50.
    El filtro de persecución (3,0) la veta igualmente: por eso bajar el umbral no basta por sí solo."""
    r, g = R(h1=-1, h4=-1, d1=-1, ext=-3.5, precio=26350.0, atr=157.0), G(estructura=-1, ruptura=-1)
    p = propuesta(s, "US100Cash", r, g, sent=-1)
    assert p.accion == "ESPERAR" and "no se persigue" in " ".join(p.motivos)


def test_oro_7dic_no_abria_con_ningun_umbral_legal(s):
    """El Oro pasó el día con las tres tendencias en neutral: su mejor puntuación fueron 35 puntos
    (estructura 20 + H4 15). Ni bajando al suelo de 50 habría abierto; no es cuestión de umbral."""
    r, g = R(h1=0, h4=0, d1=0, ext=1.4, precio=3760.7, atr=21.5), G(estructura=-1)
    vs = consenso.votos(r, g, None, None, None, sent=(-1, ""))
    favor = max(sum(x.puntos for x in vs if x.lado > 0), sum(x.puntos for x in vs if x.lado < 0))
    assert favor == 30                                              # estructura 20 + sentimiento 10
    assert propuesta(s, "GOLD", r, g, sent=-1).accion == "ESPERAR"
    assert consenso.proponer(r, g, vs, None, espera_h=0, sym="GOLD", umbral=50, margen=25).accion == "ESPERAR"


def test_oro_si_abre_cuando_sus_tendencias_se_alinean(s):
    """Con H4 y D1 fuera del neutral el Oro llega a 55 puntos, que con su 60/40 TODAVÍA no bastan;
    hace falta que H1 acompañe (65). Es exactamente la diferencia entre 55/35 y 60/40 en el Oro, y la
    que evita las 10 entradas seguidas de la misma idea que el replay vio hoy con 55/35."""
    r, g = R(h1=0, h4=-1, d1=-1, ext=0.9, precio=3757.0, atr=21.5), G(estructura=-1)
    assert propuesta(s, "GOLD", r, g, sent=-1).accion == "ESPERAR"          # 55 puntos: se queda fuera
    p = propuesta(s, "GOLD", R(h1=-1, h4=-1, d1=-1, ext=0.9, precio=3757.0, atr=21.5), g, sent=-1)
    assert p.accion == "VENTA" and p.confianza == 65


# ---------------------------------------------------------------- Bitcoin congelado
def test_bitcoin_mantiene_su_umbral_de_70(s):
    """La persecución volvió a 2,5 para todos tras la autopsia del 7-dic; lo que sigue separando a Bitcoin
    es su umbral, que nadie le toca."""
    assert consenso.max_persecucion("BTCUSD") == 2.5
    assert (s.umbral_consenso("BTCUSD"), s.margen_consenso("BTCUSD")) == (70, 45)
    # 65 puntos, dentro del tope de persecución: pasa el umbral del Oro (sea 55 o 60) y no el de Bitcoin
    r, g = R(h1=-1, h4=-1, d1=-1, ext=-2.0, precio=47000.0, atr=800.0), G(estructura=-1)
    assert propuesta(s, "GOLD", r, g, sent=-1).accion == "VENTA"
    assert propuesta(s, "BTCUSD", r, g, sent=-1).accion == "ESPERAR"
