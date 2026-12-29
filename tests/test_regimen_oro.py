"""Métrica de tendencia por RÉGIMEN: la decide el par de medias, no el cierre. Caso del Oro, 7-dic-2026.

`_tendencia` exige dos cosas a la vez: que las medias estén en orden Y que el cierre esté del lado correcto
de la rápida. Cualquier retroceso dentro de una tendencia pone el voto en 0 y tira 10-15 puntos del consenso.

El Oro pasó el 7-dic entero así. Sus medias llevaban todo el día bajistas —EMA50 H4 3.687 < EMA200 3.816 y
EMA20 D1 3.747 < EMA50 3.914— mientras el precio rebotaba por encima de la rápida. Resultado: H4 y D1 votaron
0 las 22 velas del día, el techo del Oro fueron 30 puntos y no abrió ni una vez.

Medido sobre ~5,5 meses (señales al día, umbral 55/35 y persecución 3,0):

    variante                         GOLD   US100Cash  EURUSD   BTCUSD
    estricta (la de siempre)         1,36      1,13      1,31     0,06
    par de medias a media fuerza     1,40      1,15      1,33     0,06
    RÉGIMEN (par de medias)          1,79      1,35      1,56     0,06   ← elegida

Y sobre las velas del propio 7-dic, el Oro pasa de 0 señales a 10 (de 13:00 a 22:00, VENTA 55/10).
BTCUSD no la usa: está congelado.
"""
import pytest

from mesa import consenso
from mesa.config import load_settings
from mesa.strategy import Graficos, Radar, _regimen, _tendencia

import numpy as np
import pandas as pd

CLAVES = [f"{p}_CONSENSO_{s}" for p in ("UMBRAL", "MARGEN", "REGIMEN")
          for s in ("GOLD", "US100CASH", "EURUSD", "BTCUSD")]


@pytest.fixture
def s(monkeypatch, tmp_path):
    for k in list(CLAVES) + ["MODO", "MIN_CONFIANZA", "SIMBOLOS", "CONSENSO"]:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MODO", "demo")
    for sym in ("GOLD", "US100CASH", "EURUSD"):
        monkeypatch.setenv(f"UMBRAL_CONSENSO_{sym}", "55")
        monkeypatch.setenv(f"MARGEN_CONSENSO_{sym}", "35")
    monkeypatch.setattr("mesa.config.ROOT", tmp_path)
    (tmp_path / ".env").write_text("", encoding="utf-8")
    return load_settings(tmp_path / ".env")


def serie(valores):
    """DataFrame con el cierre pedido, suficientemente largo para una EMA200."""
    n = 400
    c = list(np.linspace(valores[0], valores[0], n - len(valores))) + list(valores)
    i = pd.date_range("2026-01-01", periods=n, freq="h")
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c}, index=i)


# ---------------------------------------------------------------- la métrica
def test_el_regimen_lo_decide_el_par_de_medias():
    """Precio cayendo largo y luego un rebote: la estricta se pone en 0, el régimen aguanta en −1."""
    bajada = list(np.linspace(100.0, 60.0, 300)) + list(np.linspace(60.0, 72.0, 40))
    df = serie(bajada)
    assert _tendencia(df, 50, 200) == 0          # el rebote dejó el cierre por encima de la EMA50
    assert _regimen(df, 50, 200) == -1           # pero las medias siguen en orden bajista


def test_cuando_todo_esta_alineado_las_dos_coinciden():
    sube = list(np.linspace(60.0, 120.0, 340))
    df = serie(sube)
    assert _tendencia(df, 50, 200) == _regimen(df, 50, 200) == 1
    baja = list(np.linspace(120.0, 60.0, 340))
    assert _tendencia(serie(baja), 50, 200) == _regimen(serie(baja), 50, 200) == -1


def test_sin_datos_suficientes_el_regimen_es_cero():
    corta = pd.DataFrame({"open": [1.0] * 10, "high": [1.0] * 10, "low": [1.0] * 10, "close": [1.0] * 10},
                         index=pd.date_range("2026-01-01", periods=10, freq="h"))
    assert _regimen(corta, 50, 200) == 0


# ---------------------------------------------------------------- el voto
def R(h1=0, h4=0, d1=0, rh1=0, rh4=0, rd1=0, ext=0.0, precio=100.0, atr=1.0):
    return Radar(precio=precio, atr=atr, atr_h4=atr, tend_h1=h1, tend_h4=h4, tend_d1=d1,
                 ema_h4=0, cruce_h4=0, ext_atr=ext, reg_h1=rh1, reg_h4=rh4, reg_d1=rd1)


def G(estructura=0, ruptura=0, bb=False):
    return Graficos(dc_alto=110.0, dc_bajo=90.0, ruptura=ruptura, bb_sup=108.0, bb_inf=92.0,
                    bb_expansion=bb, estructura=estructura, soporte=90.0, resistencia=110.0)


# Foto real del Oro el 7-dic-2026 a las 13:00 y después: estricta +1/0/0, régimen +1/−1/−1,
# estructura bajista y dólar fuerte (sentimiento VENTA).
ORO_7DIC = dict(h1=1, h4=0, d1=0, rh1=1, rh4=-1, rd1=-1, ext=1.4, precio=3760.7, atr=21.5)


def test_oro_7dic_con_la_metrica_estricta_se_queda_en_30():
    r, g = R(**ORO_7DIC), G(estructura=-1)
    vs = consenso.votos(r, g, None, None, None, sent=(-1, "dólar fuerte"), regimen=False)
    venta = sum(x.puntos for x in vs if x.lado < 0)
    assert venta == 30                                   # estructura 20 + sentimiento 10; H4 y D1 en 0
    assert consenso.puntuar(vs, 55, 35) == (0, 30, 10)   # no hay consenso


def test_oro_7dic_con_el_regimen_llega_a_55_y_abre():
    r, g = R(**ORO_7DIC), G(estructura=-1)
    vs = consenso.votos(r, g, None, None, None, sent=(-1, "dólar fuerte"), regimen=True)
    lado, favor, contra = consenso.puntuar(vs, 55, 35)
    assert (lado, favor, contra) == (-1, 55, 10)         # H4 15 + D1 10 + estructura 20 + dólar 10
    p = consenso.proponer(r, g, vs, None, espera_h=0, sym="GOLD", umbral=55, margen=35)
    assert p.accion == "VENTA" and p.confianza == 55
    assert p.sl > p.entrada > p.tp


def test_el_voto_dice_de_donde_sale_la_tendencia():
    """Para que en el panel se vea con qué regla se votó."""
    r, g = R(**ORO_7DIC), G(estructura=-1)
    estricta = consenso.votos(r, g, None, None, None, regimen=False)[0].razon
    regimen = consenso.votos(r, g, None, None, None, regimen=True)[0].razon
    assert "precio vs EMA50/200" in estricta
    assert "medias EMA50/200" in regimen


# ---------------------------------------------------------------- a quién se le aplica
def test_el_regimen_es_para_los_ajustados_y_nunca_para_bitcoin(s):
    """BTCUSD queda fuera por SIN_AJUSTE_CONSENSO; el resto del catálogo lo usa."""
    assert "BTCUSD" not in s.regimen_consenso
    assert not s.usa_regimen("BTCUSD")
    for sym in ("GOLD", "US100Cash", "EURUSD"):
        assert s.usa_regimen(sym)


def test_bitcoin_no_lo_usa_aunque_lo_pidan_en_el_env(monkeypatch, tmp_path):
    for k in list(CLAVES) + ["MODO", "SIMBOLOS"]:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MODO", "demo")
    monkeypatch.setenv("REGIMEN_CONSENSO_BTCUSD", "1")
    monkeypatch.setattr("mesa.config.ROOT", tmp_path)
    (tmp_path / ".env").write_text("", encoding="utf-8")
    assert not load_settings(tmp_path / ".env").usa_regimen("BTCUSD")


def test_se_puede_apagar_por_instrumento(monkeypatch, tmp_path):
    for k in list(CLAVES) + ["MODO", "SIMBOLOS"]:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MODO", "demo")
    monkeypatch.setenv("REGIMEN_CONSENSO_GOLD", "0")
    monkeypatch.setattr("mesa.config.ROOT", tmp_path)
    (tmp_path / ".env").write_text("", encoding="utf-8")
    st = load_settings(tmp_path / ".env")
    assert not st.usa_regimen("GOLD") and st.usa_regimen("EURUSD")


def test_en_modo_real_no_se_usa(monkeypatch, tmp_path):
    for k in list(CLAVES) + ["MODO", "SIMBOLOS"]:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MODO", "real")
    monkeypatch.setattr("mesa.config.ROOT", tmp_path)
    (tmp_path / ".env").write_text("", encoding="utf-8")
    st = load_settings(tmp_path / ".env")
    assert st.regimen_consenso == set()


def test_por_defecto_votos_sigue_usando_la_estricta():
    """Nadie que llame a votos() sin pedir régimen cambia de comportamiento (F2, PA, Bitcoin, tests viejos)."""
    r, g = R(**ORO_7DIC), G(estructura=-1)
    assert consenso.votos(r, g, None, None, None)[1].lado == 0          # tend_h4 = 0
    assert consenso.votos(r, g, None, None, None, regimen=True)[1].lado == -1
