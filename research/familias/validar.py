"""Segunda pasada: las supervivientes contra el azar, el walk-forward y —sobre todo— DON.

La primera pasada dejo una candidata que replica en los dos instrumentos sin reajustar:
`D diario 20/50/20`, tendencia sobre velas diarias con cruce de medias y ruptura de canal.

Pero que una estrategia gane dinero no la convierte en una SEGUNDA familia. D sigue siendo
seguimiento de tendencia, igual que DON. Si abre cuando DON ya esta dentro, no diversifica nada:
es la misma operacion vista mas despacio. Eso es exactamente lo que tumbo a la version H4, que
tenia mejor t que la desplegada (+5,61) y solapaba el 86-91 %.

El orden de las pruebas esta elegido para que la que mas probablemente mate a la candidata vaya
primero, no la ultima.

Uso: python -m research.familias.validar
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.familias.descubrir import VARIANTES, familia_D_d1          # noqa: E402
from research.familias.motor import (SIMBOLOS, caida, datos, ejecutar,   # noqa: E402
                                     linea, metricas, p_una_cola, t_stat)
from research.montecarlo.base import senal                               # noqa: E402

CANAL_DON = {"XAUUSD": 200, "BTCUSD": 200}
N_AZAR, SEMILLA, Q_BH = 400, 20261213, 0.10
CANDIDATAS = [("D diario 20/50/20", lambda d: familia_D_d1(d, 20, 50, 20)),
              ("D diario 10/30/10", lambda d: familia_D_d1(d, 10, 30, 10))]


def solape(cand: pd.DataFrame, don: pd.DataFrame) -> tuple[float, float]:
    """% de operaciones de la candidata que nacen con una de DON viva, y % de horas solapadas."""
    if not len(cand) or not len(don):
        return 0.0, 0.0
    dentro = sum(((don.t_ent <= x.t_ent) & (don.t_sal >= x.t_ent)).any() for x in cand.itertuples())
    # horas de exposicion compartida frente a las horas de la candidata
    h_c = (cand.t_sal - cand.t_ent).dt.total_seconds().sum() / 3600
    comp = 0.0
    for x in cand.itertuples():
        sol = (don.t_sal.clip(upper=x.t_sal) - don.t_ent.clip(lower=x.t_ent)).dt.total_seconds()
        comp += sol[sol > 0].sum() / 3600
    return dentro / len(cand) * 100, (comp / h_c * 100 if h_c else 0.0)


def contra_azar(d, lados, r_real, semilla=SEMILLA):
    """Carteras del MISMO tamaño que entran al azar, con el mismo reparto de lados.

    Que el azar respete el reparto largo/corto importa: si la candidata es 70 % compras y el azar
    fuera 50/50, se estaria comparando con otra cosa.
    """
    rng = np.random.default_rng(semilla)
    pos = np.flatnonzero(lados != 0)
    n = len(pos)
    if n < 10:
        return float("nan"), float("nan")
    reparto = lados[pos]
    validas = np.flatnonzero(np.isfinite(d.atr.to_numpy()) & (d.atr.to_numpy() > 0))
    validas = validas[(validas > 0) & (validas < len(d) - 1)]
    medias = []
    for _ in range(N_AZAR):
        falsos = np.zeros(len(d), dtype=int)
        elegidas = rng.choice(validas, size=min(n, len(validas)), replace=False)
        falsos[elegidas] = rng.permutation(reparto)[:len(elegidas)]
        t = ejecutar(d, falsos)
        if len(t):
            medias.append(t.r.mean())
    if not medias:
        return float("nan"), float("nan")
    m = np.array(medias)
    return float((m < r_real).mean() * 100), float(m.mean())


def main() -> int:
    print("=" * 112)
    print("PRUEBA 1 - SOLAPE CON DON   (el liston: por debajo del 50 %; H4 murio aqui con 86-91 %)")
    print("=" * 112)
    guardado = {}
    for sym, nombre in SIMBOLOS.items():
        d, anios = datos(sym)
        don = ejecutar(d, senal(d, CANAL_DON[sym]).astype(int))
        print(f"\n{nombre}   (DON: {len(don)} operaciones)")
        for et, f in CANDIDATAS:
            lad = f(d)
            t = ejecutar(d, lad)
            pc, ph = solape(t, don)
            largas = (t.lado > 0).sum()
            print(f"  {et:22} n={len(t):>4} · {largas} compras / {len(t)-largas} ventas · "
                  f"nacen dentro de DON {pc:>5.1f} % · horas solapadas {ph:>5.1f} %  "
                  f"{'PASA' if pc < 50 else 'NO PASA'}")
            guardado[(nombre, et)] = (d, anios, lad, t, don)

    print("\n" + "=" * 112)
    print("PRUEBA 2 - DE DONDE SALE EL DINERO: ¿aporta el lado CORTO, que DON no puede operar?")
    print("=" * 112)
    for (nombre, et), (d, anios, lad, t, don) in guardado.items():
        if not len(t):
            continue
        lg, ct = t[t.lado > 0], t[t.lado < 0]
        print(f"\n{nombre} · {et}")
        print(linea("  solo compras", metricas(lg, anios)))
        print(linea("  solo ventas", metricas(ct, anios)))

    print("\n" + "=" * 112)
    print(f"PRUEBA 3 - CONTRA EL AZAR  ({N_AZAR} carteras con el mismo tamaño y el mismo reparto de lados)")
    print("=" * 112)
    print(f"{'instrumento':10} {'variante':22} {'R medio':>9} {'azar':>9} {'percentil':>11}  veredicto")
    pcts = {}
    for (nombre, et), (d, anios, lad, t, don) in guardado.items():
        if not len(t):
            continue
        pct, az = contra_azar(d, lad, t.r.mean())
        pcts[(nombre, et)] = pct
        print(f"{nombre:10} {et:22} {t.r.mean():>+9.3f} {az:>+9.3f} {pct:>10.1f} %  "
              f"{'pasa' if pct >= 95 else 'NO: < 95 %'}")

    print("\n" + "=" * 112)
    print("PRUEBA 4 - WALK-FORWARD por bloques de 3 años (sin reajustar nada)")
    print("=" * 112)
    for (nombre, et), (d, anios, lad, t, don) in guardado.items():
        if not len(t):
            continue
        print(f"\n{nombre} · {et}")
        t2 = t.sort_values("t_sal")
        for ini in range(2001, 2027, 3):
            g = t2[(t2.t_sal.dt.year >= ini) & (t2.t_sal.dt.year < ini + 3)]
            if not len(g):
                continue
            marca = "+" if g.r.sum() > 0 else "-"
            print(f"   {ini}-{ini+2}  {g.r.sum():>+8.1f} R  ({len(g):>3} ops)  {marca}")

    print("\n" + "=" * 112)
    print(f"PRUEBA 5 - BENJAMINI-HOCHBERG (q = {Q_BH}) sobre las 26 pruebas de la primera pasada")
    print("=" * 112)
    tabla = pd.read_csv(ROOT / "research" / "familias" / "primera_pasada.csv")
    ps = sorted((p_una_cola(x.t), x.sym, x.variante, x.t) for x in tabla.itertuples())
    k = 0
    for i, (p, _s, _v, _t) in enumerate(ps, 1):
        if p <= Q_BH * i / len(ps):
            k = i
    print(f"  {len(ps)} pruebas · umbral BH = {Q_BH * k / len(ps):.5f} (rango {k})")
    for p, s, v, tt in ps[:8]:
        print(f"    {s:8} {v:22} t={tt:>+6.2f}  p={p:.6f}  "
              f"{'sobrevive' if ps.index((p, s, v, tt)) < k else '-'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
