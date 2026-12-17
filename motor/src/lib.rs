//! Simulador de operaciones DON — la traducción a Rust de `research/montecarlo/base.operaciones`.
//!
//! Por qué existe. El bloque 8 de `scripts/auditoria.py` no lee los percentiles, los REMIDE: por cada
//! instrumento simula 200 carteras de entradas al azar dentro del mismo régimen. Eso son ~200 × 150.000
//! barras × 4 instrumentos de bucle Python puro, y es lo que hacía que la auditoría tardase ~4 minutos.
//! Una auditoría que cuesta cuatro minutos se ejecuta menos veces, y el proyecto ya tuvo un percentil
//! falso por no remedir (9-dic-2026: informó 100 % donde lo real era 91,9).
//!
//! Qué NO hace, y es deliberado: **no genera números aleatorios**. Las entradas al azar las sigue
//! sorteando numpy en Python con su semilla, y aquí llegan ya elegidas. Si el sorteo se hubiera movido
//! a Rust, los percentiles dejarían de ser comparables con los medidos antes y no habría forma de
//! distinguir un cambio de motor de un cambio de resultado. Así el motor es intercambiable y la
//! equivalencia se puede exigir al decimal: `tests/test_motor_rust.py`.
//!
//! La referencia es la versión Python. Si las dos discrepan, **la equivocada es esta**.

use numpy::PyReadonlyArray1;
use pyo3::prelude::*;
use rayon::prelude::*;

/// Una operación cerrada: índice de la barra de entrada, de la de salida, y su resultado en R.
struct Op {
    ent: i64,
    sal: i64,
    r: f64,
}

/// Traducción literal de `base.operaciones`. Cada detalle raro de aquí está por fidelidad, no por gusto.
///
/// `lados[i-1] > 0` abre en la apertura de la barra `i`: la señal nace al cierre de una vela y se entra
/// en la siguiente, que es lo que impide la fuga de futuro. El ATR también es el de `i-1`.
///
/// Dos herencias de Python que hay que respetar al milímetro:
///   * tras el bucle interior `j` conserva su último valor (en Python la variable de un `for` sobrevive
///     al bucle). Si saltó el stop, `j` es esa barra; si no, es la última que se miró.
///   * `i = j + 1`: las operaciones no se solapan.
fn simular(
    o: &[f64],
    h: &[f64],
    l: &[f64],
    c: &[f64],
    atr: &[f64],
    sp: &[f64],
    lados: &[u8],
    sl_atr: f64,
    trail: f64,
    max_hold: usize,
) -> Vec<Op> {
    let n = o.len();
    let mut out: Vec<Op> = Vec::new();
    if n < 2 {
        return out;
    }
    let mut i = 1usize;
    while i < n - 1 {
        if lados[i - 1] == 0 || atr[i - 1] <= 0.0 {
            i += 1;
            continue;
        }
        let ent = o[i];
        let a0 = atr[i - 1];
        let rpx = sl_atr * a0;
        if rpx <= 0.0 {
            i += 1;
            continue;
        }
        let mut stop = ent - rpx;
        let mut pico = ent;
        let mut res: Option<f64> = None;
        let fin = (i + max_hold).min(n);
        let mut j = i;
        for k in i..fin {
            j = k;
            if l[k] <= stop {
                res = Some((stop - ent) / rpx);
                break;
            }
            if h[k] > pico {
                pico = h[k];
            }
            let nuevo = pico - trail * a0;
            if nuevo > stop {
                stop = nuevo;
            }
        }
        let r = res.unwrap_or_else(|| (c[j] - ent) / rpx);
        out.push(Op {
            ent: i as i64,
            sal: j as i64,
            r: r - sp[i] / rpx,
        });
        i = j + 1;
    }
    out
}

/// Comprueba que todas las series traen la misma longitud. Un desajuste aquí sería un indexado fuera
/// de rango dentro del bucle caliente, así que se corta antes de entrar.
fn mismo_largo(largos: &[(&str, usize)]) -> PyResult<usize> {
    let n = largos[0].1;
    for (nombre, l) in largos {
        if *l != n {
            return Err(pyo3::exceptions::PyValueError::new_err(format!(
                "{nombre} tiene {l} elementos y se esperaban {n}: todas las series deben venir alineadas"
            )));
        }
    }
    Ok(n)
}

/// Una simulación. Devuelve `(índices de entrada, índices de salida, resultados en R)`.
///
/// Devuelve ÍNDICES y no fechas a propósito: el motor no sabe de husos horarios ni de `DatetimeIndex`,
/// y el huso de MT5 (+2 h) ya ha dado disgustos en este proyecto. Quien llama mapea los índices contra
/// su propio índice de pandas, que es el único que sabe en qué hora está cada barra.
#[pyfunction]
#[pyo3(signature = (open, high, low, close, atr, spread, lados, sl_atr=1.5, trail=6.0, max_hold=120))]
#[allow(clippy::too_many_arguments)]
fn operaciones(
    py: Python<'_>,
    open: PyReadonlyArray1<f64>,
    high: PyReadonlyArray1<f64>,
    low: PyReadonlyArray1<f64>,
    close: PyReadonlyArray1<f64>,
    atr: PyReadonlyArray1<f64>,
    spread: PyReadonlyArray1<f64>,
    lados: PyReadonlyArray1<i64>,
    sl_atr: f64,
    trail: f64,
    max_hold: usize,
) -> PyResult<(Vec<i64>, Vec<i64>, Vec<f64>)> {
    let (o, h, l, c) = (
        open.as_slice()?,
        high.as_slice()?,
        low.as_slice()?,
        close.as_slice()?,
    );
    let (a, s, ld) = (atr.as_slice()?, spread.as_slice()?, lados.as_slice()?);
    mismo_largo(&[
        ("open", o.len()),
        ("high", h.len()),
        ("low", l.len()),
        ("close", c.len()),
        ("atr", a.len()),
        ("spread", s.len()),
        ("lados", ld.len()),
    ])?;
    let mask: Vec<u8> = ld.iter().map(|&x| u8::from(x > 0)).collect();
    let ops = py.allow_threads(|| simular(o, h, l, c, a, s, &mask, sl_atr, trail, max_hold));
    let mut ent = Vec::with_capacity(ops.len());
    let mut sal = Vec::with_capacity(ops.len());
    let mut r = Vec::with_capacity(ops.len());
    for x in ops {
        ent.push(x.ent);
        sal.push(x.sal);
        r.push(x.r);
    }
    Ok((ent, sal, r))
}

/// El bucle caliente de la auditoría: N carteras de entradas al azar, simuladas en paralelo.
///
/// `entradas[k]` son los índices que numpy ya sorteó para la cartera k. Aquí se montan a máscara igual
/// que hace `x = np.zeros(...); x[idx] = 1`, así que el orden del sorteo da igual y un índice repetido
/// se colapsa, exactamente como en numpy.
///
/// Devuelve los R en crudo, **no su media**, y eso no es pereza. La primera versión promediaba aquí y
/// discrepaba de numpy en los dos últimos bits: numpy suma por pares y un `sum::<f64>()` secuencial no.
/// Daba igual para el percentil —hace falta que dos flotantes empaten para que un `>` cambie de lado—
/// pero obligaba a aflojar la prueba de equivalencia a una tolerancia, y esa tolerancia es justo donde
/// se esconde un índice desplazado en uno. Así que el motor simula y numpy cuenta: cada uno lo suyo, y
/// la igualdad se puede seguir exigiendo bit a bit.
#[pyfunction]
#[pyo3(signature = (open, high, low, close, atr, spread, entradas, sl_atr=1.5, trail=6.0, max_hold=120))]
#[allow(clippy::too_many_arguments)]
fn r_lote(
    py: Python<'_>,
    open: PyReadonlyArray1<f64>,
    high: PyReadonlyArray1<f64>,
    low: PyReadonlyArray1<f64>,
    close: PyReadonlyArray1<f64>,
    atr: PyReadonlyArray1<f64>,
    spread: PyReadonlyArray1<f64>,
    entradas: Vec<Vec<i64>>,
    sl_atr: f64,
    trail: f64,
    max_hold: usize,
) -> PyResult<Vec<Vec<f64>>> {
    let (o, h, l, c) = (
        open.as_slice()?,
        high.as_slice()?,
        low.as_slice()?,
        close.as_slice()?,
    );
    let (a, s) = (atr.as_slice()?, spread.as_slice()?);
    let n = mismo_largo(&[
        ("open", o.len()),
        ("high", h.len()),
        ("low", l.len()),
        ("close", c.len()),
        ("atr", a.len()),
        ("spread", s.len()),
    ])?;
    for (k, idx) in entradas.iter().enumerate() {
        if let Some(&mal) = idx.iter().find(|&&x| x < 0 || x as usize >= n) {
            return Err(pyo3::exceptions::PyIndexError::new_err(format!(
                "la cartera {k} trae el índice {mal}, fuera de las {n} barras"
            )));
        }
    }
    Ok(py.allow_threads(|| {
        entradas
            .par_iter()
            .map(|idx| {
                let mut mask = vec![0u8; n];
                for &x in idx {
                    mask[x as usize] = 1;
                }
                simular(o, h, l, c, a, s, &mask, sl_atr, trail, max_hold)
                    .iter()
                    .map(|x| x.r)
                    .collect()
            })
            .collect()
    }))
}

#[pymodule]
fn mesa_motor(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(operaciones, m)?)?;
    m.add_function(wrap_pyfunction!(r_lote, m)?)?;
    m.add(
        "__doc__",
        "Simulador DON en Rust. La referencia sigue siendo research/montecarlo/base.py.",
    )?;
    Ok(())
}
