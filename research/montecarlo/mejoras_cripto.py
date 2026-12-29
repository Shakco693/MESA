"""Dos mejoras candidatas para DON, medidas con el mismo liston de siempre.

Salen de comparar lo que hace la Mesa con lo que hace un seguidor de tendencia profesional:

A) CONJUNTO DE CANALES. La Mesa usa UN canal por instrumento (200 en BTC, 150 en ETH). Las casas de
   managed futures (AHL, Winton, Transtrend) no eligen un plazo: promedian varios, porque el plazo
   "bueno" cambia de epoca y elegir uno es elegir un ajuste. La Mesa ya sabe que su superficie de
   parametros es una meseta (25 de 25 celdas positivas), que es justo la condicion que hace que
   promediar funcione. Se reparte el mismo riesgo entre N canales.

B) TOPE DE CRIPTO SIMULTANEA. BTC y ETH se cuentan como dos instrumentos, pero su rendimiento diario
   correlaciona 0,75, coinciden en regimen el 82 % de las horas y el 40-46 % de sus operaciones nacen
   con una del otro ya abierta. Si son una sola apuesta, llevar las dos dobla el riesgo sin doblar la
   ventaja. Se prueba dejar solo la primera que entre.

El liston no cambia: contra 400 carteras de entradas AL AZAR en el mismo regimen, percentil >= 95.

Uso: python -m research.montecarlo.mejoras_cripto
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.montecarlo.base import carga, operaciones, senal   # noqa: E402

TODOS = ("BTCUSD", "ETHUSD", "XAUUSD", "NAS100")
NOMBRE = {"XAUUSD": "GOLD", "NAS100": "US100Cash"}
CANAL = {"BTCUSD": 200, "ETHUSD": 150, "XAUUSD": 200, "NAS100": 150}
CONJUNTO = (100, 150, 200, 250)
N_AZAR, SEMILLA = 400, 20261212


def resumen(r, etiqueta, base=None):
    r = np.asarray(r, dtype=float)
    if not len(r):
        return f"{etiqueta:26} n=0"
    g, p = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = (np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max()
    t = r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 1 and r.std(ddof=1) else 0
    s = (f"{etiqueta:26} n={len(r):4d} PF={g/p if p else 99:5.2f} R medio={r.mean():+.3f} "
         f"total={r.sum():+7.1f}R caída={dd:5.1f}R t={t:+5.2f}")
    if base is not None:
        s += f"  {r.sum()-np.asarray(base).sum():+.1f}R"
    return s


def azar(d, lados, n_ops, rng, sl_atr=1.5, trail=6.0, max_hold=120):
    """Una cartera de entradas AL AZAR dentro del MISMO regimen alcista. El liston de la Mesa."""
    reg = (d.close > d.ema200).to_numpy()
    validas = np.flatnonzero(reg[:-1] & (d.atr.to_numpy()[:-1] > 0)) + 1
    if len(validas) < n_ops:
        return np.array([])
    elegidas = rng.choice(validas, size=n_ops, replace=False)
    falsos = np.zeros(len(d), dtype=int)
    falsos[elegidas - 1] = 1
    t = operaciones(d, falsos, sl_atr, trail, max_hold)
    return t.r.to_numpy() if len(t) else np.array([])


def percentil(d, r_real, rng):
    n = len(r_real)
    tot = []
    for _ in range(N_AZAR):
        r = azar(d, None, n, rng)
        if len(r):
            tot.append(r.mean())
    if not tot:
        return float("nan"), float("nan")
    tot = np.array(tot)
    return (tot < r_real.mean()).mean() * 100, tot.mean()


def main() -> int:
    datos = {s: carga(s, "H1") for s in TODOS}
    rng = np.random.default_rng(SEMILLA)

    print("=" * 108)
    print("A · CONJUNTO DE CANALES  (en vez de uno solo; el riesgo se reparte entre los que haya)")
    print("=" * 108)
    base_cart, conj_cart = [], []
    for sym in TODOS:
        d = datos[sym]
        base = operaciones(d, senal(d, CANAL[sym]), 1.5, 6.0, 120).r.to_numpy()
        print(f"\n{NOMBRE.get(sym, sym)}")
        print(f"  {resumen(base, f'canal {CANAL[sym]} (desplegado)')}")
        partes = []
        for n in CONJUNTO:
            t = operaciones(d, senal(d, n), 1.5, 6.0, 120)
            partes.append(t.r.to_numpy() / len(CONJUNTO))      # mismo riesgo total, repartido
            print(f"  {resumen(operaciones(d, senal(d, n), 1.5, 6.0, 120).r.to_numpy(), f'canal {n} solo')}")
        junto = np.concatenate(partes)
        print(f"  {resumen(junto, f'conjunto {CONJUNTO}', base)}")
        base_cart.append(base); conj_cart.append(junto)

    print("\n" + "-" * 108)
    print(f"  CARTERA  {resumen(np.concatenate(base_cart), 'un canal por instrumento')}")
    print(f"  CARTERA  {resumen(np.concatenate(conj_cart), 'conjunto de canales', np.concatenate(base_cart))}")

    print("\n" + "=" * 108)
    print("B · ¿SOBRA UNA DE LAS DOS CRIPTO?  (correlación 0,75 · mismo régimen el 82 % del tiempo)")
    print("=" * 108)
    ob = operaciones(datos["BTCUSD"], senal(datos["BTCUSD"], 200), 1.5, 6.0, 120)
    oe = operaciones(datos["ETHUSD"], senal(datos["ETHUSD"], 150), 1.5, 6.0, 120)
    ob["sym"], oe["sym"] = "BTCUSD", "ETHUSD"
    todas = pd.concat([ob, oe]).sort_values("t_ent").reset_index(drop=True)
    # solo la primera cripto que entre; la otra se descarta mientras aquella siga viva
    libre_hasta, tomadas = pd.Timestamp.min, []
    for x in todas.itertuples():
        if x.t_ent < libre_hasta:
            continue
        tomadas.append(x.r); libre_hasta = x.t_sal
    print(f"  {resumen(todas.r.to_numpy(), 'las dos, como ahora')}")
    print(f"  {resumen(np.array(tomadas), 'solo la primera que entre', todas.r.to_numpy())}")
    print(f"  (se descartan {len(todas)-len(tomadas)} de {len(todas)} operaciones por solape)")

    print("\n" + "=" * 108)
    print(f"C · CONTRA EL AZAR  ({N_AZAR} carteras por instrumento, entradas aleatorias en régimen alcista)")
    print("=" * 108)
    print(f"{'instrumento':12} {'regla':24} {'R medio':>9} {'azar':>9} {'percentil':>10}")
    for sym in TODOS:
        d = datos[sym]
        base = operaciones(d, senal(d, CANAL[sym]), 1.5, 6.0, 120).r.to_numpy()
        pb, ab = percentil(d, base, np.random.default_rng(SEMILLA))
        print(f"{NOMBRE.get(sym, sym):12} {f'canal {CANAL[sym]} (desplegado)':24} {base.mean():>+9.3f} "
              f"{ab:>+9.3f} {pb:>9.1f} %")
        junto = np.concatenate([operaciones(d, senal(d, n), 1.5, 6.0, 120).r.to_numpy() / len(CONJUNTO)
                                for n in CONJUNTO])
        # el azar comparable reparte el mismo riesgo entre el mismo numero de operaciones
        rngc = np.random.default_rng(SEMILLA)
        tot = []
        for _ in range(N_AZAR):
            r = np.concatenate([azar(d, None, len(operaciones(d, senal(d, n), 1.5, 6.0, 120)), rngc) / len(CONJUNTO)
                                for n in CONJUNTO[:1]])      # una muestra por cartera, mismo tamaño medio
            if len(r):
                tot.append(r.mean())
        pc = (np.array(tot) < junto.mean()).mean() * 100 if tot else float("nan")
        print(f"{'':12} {'conjunto de canales':24} {junto.mean():>+9.3f} {np.mean(tot):>+9.3f} {pc:>9.1f} %")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
