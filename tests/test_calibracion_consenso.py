"""Calibración del consenso del 2026-12-07: Oro, Nasdaq y EURUSD a 55/35; Bitcoin congelado en 70/45.

Por qué 55/35. Con 70/45 el consenso disparaba entre 0,04 y 0,08 veces al día por instrumento —una señal
cada ~20 días— y la Mesa pasó dos días enteros sin abrir nada fuera de Bitcoin. Medido sobre ~5,5 meses de
velas H1 con la historia real de VIX y USDX y la persecución ya en 3,0 ATR (señales por día):

    umbral/margen   70/45   65/40   60/40   55/35   50/25   (suelo duro del código: 50/25)
    GOLD             0,05    0,54    0,56    1,28    1,37
    US100Cash        0,04    0,55    0,59    1,13    1,23
    EURUSD           0,08    0,81    0,83    1,27    1,32
    BTCUSD           0,00    0,00    0,02    0,95    1,04   ← congelado, se queda en 70/45

55/35 deja ~1,2 señales al día por instrumento sin bajar al suelo. Sigue siendo mayoría clara: 55 puntos de
100 con 35 de margen son cuatro agentes de acuerdo y ninguno en contra.

Las pruebas de abajo reproducen las velas H1 REALES del 7-dic-2026 que decidieron la calibración.
"""
from types import SimpleNamespace

import pytest

from mesa import consenso
from mesa.config import load_settings
from mesa.risk import Contexto, puede_operar
from mesa.runner import limites

CLAVES = [f"{p}_CONSENSO_{s}" for p in ("UMBRAL", "MARGEN")
          for s in ("GOLD", "US100CASH", "EURUSD", "BTCUSD")]
CALIBRADO = {"UMBRAL_CONSENSO_GOLD": 55, "MARGEN_CONSENSO_GOLD": 35,
             "UMBRAL_CONSENSO_US100CASH": 55, "MARGEN_CONSENSO_US100CASH": 35,
             "UMBRAL_CONSENSO_EURUSD": 55, "MARGEN_CONSENSO_EURUSD": 35}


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
def test_la_calibracion_es_55_35_salvo_bitcoin(s):
    for sym in ("GOLD", "US100Cash", "EURUSD"):
        assert (s.umbral_consenso(sym), s.margen_consenso(sym)) == (55, 35)
    assert (s.umbral_consenso("BTCUSD"), s.margen_consenso("BTCUSD")) == (70, 45)


def test_el_umbral_del_instrumento_es_su_confianza_minima(s):
    """Si no, una propuesta de 55 puntos en Oro la tumbaría el filtro de riesgo con «confianza 55 < 70»."""
    assert s.min_confianza_de("GOLD") == 55
    assert s.min_confianza_de("BTCUSD") == 70
    base = dict(modo="demo", cuenta_demo=True, pausado=False, spread_usd=0.5, posiciones_propias=0,
                ops_hoy=0, pnl_hoy=0.0, balance_inicio_dia=10_000.0)
    assert puede_operar(Contexto(confianza=55, **base), limites(s, 1.0, "GOLD"))[0]
    assert not puede_operar(Contexto(confianza=55, **base), limites(s, 80.0, "BTCUSD"))[0]


# ---------------------------------------------------------------- velas reales del 7-dic-2026
def test_nasdaq_7dic_02h_abre_con_55_y_no_con_70(s):
    """Vela H1 de las 02:00: VENTA 60 a favor / 0 en contra, precio a −2,1 ATR de la EMA50.
    Los 60 puntos salen de H4 15 + D1 10 + estructura 20 + ruptura 15 (H1 neutral y VIX plano ese día).
    Con 70/45 se quedaba fuera; con 55/35 abre. Fue una de las 2 operaciones del día."""
    r, g = R(h1=0, h4=-1, d1=-1, ext=-2.1, precio=26782.0, atr=157.0), G(estructura=-1, ruptura=-1)
    p = propuesta(s, "US100Cash", r, g, sent=0)
    assert p.accion == "VENTA" and p.confianza == 60
    assert p.sl > p.entrada > p.tp                                  # SL arriba y TP abajo, como toca
    # el MISMO cuadro en Bitcoin (70/45) sigue sin abrir: está congelado
    assert propuesta(s, "BTCUSD", r, g, sent=0).accion == "ESPERAR"


def test_eurusd_7dic_06h_abre_con_55(s):
    """Vela de las 06:00: VENTA 65 / 0 (H1 10 + H4 15 + D1 10 + estructura 20 + dólar fuerte 10).
    Con 70/45 tampoco llegaba."""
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
    """Con H4 y D1 saliendo del neutral, el Oro llega a 65 y con 55/35 abre."""
    r, g = R(h1=0, h4=-1, d1=-1, ext=0.9, precio=3757.0, atr=21.5), G(estructura=-1)
    p = propuesta(s, "GOLD", r, g, sent=-1)
    assert p.accion == "VENTA" and p.confianza == 55


# ---------------------------------------------------------------- Bitcoin congelado
def test_bitcoin_no_cambia_con_ninguna_de_las_dos_palancas(s):
    """Umbral 70/45 y persecución 2,5: las dos palancas que se movieron hoy lo dejan igual."""
    assert consenso.max_persecucion("BTCUSD") == 2.5
    assert (s.umbral_consenso("BTCUSD"), s.margen_consenso("BTCUSD")) == (70, 45)
    # 60 puntos y precio a 2,8 ATR: los otros tres abren, Bitcoin no, por las dos razones a la vez
    r, g = R(h1=-1, h4=-1, d1=-1, ext=-2.8, precio=47000.0, atr=800.0), G(estructura=-1)
    assert propuesta(s, "GOLD", r, g, sent=-1).accion == "VENTA"
    assert propuesta(s, "BTCUSD", r, g, sent=-1).accion == "ESPERAR"
