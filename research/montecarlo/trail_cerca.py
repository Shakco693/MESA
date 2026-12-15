"""¿Y si el trailing fuera mas CERCA? La palanca que nunca se midio.

El usuario lo ha observado cuatro veces: «llegan a positivo y acaban en el stop». Tiene razon y
ahora se sabe por que: con SL 1,5 ATR y trailing 6 ATR, el stop NO se mueve hasta +3,00 R, y solo
un tercio de las operaciones llega ahi. Una de cada cuatro sube a +1 R, se da la vuelta y muere en
el stop sin que nada la haya protegido.

Lo ya medido en este proyecto:
  · break-even a +0,5 / 1 / 1,5 / 2 / 3 R  -> las cinco pierden (ADR-0005)
  · cierre parcial a +1 / 1,5 / 2 / 3 R    -> las cuatro pierden (ADR-0005)
  · el agente que recoge                   -> pierde (RECOGER.md)
  · corte por tiempo                       -> pierde en los 7 horizontes (ADR-0016)
  · trailing 6 / 8 / 10 / 14 ATR           -> 10 da mas R y la misma ventaja neta

TODOS los trailings probados son 6 o MAS. Acercarlo —2, 3, 4, 5 ATR— baja el umbral de proteccion
a +0,33 / +1,00 / +1,67 / +2,33 R, que es literalmente lo que el usuario pide. Nunca se midio.

Se mide igual que se midio el alejarlo: no basta con el R total, hay que comparar contra 400
carteras de entradas AL AZAR gestionadas CON EL MISMO TRAILING. Esa es la prueba que demostro que
el trail 10 daba mas R sin mas ventaja.

Uso: python -m research.montecarlo.trail_cerca
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "montecarlo"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except (AttributeError, ValueError):
    pass

from base import carga, operaciones, senal        # noqa: E402

TRAILS = (2.0, 3.0, 4.0, 4.5, 5.0, 6.0, 8.0)
CANAL = {"BTCUSD": 200, "ETHUSD": 150, "XAUUSD": 200, "NAS100": 150}
NOM = {"XAUUSD": "GOLD", "NAS100": "US100Cash"}
N_AZAR, SEMILLA = 400, 11


def caida(r):
    eq = np.cumsum(r)
    return float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())


def main() -> int:
    print("=" * 112)
    print("EL TRAILING, MÁS CERCA DE LO QUE SE HABÍA PROBADO NUNCA")
    print("=" * 112)
    print("Columna clave: VENTAJA NETA = R real − R de 400 carteras al azar con el MISMO trailing.")
    print("Es la que demostró que alejarlo daba más R sin más ventaja. Aquí decide igual.\n")
    acum = {}
    for sym, canal in CANAL.items():
        d = carga(sym)
        lad = senal(d, canal)
        reg = (d.close > d.ema200).to_numpy()
        pool = np.flatnonzero(reg)
        print(f"\n{NOM.get(sym, sym)}")
        print(f"  {'trail':>6} {'protege en':>11} {'n':>5} {'PF':>6} {'total':>9} {'caída':>8} "
              f"{'R/caída':>8} {'R real':>8} {'R azar':>8} {'ventaja':>9} {'pctil':>7}")
        for tr in TRAILS:
            t = operaciones(d, lad, 1.5, tr, 120)
            if not len(t):
                continue
            r = t.sort_values("t_sal").r.to_numpy()
            g, p = r[r > 0].sum(), -r[r < 0].sum()
            rng = np.random.default_rng(SEMILLA)
            az = np.empty(N_AZAR)
            for k in range(N_AZAR):
                x = np.zeros(len(d), dtype=int)
                x[rng.choice(pool, size=min(len(t), len(pool)), replace=False)] = 1
                oa = operaciones(d, x, 1.5, tr, 120)
                az[k] = oa.r.mean() if len(oa) else 0.0
            vent = r.mean() - az.mean()
            pct = 100.0 * (r.mean() > az).mean()
            acum.setdefault(tr, []).append((r.sum(), caida(r), vent, pct, len(r)))
            print(f"  {tr:>6.1f} {f'+{(tr-1.5)/1.5:.2f} R':>11} {len(r):>5} {g/p if p else 99:>6.2f} "
                  f"{r.sum():>+8.1f}R {caida(r):>7.1f}R {r.sum()/caida(r):>8.2f} {r.mean():>+8.3f} "
                  f"{az.mean():>+8.3f} {vent:>+8.3f}R {pct:>6.1f}%")

    print("\n" + "=" * 112)
    print("LOS CUATRO JUNTOS")
    print("=" * 112)
    print(f"  {'trail':>6} {'protege en':>11} {'ops':>6} {'total':>10} {'ventaja neta media':>20} "
          f"{'percentil mínimo':>18}")
    for tr in TRAILS:
        v = acum.get(tr)
        if not v:
            continue
        print(f"  {tr:>6.1f} {f'+{(tr-1.5)/1.5:.2f} R':>11} {sum(x[4] for x in v):>6} "
              f"{sum(x[0] for x in v):>+9.1f}R {np.mean([x[2] for x in v]):>+19.3f}R "
              f"{min(x[3] for x in v):>17.1f}%")
    print("\n  El listón del proyecto: percentil >= 95 en TODOS los instrumentos, no de media.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
