"""La investigación tiene que calcular la tendencia IGUAL que el código que opera.

Esta prueba no existía, y su ausencia costó un grado A falso.

Lo que pasó (17-dic-2026, ADR-0023). `research/don/vetos.py:tendencias` decía en su docstring «con la
misma regla que mesa/strategy.py:_tendencia» y no lo era: el par de medias sí coincidía, pero el
precio que ponía delante del `<` era el cierre H1 del momento, mientras que `_tendencia` usa el
cierre de la vela de SU temporalidad (`df["close"].iloc[-1]` de la H4 o de la D1). Con esa fórmula el
veto parecía tumbar el 1,2 % de las señales y costar 0,0 R, y el ADR-0019 le dio grado A y dijo que
no había que volver a mirarlo. El veto que de verdad corre tumba el 6,0 % y cuesta 64,9 R de cartera.

Se destapó porque el veto mató una señal real de US100Cash que la fórmula de la investigación decía
que no iba a tocar. Una discrepancia así no se ve leyendo el código —las dos versiones son cuatro
líneas y las dos parecen razonables—, solo se ve comparándolas sobre datos.

Por eso aquí se comparan las DOS implementaciones número a número, y no se comprueba que cada una
sea «correcta» por separado. Mientras esta prueba pase, una medición de `vetos.py` dice algo sobre lo
que la Mesa hace de verdad. Si alguien cambia `_tendencia`, esto se pone rojo, que es lo que tenía
que haber pasado y no pasó.
"""
import numpy as np
import pandas as pd
import pytest

from mesa.strategy import _tendencia
from research.don.vetos import tendencias

# Las dos temporalidades que mira el veto, con el par de medias que usa el radar
# (mesa/strategy.py:radar -> _tendencia(h4, 50, 200) y _tendencia(d1, 20, 50)).
CASOS = [("tend_h4", "4h", 50, 200), ("tend_d1", "1D", 20, 50)]


N_H1 = 26000          # ~3 años de H1: 6.500 velas H4 y 1.080 D1, de sobra para la EMA200 de H4
PASO = 101            # cada cuántas velas H1 se compara (unos 200 instantes por caso)


def _serie_h1(n, semilla):
    """Velas H1 con tramos alcistas y bajistas, para que la tendencia pase por +1, 0 y −1.

    El ruido es grande a propósito: la diferencia entre las dos fórmulas solo asoma cuando el precio
    se mueve lo bastante DENTRO de la vela grande como para cruzar la media rápida sin que el cierre
    de esa vela lo haya hecho. Una serie suave las haría parecer iguales."""
    rng = np.random.default_rng(semilla)
    tramo = n // 4
    deriva = np.concatenate([np.full(tramo, 0.10), np.full(tramo, -0.12),
                             np.full(tramo, 0.02), np.full(n - 3 * tramo, -0.06)])
    c = 100 + np.cumsum(rng.normal(0, 1.2, n) + deriva)
    return pd.DataFrame({"close": np.maximum(c, 1.0)},
                        index=pd.date_range("2018-01-01", periods=n, freq="h"))


def _como_lo_ve_el_vivo(h1, tf, fast, slow, t):
    """Reconstruye el marco de velas que `mt.velas(tf, n)` le pondría delante a `_tendencia` en el
    instante `t`: las velas de esa temporalidad YA CERRADAS, nunca la que está en curso."""
    c = h1["close"].resample(tf, label="right", closed="right").last().dropna()
    return _tendencia(c[c.index <= t].to_frame("close"), fast, slow)


@pytest.mark.parametrize("col,tf,fast,slow", CASOS)
@pytest.mark.parametrize("semilla", [1, 4, 8])
def test_la_investigacion_calcula_la_misma_tendencia_que_el_vivo(col, tf, fast, slow, semilla):
    h1 = _serie_h1(N_H1, semilla)
    inv = tendencias(h1)[col]
    # se comparan muchos instantes, no solo el último: el fallo de diciembre aparecía justo en los
    # momentos en que el precio H1 cruzaba la media rápida y el cierre de la vela grande aún no
    momentos = h1.index[slow * 30::PASO]
    assert len(momentos) > 100, "pocos puntos de comparación: la prueba no probaría gran cosa"
    distintos = [t for t in momentos if _como_lo_ve_el_vivo(h1, tf, fast, slow, t) != inv.loc[t]]
    assert not distintos, (
        f"{col}: la investigación y el vivo discrepan en {len(distintos)} de {len(momentos)} "
        f"instantes (el primero, {distintos[0]}). La investigación ya no mide lo que la Mesa hace.")


@pytest.mark.parametrize("col,tf,fast,slow", CASOS)
def test_la_formula_vieja_SI_discrepa(col, tf, fast, slow):
    """El control negativo. Si esto dejara de discrepar, la prueba de arriba no estaría comprobando
    nada —pasaría con cualquiera de las dos fórmulas— y volveríamos al punto de partida."""
    h1 = _serie_h1(N_H1, 2)
    vieja = tendencias(h1, cierre_h1=True)[col]
    momentos = h1.index[slow * 30::PASO]
    distintos = [t for t in momentos if _como_lo_ve_el_vivo(h1, tf, fast, slow, t) != vieja.loc[t]]
    assert distintos, (
        f"{col}: la fórmula del cierre H1 ya no se distingue de la del vivo en esta serie. "
        "Haz la serie más volátil o esta prueba deja de vigilar nada.")


def test_la_tendencia_recorre_los_tres_estados():
    """Si la serie se quedara siempre en 0, las comparaciones de arriba serían triviales."""
    vistos = set(tendencias(_serie_h1(N_H1, 1))["tend_h4"].unique())
    assert {-1, 0, 1} <= vistos, f"la serie solo produjo {sorted(vistos)}"


def test_sin_fuga_de_futuro():
    """Recortar la serie no puede cambiar el pasado. Es la misma exigencia que
    tests/test_vetos_sin_fuga.py le hace al resto del cálculo."""
    h1 = _serie_h1(N_H1, 3)
    entera = tendencias(h1)
    for corte in (9000, 15000, 21000):
        recortada = tendencias(h1.iloc[:corte])
        t = recortada.index[-1]
        assert (recortada["tend_h4"].loc[:t] == entera["tend_h4"].loc[:t]).all()
        assert (recortada["tend_d1"].loc[:t] == entera["tend_d1"].loc[:t]).all()
