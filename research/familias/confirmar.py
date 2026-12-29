"""Tercera pasada: lo que separa «prometedor» de «desplegable».

`D diario 20/50/20` ha pasado replicacion, t, percentil contra el azar, Benjamini-Hochberg y solape
con DON. Falta lo que en su dia llevo a DON de prometedora a ACTIVA, y que es justo lo que detecta
un ajuste disfrazado de hallazgo:

  1. MESETA DE PARAMETROS. Si 20/50/20 es un pico rodeado de celdas negativas, el numero esta
     ajustado al pasado y no sobrevivira al futuro. Si esta en medio de una meseta, el hallazgo es
     la IDEA y no el parametro.
  2. DESLIZAMIENTO. Una ventaja que desaparece al cobrar medio ATR de deslizamiento no es una
     ventaja: es una factura que todavia no ha llegado.
  3. MONTE CARLO POR BLOQUES. La caida observada es UNA muestra. Remuestreando por bloques (que
     conserva las rachas) se ve que caida hay que estar dispuesto a aguantar de verdad.

Uso: python -m research.familias.confirmar
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.familias.descubrir import familia_D_d1              # noqa: E402
from research.familias.motor import (SIMBOLOS, caida, datos,      # noqa: E402
                                     ejecutar, metricas, t_stat)

RAPIDA = (10, 15, 20, 25, 30)
LENTA = (30, 40, 50, 60, 70)
CANAL = (10, 15, 20, 25, 30)
DESLIZ = (0.0, 0.05, 0.10, 0.20, 0.50)       # en ATR
N_MC, BLOQUE, SEMILLA = 5000, 10, 20261213


def main() -> int:
    print("=" * 104)
    print("1 - MESETA DE PARAMETROS   (¿es 20/50/20 un pico o el centro de una meseta?)")
    print("=" * 104)
    for sym, nombre in SIMBOLOS.items():
        d, anios = datos(sym)
        print(f"\n{nombre} - cruce de medias, canal fijo en 20. Celda = total en R\n")
        print("        " + "".join(f"{l:>9}" for l in LENTA) + "   (lenta)")
        pos = tot = 0
        for r_ in RAPIDA:
            fila = f"  {r_:>4}  "
            for l in LENTA:
                if r_ >= l:
                    fila += f"{'·':>9}"
                    continue
                t = ejecutar(d, familia_D_d1(d, r_, l, 20))
                s = t.r.sum() if len(t) else 0.0
                tot += 1
                pos += s > 0
                fila += f"{s:>+9.1f}"
            print(fila)
        print(f"  (rapida)                                           {pos} de {tot} celdas positivas")

        print(f"\n{nombre} - canal, con medias fijas en 20/50\n")
        fila = "        "
        for c in CANAL:
            t = ejecutar(d, familia_D_d1(d, 20, 50, c))
            fila += f"  canal {c}: {t.r.sum() if len(t) else 0:>+7.1f}R"
        print(fila)

    print("\n" + "=" * 104)
    print("2 - DESLIZAMIENTO   (la ventaja tiene que sobrevivir a que el broker ejecute peor)")
    print("=" * 104)
    print(f"{'instrumento':10} " + "".join(f"{f'{s:.0%} ATR':>12}" for s in DESLIZ))
    for sym, nombre in SIMBOLOS.items():
        d, anios = datos(sym)
        lad = familia_D_d1(d, 20, 50, 20)
        fila = f"{nombre:10} "
        for s in DESLIZ:
            d2 = d.copy()
            d2["spread"] = d2["spread"] + s * d2["atr"]
            t = ejecutar(d2, lad)
            fila += f"{t.r.mean() if len(t) else 0:>+11.3f}R"
        print(fila)
    print("\n  El broker desliza por debajo del 5 % del ATR en las salidas reales medidas (ADR-0003).")

    print("\n" + "=" * 104)
    print(f"3 - MONTE CARLO por bloques de {BLOQUE} operaciones ({N_MC:,} remuestreos)")
    print("=" * 104)
    print("  Los bloques conservan las rachas: remuestrear operacion a operacion las rompe y da")
    print("  una caida optimista que nunca se sufrira.\n")
    print(f"{'instrumento':10} {'observada':>11} {'p50':>9} {'p95':>9} {'p99':>9} {'prob. negativo':>16}")
    rng = np.random.default_rng(SEMILLA)
    for sym, nombre in SIMBOLOS.items():
        d, anios = datos(sym)
        t = ejecutar(d, familia_D_d1(d, 20, 50, 20)).sort_values("t_sal")
        r = t.r.to_numpy()
        nb = len(r) // BLOQUE
        bloques = [r[i * BLOQUE:(i + 1) * BLOQUE] for i in range(nb)]
        dds, tots = np.empty(N_MC), np.empty(N_MC)
        for k in range(N_MC):
            idx = rng.integers(0, nb, size=nb)
            s = np.concatenate([bloques[i] for i in idx])
            dds[k] = caida(s)
            tots[k] = s.sum()
        print(f"{nombre:10} {caida(r):>10.1f}R {np.percentile(dds,50):>8.1f}R "
              f"{np.percentile(dds,95):>8.1f}R {np.percentile(dds,99):>8.1f}R "
              f"{(tots < 0).mean()*100:>15.1f} %")

    print("\n" + "=" * 104)
    print("4 - RESUMEN DE LA CANDIDATA  D diario 20/50/20")
    print("=" * 104)
    for sym, nombre in SIMBOLOS.items():
        d, anios = datos(sym)
        t = ejecutar(d, familia_D_d1(d, 20, 50, 20))
        m = metricas(t, anios)
        print(f"  {nombre:8} n={m['n']:>4} · {m['ops_anio']:.0f} ops/año · PF {m['pf']:.2f} · "
              f"acierto {m['acierto']:.1f} % · R medio {m['r_medio']:+.3f} · total {m['total']:+.1f} R · "
              f"caída {m['caida']:.1f} R · t {m['t']:+.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
