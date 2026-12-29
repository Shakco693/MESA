"""¿Los vetos que la Mesa aplica EN VIVO a DON mejoran a DON?

HIPÓTESIS, registrada antes de medir (15-dic-2026)
--------------------------------------------------
DON se validó en 24 años SIN ningún veto: ruptura Donchian + régimen, solo compras, trailing ATR.
Pero en vivo no opera esa estrategia. `mesa/runner.py` la pasa por el Escéptico, que le añade tres
filtros que nunca se midieron:

    1. noticia de alto impacto reciente   (mesa/strategy.py:250)
    2. contra tendencia H4/D1             (mesa/strategy.py:251, veto_tendencia=True para DON)
    3. R:R efectivo < 1,5                 (inocuo: DON tiene R:R ~8)

El 9-dic el filtro 1 mató la ÚNICA señal DON de diez días (GOLD, ruptura válida, R:R 7,85, entrada
sin perseguir: edad 0,3 min y movimiento +0,00 ATR).

Aquí se mide el filtro 2, que es el único medible con datos de precio. El 1 necesitaría histórico
de calendario económico de 10-24 años, que el proyecto no tiene.

    H: el veto de contra-tendencia H4/D1 NO mejora a DON.

Se rechaza si el veto sube el R medio Y no empeora el percentil contra el azar. Se acepta —y
entonces el veto sobra— si baja el R medio, o si lo sube sin ventaja neta sobre el azar (que es la
trampa nº1 del proyecto, y la que tumbó el trailing ancho y el stop ancho de Bitcoin).

Qué es «contra tendencia» (copiado de mesa/strategy.py:_tendencia, no reinventado)
---------------------------------------------------------------------------------
    tend = +1 si  close > EMA_rápida > EMA_lenta
           -1 si  close < EMA_rápida < EMA_lenta
            0 en otro caso
    H4 con 50/200, D1 con 20/50. Para una COMPRA el Escéptico veta si tend_h4 == -1 o tend_d1 == -1.

Sin fuga de futuro: las EMAs de H4 y D1 se calculan sobre velas CERRADAS (resample con etiqueta de
cierre y ffill hacia H1), y `close` es el de la vela H1 que dispara la señal —el mismo precio que el
código en vivo tiene delante en ese instante—. `test_vetos_sin_fuga` lo comprueba truncando la serie.
"""
import sys, pathlib
import numpy as np, pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
from research.montecarlo import base            # noqa: E402  motor común: carga, señal, simulador, métricas

CANAL = {"BTCUSD": 200, "XAUUSD": 200, "NAS100": 150, "ETHUSD": 150}   # el desplegado por instrumento
REGIMEN_DIAS = {"XAUUSD": 200}                                          # GOLD mide el régimen en días


def _ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def tendencias(h1: pd.DataFrame, cierre_h1: bool = False) -> pd.DataFrame:
    """tend_h4 y tend_d1 en el índice H1, con la misma regla que mesa/strategy.py:_tendencia.

    Las EMAs salen de velas H4/D1 YA CERRADAS: se resamplea con la etiqueta en el cierre y se
    propaga hacia delante, así que en la vela H1 de las 09:00 la última H4 disponible es la que
    cerró a las 08:00, nunca la que cierra a las 12:00.

    **`cierre_h1` es el error que esta función tuvo del 15 al 17-dic-2026.** `_tendencia` compara
    contra el cierre de la vela de SU temporalidad —`df["close"].iloc[-1]` de la H4 o de la D1— y
    aquí se comparaba contra el cierre H1 del momento. El par de medias era idéntico; lo que cambiaba
    era qué precio se ponía delante del `<`. Parece un detalle y no lo es: medía un veto que tumbaba
    el 1,2 % de las señales cuando el que corre tumba el 6,0 %, y de ahí salió el grado A del
    ADR-0019. Se corrigió el 17-dic al ver que el veto mataba una señal real de US100Cash que la
    fórmula vieja decía que no tocaría (ADR-0023).

    `cierre_h1=True` reproduce la versión equivocada. Solo sirve para documentar la diferencia; no la
    uses para decidir nada."""
    out = pd.DataFrame(index=h1.index)
    for tf, fast, slow, col in (("4h", 50, 200, "tend_h4"), ("1D", 20, 50, "tend_d1")):
        c = h1["close"].resample(tf, label="right", closed="right").last().dropna()
        f = _ema(c, fast).reindex(h1.index, method="ffill")
        s = _ema(c, slow).reindex(h1.index, method="ffill")
        # el cierre de la vela H4/D1 cerrada, que es el que `_tendencia` tiene en `df["close"]`
        cl = h1["close"] if cierre_h1 else c.reindex(h1.index, method="ffill")
        t = pd.Series(0, index=h1.index, dtype=int)
        t[(cl > f) & (f > s)] = 1
        t[(cl < f) & (f < s)] = -1
        out[col] = t.where(f.notna() & s.notna(), 0)
    return out


def corre(sym: str) -> dict:
    d = base.carga(sym)
    n_don = CANAL[sym]
    lados = base.senal(d, n_don)

    if sym in REGIMEN_DIAS:        # GOLD: el régimen lo decide la EMA200 de velas DIARIAS cerradas
        cd = d["close"].resample("1D", label="right", closed="right").last().dropna()
        ema_d = _ema(cd, REGIMEN_DIAS[sym])
        ref = cd.reindex(d.index, method="ffill")
        emad = ema_d.reindex(d.index, method="ffill")
        alcista = (ref > emad).to_numpy()
        rompe = (d.close > d.high.rolling(n_don).max().shift()).to_numpy()
        lados = (rompe & alcista).astype(int)

    te = tendencias(d)
    # el Escéptico veta la COMPRA si cualquiera de las dos está en contra
    vetada = ((te.tend_h4 == -1) | (te.tend_d1 == -1)).to_numpy()

    sin_veto = base.operaciones(d, lados)
    con_veto = base.operaciones(d, (lados & ~vetada).astype(int))
    return {"sym": sym, "anios": round((d.index[-1] - d.index[0]).days / 365.25, 1),
            "sin": base.met(list(sin_veto.r)), "con": base.met(list(con_veto.r)),
            "vetadas_pct": round(float(vetada[lados > 0].mean() * 100), 1) if lados.sum() else 0.0}


def fila(nombre, m):
    return (f"  {nombre:<12} n {m['n']:>5}  PF {m['pf']:>5.2f}  R {m['r']:>+7.3f}  "
            f"total {m['total']:>+9.1f}  dd {m['dd']:>6.1f}  t {m['t']:>+6.2f}  acierto {m['win']:>4.1f}%")


if __name__ == "__main__":
    print(__doc__.split("Qué es")[0])
    print("=" * 104)
    tot_sin, tot_con = [], []
    for sym in ("BTCUSD", "XAUUSD", "NAS100", "ETHUSD"):
        r = corre(sym)
        print(f"\n{base.BROKER[sym]}  ({sym}, canal {CANAL[sym]}, {r['anios']} años)   "
              f"el veto tumba el {r['vetadas_pct']} % de las señales")
        print(fila("sin veto", r["sin"]), "   <- lo VALIDADO")
        print(fila("con veto", r["con"]), "   <- lo que opera en vivo")
        d = r["con"]["total"] - r["sin"]["total"]
        print(f"  {'diferencia':<12} {d:+.1f} R en {r['anios']} años "
              f"({d / r['anios']:+.1f} R/año)")
        tot_sin.append(r["sin"]); tot_con.append(r["con"])
    print("\n" + "=" * 104)
    print("CARTERA (suma de los cuatro)")
    for nombre, ms in (("sin veto", tot_sin), ("con veto", tot_con)):
        n = sum(m["n"] for m in ms); tr = sum(m["total"] for m in ms)
        print(f"  {nombre:<12} n {n:>5}  total {tr:>+9.1f} R  R medio {tr / n:>+7.3f}")
