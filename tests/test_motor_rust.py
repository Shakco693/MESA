"""El motor de Rust tiene que dar EXACTAMENTE lo mismo que la referencia en Python.

Un motor más rápido que da otro número no es más rápido, es otro motor. Y en este proyecto el daño
sería concreto: los percentiles contra el azar (96,2 en GOLD, 98,2 en US100Cash…) son lo que separa
una ventaja de la deriva del mercado, y el bloque 8 de la auditoría los remide con este simulador.
Si Rust y Python discrepan, el grado de los cuatro instrumentos deja de significar nada.

Por eso la exigencia aquí es igualdad **bit a bit**, no `pytest.approx`. Las dos implementaciones
hacen las mismas operaciones en f64 y en el mismo orden, así que tienen que coincidir al último bit;
una tolerancia escondería justo el tipo de fallo que se busca (un `>` donde iba `>=`, un índice
desplazado en uno). Medido el 17-dic-2026: idéntico en los cuatro instrumentos, 1.525 operaciones.

Si no hay binario compilado, estas pruebas se saltan: la Mesa no necesita Rust para funcionar.
"""
import pathlib
import sys

import numpy as np
import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "research" / "montecarlo"))

base = pytest.importorskip("base", reason="falta research/montecarlo/base.py")
pytestmark = pytest.mark.skipif(
    base.MOTOR is None,
    reason="motor de Rust sin compilar: cd motor && cargo build --release",
)


def _serie(n, semilla):
    """Velas sintéticas con tendencia y ruido. No pretenden parecerse al mercado: pretenden
    disparar entradas, stops y salidas por tiempo en la misma serie."""
    import pandas as pd

    rng = np.random.default_rng(semilla)
    c = 100 + np.cumsum(rng.normal(0.02, 1.0, n))
    h = c + np.abs(rng.normal(0, 0.6, n))
    l = c - np.abs(rng.normal(0, 0.6, n))
    o = c + rng.normal(0, 0.3, n)
    d = pd.DataFrame(
        {"open": o, "high": np.maximum(h, np.maximum(o, c)), "low": np.minimum(l, np.minimum(o, c)),
         "close": c, "atr": np.full(n, 1.0), "spread": np.full(n, 0.05)},
        index=pd.date_range("2020-01-01", periods=n, freq="h"),
    )
    return d


def _compara(d, lados, **kw):
    a = base.operaciones_py(d, lados, **kw)
    r = base.operaciones(d, lados, **kw)
    assert len(a) == len(r), f"Python dio {len(a)} operaciones y Rust {len(r)}"
    if len(a) == 0:
        return 0
    assert list(a.t_ent) == list(r.t_ent), "no coinciden las barras de entrada"
    assert list(a.t_sal) == list(r.t_sal), "no coinciden las barras de salida"
    assert (a.r.to_numpy() == r.r.to_numpy()).all(), (
        "los resultados en R no son idénticos; mayor diferencia: "
        f"{np.abs(a.r.to_numpy() - r.r.to_numpy()).max():.3g}"
    )
    return len(a)


@pytest.mark.parametrize("semilla", [1, 2, 3, 7, 11])
def test_identico_en_series_sinteticas(semilla):
    d = _serie(4000, semilla)
    rng = np.random.default_rng(semilla)
    lados = (rng.random(len(d)) < 0.02).astype(np.int64)
    assert _compara(d, lados) > 0, "la serie no disparó ninguna operación: la prueba no probaría nada"


@pytest.mark.parametrize("trail,max_hold", [(6.0, 120), (2.0, 120), (6.0, 5), (20.0, 500)])
def test_identico_con_otros_parametros(trail, max_hold):
    """`max_hold` corto fuerza salidas por tiempo; `trail` corto, salidas por stop. Los dos caminos
    del bucle interior tienen que recorrerse."""
    d = _serie(3000, 5)
    lados = (np.random.default_rng(5).random(len(d)) < 0.03).astype(np.int64)
    _compara(d, lados, trail=trail, max_hold=max_hold)


def test_sin_senales_ninguno_abre():
    d = _serie(500, 9)
    assert _compara(d, np.zeros(len(d), dtype=np.int64)) == 0


def test_todas_las_barras_con_senal():
    """El caso límite por arriba: las operaciones no se solapan, así que ni aun señalando todas las
    barras pueden salir más de las que caben."""
    d = _serie(1500, 13)
    n = _compara(d, np.ones(len(d), dtype=np.int64))
    assert 0 < n <= len(d)


def test_atr_no_valido_no_abre():
    """Un ATR de cero o negativo haría una división por cero. Las dos versiones tienen que saltárselo
    igual, no una saltárselo y la otra devolver inf."""
    d = _serie(600, 17)
    d.loc[d.index[:300], "atr"] = 0.0
    lados = np.ones(len(d), dtype=np.int64)
    a = base.operaciones_py(d, lados)
    r = base.operaciones(d, lados)
    assert len(a) == len(r)
    if len(a):
        assert (a.r.to_numpy() == r.r.to_numpy()).all()
        assert np.isfinite(r.r.to_numpy()).all(), "salió un inf/NaN de una división por ATR cero"


def test_lados_int32_no_rompe():
    """En Windows `astype(int)` da int32. Si el despachador no lo convierte, el motor revienta —
    y `research/` está lleno de `.astype(int)`."""
    d = _serie(800, 21)
    lados = (np.random.default_rng(21).random(len(d)) < 0.05).astype(np.int32)
    _compara(d, lados)


def test_series_desalineadas_dan_error_claro():
    """Mejor un error con nombre que un indexado fuera de rango dentro del bucle caliente."""
    d = _serie(300, 23)
    with pytest.raises(ValueError, match="alineadas"):
        base.MOTOR.operaciones(
            np.ascontiguousarray(d.open.to_numpy()), np.ascontiguousarray(d.high.to_numpy()),
            np.ascontiguousarray(d.low.to_numpy()), np.ascontiguousarray(d.close.to_numpy()),
            np.ascontiguousarray(d.atr.to_numpy()),
            np.ascontiguousarray(d.spread.to_numpy()[:-1]),      # una serie corta
            np.ones(len(d), dtype=np.int64))


def test_indice_fuera_de_rango_da_error_claro():
    d = _serie(300, 29)
    with pytest.raises(IndexError, match="fuera de las"):
        base.media_r_lote(d, [[5, 10], [999999]])


# ------------------------------------------------------------------ el lote, que es lo que usa la auditoría
def test_media_r_lote_coincide_con_el_bucle_de_siempre():
    """`media_r_lote` en Rust contra el bucle de carteras tal y como lo hacía el bloque 8."""
    d = _serie(2500, 31)
    rng = np.random.default_rng(31)
    entradas = [rng.choice(len(d) - 1, size=40, replace=False) for _ in range(12)]

    esperado = []
    for idx in entradas:
        x = np.zeros(len(d), dtype=np.int64)
        x[idx] = 1
        oa = base.operaciones_py(d, x)
        esperado.append(float(oa.r.mean()) if len(oa) else 0.0)

    assert base.media_r_lote(d, entradas) == esperado


def test_media_r_lote_cartera_vacia_da_cero_no_nan():
    """`oa.r.mean() if len(oa) else 0.0` en la auditoría. Un NaN aquí movería el percentil sin avisar."""
    d = _serie(400, 37)
    out = base.media_r_lote(d, [[]])
    assert out == [0.0] and not np.isnan(out[0])


# ------------------------------------------------------------------ y sobre los datos de verdad
@pytest.mark.skipif(not pathlib.Path(base.DB).exists(), reason="no está la market.db de BRAIN")
@pytest.mark.parametrize("sym,broker", list(base.BROKER.items()))
def test_identico_sobre_los_datos_reales(sym, broker):
    """La prueba que de verdad importa: la misma señal DON desplegada, sobre los 10-25 años de H1
    con los que se midieron los percentiles."""
    from mesa import estrategia_don as don

    d = base.carga(sym)
    if d.empty:
        pytest.skip(f"la market.db no trae {sym}")
    lados = base.senal(d, don.params_desplegados(broker).donchian_n)
    assert _compara(d, lados) > 100, f"{broker} dio muy pocas operaciones para que la prueba valga"
