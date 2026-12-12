"""Conjunto de canales: lo que hace un seguidor de tendencia profesional y la Mesa no.

La Mesa usa UN canal por instrumento (200 en BTC y GOLD, 150 en ETH y US100Cash). Las casas de
managed futures no eligen un plazo: promedian varios, porque el plazo "bueno" cambia de epoca y
quedarse con uno es quedarse con un ajuste. La Mesa ya tiene la condicion que hace que promediar
funcione: su superficie de parametros es una meseta, 25 de 25 celdas positivas.

Se reparte el MISMO riesgo entre los N canales (cada operacion vale 1/N), asi que el dinero
arriesgado no cambia; lo que cambia es en cuantas apuestas se reparte.

DOS TRAMPAS que este script evita a proposito, porque la primera version las tenia:

  1. La curva de resultados hay que ordenarla POR TIEMPO antes de medir la caida. Concatenar el
     historial del canal 100, luego el del 150, etc., da una caida que no existio nunca.
  2. El estadistico t del conjunto NO es comparable con el de un canal solo. Son 4 veces mas
     operaciones, pero no son independientes: son los mismos movimientos vistos a cuatro plazos.
     t crece con la raiz de n y eso es aritmetica, no evidencia. Aqui se da el t del conjunto
     SOLO como referencia marcada, y lo que se compara es la caida y el total.

Uso: python -m research.montecarlo.conjunto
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


def curva(t: pd.DataFrame) -> np.ndarray:
    """Serie de R ORDENADA POR FECHA DE SALIDA: así se vivió la cuenta."""
    return t.sort_values("t_sal").r.to_numpy()


def caida(r: np.ndarray) -> float:
    eq = np.cumsum(r)
    return float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())


def fila(et, t, base_total=None, marca_t=False):
    r = curva(t)
    g, p = r[r > 0].sum(), -r[r < 0].sum()
    tt = r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 1 and r.std(ddof=1) else 0
    s = (f"{et:28} n={len(r):5d} PF={g/p if p else 99:5.2f} total={r.sum():+7.1f}R "
         f"caída={caida(r):6.1f}R  R/caída={r.sum()/max(caida(r), 1e-9):5.2f}  t={tt:+6.2f}{'*' if marca_t else ' '}")
    if base_total is not None:
        s += f"  {r.sum()-base_total:+.1f}R"
    return s


def conjunto_de(d, canales=CONJUNTO) -> pd.DataFrame:
    partes = []
    for n in canales:
        t = operaciones(d, senal(d, n), 1.5, 6.0, 120)
        t = t.copy()
        t["r"] = t["r"] / len(canales)          # mismo riesgo total, repartido entre los canales
        t["canal"] = n
        partes.append(t)
    return pd.concat(partes, ignore_index=True)


def main() -> int:
    cart_base, cart_conj = [], []
    for sym in TODOS:
        d = carga(sym, "H1")
        base = operaciones(d, senal(d, CANAL[sym]), 1.5, 6.0, 120)
        conj = conjunto_de(d)
        print(f"\n{NOMBRE.get(sym, sym)}")
        print("  " + fila(f"canal {CANAL[sym]} (desplegado)", base))
        print("  " + fila(f"conjunto {CONJUNTO}", conj, base.r.sum(), marca_t=True))
        cart_base.append(base); cart_conj.append(conj)

    print("\n" + "=" * 112)
    print("CARTERA (los cuatro instrumentos, curva ordenada por fecha de salida)")
    print("=" * 112)
    b, c = pd.concat(cart_base, ignore_index=True), pd.concat(cart_conj, ignore_index=True)
    print("  " + fila("un canal por instrumento", b))
    print("  " + fila("conjunto de canales", c, b.r.sum(), marca_t=True))
    rb, rc = curva(b), curva(c)
    print(f"\n  la caída máxima pasa de {caida(rb):.1f} R a {caida(rc):.1f} R  "
          f"({(caida(rc)/caida(rb)-1)*100:+.0f} %)")
    print(f"  con el mismo total ({rb.sum():+.1f} R vs {rc.sum():+.1f} R), el R por unidad de caída pasa de "
          f"{rb.sum()/caida(rb):.2f} a {rc.sum()/caida(rc):.2f}")
    print(f"\n  * el t del conjunto NO es comparable: son {len(rc)/len(rb):.1f} veces más operaciones y no son")
    print("    independientes (los mismos movimientos a cuatro plazos). Lo comparable es total y caída.")

    print("\n" + "=" * 112)
    print("WALK-FORWARD por bloques de 3 años (R medio de cartera; el conjunto va al mismo riesgo total)")
    print("=" * 112)
    b2, c2 = b.sort_values("t_sal"), c.sort_values("t_sal")
    print(f"{'bloque':14} {'un canal':>22} {'conjunto':>22}")
    for ini in range(2011, 2027, 3):
        fin = ini + 3
        mb = b2[(b2.t_sal.dt.year >= ini) & (b2.t_sal.dt.year < fin)]
        mc = c2[(c2.t_sal.dt.year >= ini) & (c2.t_sal.dt.year < fin)]
        if not len(mb) and not len(mc):
            continue
        print(f"{ini}-{fin-1:<9} {mb.r.sum():>+9.1f}R ({len(mb):>4} ops) {mc.r.sum():>+9.1f}R ({len(mc):>4} ops)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
