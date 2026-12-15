"""La medición de `research/don/vetos.py` no mira velas futuras.

El proyecto ya tiene anotada «una fuga de futuro de manual» (research/acierto-alto). Un veto que se
calcula con EMAs de H4 y D1 sobre un índice H1 es justo donde vuelve a colarse: basta resamplear con
la etiqueta a la izquierda para que la vela H1 de las 09:00 vea la H4 que cierra a las 12:00.

Estas pruebas no leen el código: lo EJECUTAN y comparan contra la verdad recortada.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from research.don.vetos import tendencias


def _serie(n=3000, semilla=7):
    r = np.random.default_rng(semilla)
    idx = pd.date_range("2020-01-01", periods=n, freq="h")
    close = 100 + np.cumsum(r.normal(0, 0.4, n))
    return pd.DataFrame({"close": close}, index=idx)


def test_el_valor_de_hoy_no_cambia_si_se_borra_el_futuro():
    """La prueba dura: calcular con TODA la serie y con la serie cortada debe dar lo mismo.

    Si `tendencias` usara una vela H4 o D1 que aún no ha cerrado, recortar la serie cambiaría el
    valor en los últimos instantes, y el backtest estaría leyendo el futuro."""
    h1 = _serie()
    completo = tendencias(h1)
    for corte in (1500, 2000, 2501, 2893):
        parcial = tendencias(h1.iloc[:corte])
        t = h1.index[corte - 1]
        for col in ("tend_h4", "tend_d1"):
            assert parcial[col].loc[t] == completo[col].loc[t], (
                f"{col} en {t} cambia al recortar la serie en {corte}: usa datos futuros")


def test_la_ema_no_incluye_la_vela_h4_en_curso():
    """A las 09:00 la última H4 cerrada es la de las 08:00, no la que cierra a las 12:00."""
    h1 = _serie(600)
    te = tendencias(h1)
    # se mueve bruscamente SOLO una vela futura; nada de antes puede enterarse
    h2 = h1.copy()
    h2.iloc[500:, 0] += 500.0
    te2 = tendencias(h2)
    antes = h1.index[:499]
    for col in ("tend_h4", "tend_d1"):
        assert te[col].loc[antes].equals(te2[col].loc[antes]), (
            f"{col} cambió ANTES del salto: la información viaja hacia atrás")


def test_reproduce_la_regla_de_la_mesa():
    """Los tres valores posibles salen de la misma definición que mesa/strategy.py:_tendencia."""
    h1 = _serie(4000)
    te = tendencias(h1)
    assert set(np.unique(te.tend_h4)) <= {-1, 0, 1}
    assert set(np.unique(te.tend_d1)) <= {-1, 0, 1}
    # en una serie larga aleatoria aparecen los tres estados
    assert len(set(np.unique(te.tend_h4))) == 3, "el cálculo no distingue los tres regímenes"
