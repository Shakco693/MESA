"""DON con el régimen medido en DÍAS: solo en Oro, y sin tocar a los demás.

Lo que vigilan estas pruebas:

1. **Que solo cambie Oro.** Es un parámetro por instrumento; si se colara en Bitcoin, Nasdaq o
   Ethereum cambiaría una familia validada en tres instrumentos por un hallazgo medido en uno.
2. **Que el régimen use el último día CERRADO**, no el que está en curso. Decidir con una vela
   diaria que todavía puede cambiar es mirar el futuro al revés.
3. **Que falle con un motivo claro si faltan velas D1**, en vez de operar a ciegas. Es el fallo que
   tuvo DIA: pedía 1.800 velas, recibía 900 y el mensaje parecía una espera normal.
4. **Que la evidencia del despliegue sea la que justifica el cambio.**
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from mesa import estrategia_don as don


def _series(dias=400, paso=1.0, semilla=3):
    """H1 y D1 coherentes: la misma serie, remuestreada.

    Sin mecha POR ENCIMA del cierre en la subida: con `high = close + 2` el máximo de las 200 velas
    anteriores queda siempre por encima del cierre actual y la ruptura no ocurre nunca, por limpia
    que sea la tendencia. El ruido de la vela taparía justo lo que la prueba quiere medir.
    """
    n = dias * 24
    t = pd.date_range("2025-01-01", periods=n, freq="h")
    c = pd.Series(1000 + np.arange(n) * (paso / 24), index=t)
    o = c.shift().fillna(c.iloc[0])
    h1 = pd.DataFrame({"open": o, "high": np.maximum(c, o), "low": np.minimum(c, o) - 1.0,
                       "close": c}, index=t)
    d1 = h1[["open", "high", "low", "close"]].resample("1D").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return h1, d1


def test_solo_oro_usa_el_regimen_diario():
    assert don.params_desplegados("GOLD").regimen_dias == 200
    for sym in ("BTCUSD", "ETHUSD", "US100Cash"):
        assert don.params_desplegados(sym).regimen_dias == 0, (
            f"{sym} no debe usar el régimen diario: se midió en Oro, no en él")


def test_sin_velas_diarias_avisa_en_vez_de_operar():
    h1, _ = _series(dias=400)
    p = don.ParamsDON(regimen_dias=200)
    sig, mot = don.evaluar(h1, p, d1=None)
    assert sig is None and "faltan velas D1" in mot
    sig, mot = don.evaluar(h1, p, d1=_series(dias=30)[1])
    assert sig is None and "faltan velas D1" in mot


def test_el_regimen_diario_alcista_deja_pasar_la_ruptura():
    h1, d1 = _series(dias=400, paso=2.0)
    sig, mot = don.evaluar(h1, don.ParamsDON(donchian_n=200, regimen_dias=200), d1=d1)
    assert sig is not None, f"tendencia alcista limpia y no hay señal: {mot}"
    assert "EMA200 diaria" in sig.motivo


def test_el_regimen_diario_bajista_bloquea():
    h1, d1 = _series(dias=400, paso=-2.0)
    sig, mot = don.evaluar(h1, don.ParamsDON(donchian_n=200, regimen_dias=200), d1=d1)
    assert sig is None and "régimen diario bajista" in mot


def test_usa_el_ultimo_dia_cerrado_no_el_precio_de_ahora():
    """Se le da un H1 cuya última vela dispara al alza mientras el día cerrado sigue bajista.

    Si mirara el precio actual en vez del último día cerrado, abriría. No debe."""
    h1, d1 = _series(dias=400, paso=-2.0)
    h1 = h1.copy()
    h1.iloc[-1, h1.columns.get_loc("close")] = h1["high"].max() * 2     # un pico absurdo al final
    sig, mot = don.evaluar(h1, don.ParamsDON(donchian_n=200, regimen_dias=200), d1=d1)
    assert sig is None and "régimen diario bajista" in mot


def test_el_comportamiento_de_siempre_no_cambia():
    """Con regimen_dias=0 (el resto de instrumentos) nada se mueve: ni siquiera pide D1."""
    h1, _ = _series(dias=400, paso=2.0)
    sig, mot = don.evaluar(h1, don.ParamsDON(donchian_n=200, regimen_dias=0), d1=None)
    assert sig is not None, f"sin régimen diario tiene que funcionar como siempre: {mot}"
    assert "diaria" not in sig.motivo


def test_la_evidencia_justifica_el_cambio():
    e = don.despliegue()["regimen_diario_en_oro"]
    assert e["antes_EMA200_H1"]["percentil_azar"] < 95 <= e["despues_EMA200_diaria"]["percentil_azar"]
    assert e["despues_EMA200_diaria"]["dd_r"] < e["antes_EMA200_H1"]["dd_r"]
    assert e["replica_sin_reajustar"]["XAUEUR"]["t"] >= 2.5
    assert "lo_que_cuesta" in e and len(e["lo_que_cuesta"]) > 80
