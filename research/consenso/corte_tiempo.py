"""Cortar por tiempo: ¿y si no dejamos ninguna posicion abierta mas de N horas?

Pregunta directa del usuario el 11-dic-2026: «no me parece correcto tener operaciones abiertas
19 horas».

El estudio de duracion (research.consenso.duracion) mostro que las operaciones largas son las unicas
que ganan y las cortas las que arrasan. PERO eso es correlacion, no una palanca: la duracion es un
RESULTADO, no una decision. Una operacion que toca el stop en dos horas es corta PORQUE perdio, no
pierde por ser corta.

La prueba causal es esta: cerrar a la fuerza al cumplir N horas, decidido de antemano, y ver que pasa.
Es la unica forma de responder a la pregunta sin engañarse.

Uso: python -m research.consenso.corte_tiempo
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mesa.strategy import VENTANA                                        # noqa: E402
from research.consenso.salida import simular_salida                      # noqa: E402
from research.consenso.umbral import ARCH, senales_cache                 # noqa: E402
from research.instrumentos.correr import costes                          # noqa: E402
from research.oro.sim import cargar                                      # noqa: E402

SIMBOLOS = ("BTCUSD", "US100Cash", "GOLD", "ETHUSD")
HORAS = (4, 8, 12, 19, 24, 48, 72)


def met(r):
    if not len(r):
        return "n=0"
    g, p = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = (np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max()
    return (f"n={len(r):4d} aciertos={np.mean(r > 0) * 100:5.1f}% PF={g / p if p else 99:5.2f} "
            f"R medio={r.mean():+.3f} total={r.sum():+8.1f}R caída={dd:6.1f}R")


def main() -> int:
    acum = {}
    for sym in SIMBOLOS:
        h1 = cargar(ROOT / "data" / ARCH[sym])
        sen = senales_cache(sym, h1, VENTANA["H1"])
        cost = costes(sym)
        print(f"\n{sym}")
        base = simular_salida(h1, sen, 35, 15, cost).r.to_numpy()
        print(f"  {'sin corte (lo desplegado)':26} {met(base)}")
        acum.setdefault("base", []).append(base)
        for h in HORAS:
            r = simular_salida(h1, sen, 35, 15, cost, max_h=h).r.to_numpy()
            print(f"  {f'cortar a las {h} h':26} {met(r)}   {r.sum() - base.sum():+.1f}R")
            acum.setdefault(h, []).append(r)

    print("\n" + "=" * 104)
    print("LOS CUATRO JUNTOS")
    tot = {k: np.concatenate(v) for k, v in acum.items()}
    print(f"  {'sin corte (lo desplegado)':26} {met(tot['base'])}")
    for h in HORAS:
        print(f"  {f'cortar a las {h} h':26} {met(tot[h])}   {tot[h].sum() - tot['base'].sum():+.1f}R")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
