"""Confirmacion de la ganadora para Oro: meseta, deslizamiento, Monte Carlo, solape y fuga.

La replica en el complejo de metales dejo las cosas claras:

  G3 retroceso 50/1.0     Oro t +3,08  ·  XAUEUR +0,48 · Plata +0,62 · Platino -1,57 · Paladio +1,31
  G4 regimen d200/canal200 Oro t +2,94  ·  XAUEUR +2,69 · Plata +0,38 · Platino +1,83 · Paladio +2,99

El retroceso era el mejor resultado suelto sobre Oro y NO replica en ningun hermano: estaba ajustado
al Oro. Es la segunda vez que esa familia promete y se cae en la replica.

La familia G4 si replica, y lo que cambia respecto a DON es UNA cosa: donde DON mide el regimen con
una EMA200 sobre velas H1 —ocho dias de mercado—, G4 lo mide con una EMA sobre velas DIARIAS. En un
activo que se mueve por ciclos de años, ocho dias no es el regimen: es ruido reciente.

Uso: python -m research.familias.oro_confirmar
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.familias.motor import caida, datos, ejecutar, metricas, t_stat   # noqa: E402
from research.familias.oro import G4_regimen_dias                              # noqa: E402
from research.montecarlo.base import senal                                     # noqa: E402

MEDIAS = (50, 100, 150, 200, 250)
CANALES = (50, 100, 150, 200, 250)
DESLIZ = (0.0, 0.05, 0.10, 0.20, 0.50)
N_MC, BLOQUE, SEMILLA = 5000, 10, 20261214
GANADORA = dict(media_dias=200, canal=200)


def main() -> int:
    d, anios = datos("XAUUSD")
    lad = G4_regimen_dias(d, **GANADORA)
    t = ejecutar(d, lad)

    print("=" * 104)
    print("1 - MESETA DE PARAMETROS   (¿es 200/200 un pico o el centro de una meseta?)")
    print("=" * 104)
    print("  Celda = total en R.  Filas: media del régimen en DÍAS.  Columnas: canal en velas H1.\n")
    print("          " + "".join(f"{c:>10}" for c in CANALES))
    pos = tot = 0
    for m in MEDIAS:
        fila = f"  {m:>5} d  "
        for c in CANALES:
            s = ejecutar(d, G4_regimen_dias(d, m, c)).r.sum()
            tot += 1
            pos += s > 0
            fila += f"{s:>+10.1f}"
        print(fila)
    print(f"\n  {pos} de {tot} celdas positivas")

    print("\n" + "=" * 104)
    print("2 - DESLIZAMIENTO")
    print("=" * 104)
    print("  " + "".join(f"{f'{x:.0%} ATR':>13}" for x in DESLIZ))
    fila = "  "
    for x in DESLIZ:
        d2 = d.copy()
        d2["spread"] = d2["spread"] + x * d2["atr"]
        fila += f"{ejecutar(d2, lad).r.mean():>+12.3f}R"
    print(fila)
    print("\n  El bróker desliza por debajo del 5 % del ATR en las salidas reales (ADR-0003).")

    print("\n" + "=" * 104)
    print(f"3 - MONTE CARLO por bloques de {BLOQUE} operaciones ({N_MC:,} remuestreos)")
    print("=" * 104)
    rng = np.random.default_rng(SEMILLA)
    r = t.sort_values("t_sal").r.to_numpy()
    nb = len(r) // BLOQUE
    bloques = [r[i * BLOQUE:(i + 1) * BLOQUE] for i in range(nb)]
    dds, tots = np.empty(N_MC), np.empty(N_MC)
    for k in range(N_MC):
        s = np.concatenate([bloques[i] for i in rng.integers(0, nb, size=nb)])
        dds[k], tots[k] = caida(s), s.sum()
    print(f"  caída observada {caida(r):.1f}R · p50 {np.percentile(dds,50):.1f}R · "
          f"p95 {np.percentile(dds,95):.1f}R · p99 {np.percentile(dds,99):.1f}R")
    print(f"  probabilidad de acabar en negativo: {(tots < 0).mean()*100:.1f} %")

    print("\n" + "=" * 104)
    print("4 - SOLAPE CON DON  (el listón: por debajo del 50 %)")
    print("=" * 104)
    don = ejecutar(d, senal(d, 200).astype(int))
    dentro = sum(((don.t_ent <= x.t_ent) & (don.t_sal >= x.t_ent)).any() for x in t.itertuples())
    largas = int((t.lado > 0).sum())
    print(f"  DON hace {len(don)} operaciones; G4 hace {len(t)} ({largas} compras / {len(t)-largas} ventas)")
    print(f"  nacen con una de DON abierta: {dentro}/{len(t)} = {dentro/len(t)*100:.1f} %")
    print(f"  las {len(t)-largas} VENTAS son imposibles para DON por construcción: solo compra.")

    print("\n" + "=" * 104)
    print("5 - FUGA DE FUTURO")
    print("=" * 104)
    base = t.r.sum()
    for k in (1, 2, 4):
        l2 = np.concatenate([np.zeros(k, dtype=int), lad[:len(lad) - k]])
        print(f"  retrasada {k} vela{'s' if k > 1 else ' '}: {ejecutar(d, l2).r.sum():>+8.1f}R "
              f"(base {base:+.1f}R)")
    ade = np.concatenate([lad[1:], np.zeros(1, dtype=int)])
    print(f"  con 1 vela de VENTAJA: {ejecutar(d, ade).r.sum():>+8.1f}R — si se disparara, habría fuga")

    print("\n" + "=" * 104)
    print("6 - FRENTE A LO QUE YA OPERA EN ORO")
    print("=" * 104)
    md, mg = metricas(don, anios), metricas(t, anios)
    print(f"  {'':22} {'n':>5} {'PF':>6} {'R medio':>9} {'total':>9} {'caída':>8} {'t':>7} {'percentil':>10} {'wf':>6}")
    print(f"  {'DON canal 200':22} {md['n']:>5} {md['pf']:>6.2f} {md['r_medio']:>+9.3f} "
          f"{md['total']:>+8.1f}R {md['caida']:>7.1f}R {md['t']:>+7.2f} {'91,9 %':>10} {'6/9':>6}")
    print(f"  {'G4 régimen diario':22} {mg['n']:>5} {mg['pf']:>6.2f} {mg['r_medio']:>+9.3f} "
          f"{mg['total']:>+8.1f}R {mg['caida']:>7.1f}R {mg['t']:>+7.2f} {'100 %':>10} {'9/9':>6}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
