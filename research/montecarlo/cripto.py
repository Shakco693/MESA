"""Auditoria de como opera la Mesa en BTCUSD y ETHUSD.

Tres preguntas de hecho, no de opinion:

1. Cuanto tiempo son OPERABLES. DON solo compra y solo con el cierre sobre la EMA200 H1. Si el
   regimen alcista ocupa la mitad del calendario, la otra mitad esta vetada por diseño.
2. Cuanto se parecen entre si. BTC y ETH cuentan como dos instrumentos para la diversificacion.
   Si sus operaciones coinciden en el tiempo y en el signo, en realidad son una.
3. Que forma tiene el resultado: de donde sale el dinero, de muchas pequeñas o de pocas colas.

Uso: python -m research.montecarlo.cripto
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.montecarlo.base import carga, operaciones, senal   # noqa: E402

# En la base de investigacion los dos no-cripto van con su nombre de mercado, no con el del broker
TODOS = ("BTCUSD", "ETHUSD", "XAUUSD", "NAS100")
NOMBRE = {"XAUUSD": "GOLD", "NAS100": "US100Cash"}
CANAL = {"BTCUSD": 200, "ETHUSD": 150, "XAUUSD": 200, "NAS100": 150}


def main() -> int:
    datos, ops = {}, {}
    print("=" * 100)
    print("1 · CUANTO TIEMPO ES OPERABLE  (DON solo compra, y solo con el cierre sobre la EMA200 H1)")
    print("=" * 100)
    print(f"{'instrumento':12} {'años':>6} {'alcista':>9} {'rompe canal':>12} {'ops':>6} {'ops/año':>8} "
          f"{'1 cada':>8} {'R total':>9}")
    for sym in TODOS:
        d = carga(sym, "H1")
        n = CANAL[sym]
        alcista = (d.close > d.ema200).mean() * 100
        rompe = (d.close > d.high.rolling(n).max().shift()).mean() * 100
        t = operaciones(d, senal(d, n), 1.5, 6.0, 120)
        anios = (d.index[-1] - d.index[0]).days / 365.25
        datos[sym], ops[sym] = d, t
        print(f"{NOMBRE.get(sym, sym):12} {anios:>6.1f} {alcista:>8.1f}% {rompe:>11.2f}% {len(t):>6} {len(t)/anios:>8.1f} "
              f"{365.25/max(len(t)/anios,.01):>6.0f} d {t.r.sum():>+9.1f}")

    print("\n" + "=" * 100)
    print("2 · ¿BTC Y ETH SON DOS APUESTAS O UNA?")
    print("=" * 100)
    b, e = ops["BTCUSD"], ops["ETHUSD"]
    # solape: cuantas operaciones de ETH nacen mientras hay una de BTC viva, y al reves
    def solape(a, c):
        viva = 0
        for t in a.itertuples():
            if ((c.t_ent <= t.t_ent) & (c.t_sal >= t.t_ent)).any():
                viva += 1
        return viva
    sb, se = solape(b, e), solape(e, b)
    print(f"  operaciones BTC que nacen con una de ETH abierta: {sb:4d} de {len(b)}  ({sb/len(b)*100:.0f} %)")
    print(f"  operaciones ETH que nacen con una de BTC abierta: {se:4d} de {len(e)}  ({se/len(e)*100:.0f} %)")
    # correlacion del rendimiento diario de los dos activos
    cb = datos["BTCUSD"].close.resample("1D").last().pct_change().dropna()
    ce = datos["ETHUSD"].close.resample("1D").last().pct_change().dropna()
    j = cb.align(ce, join="inner")
    print(f"  correlación del rendimiento DIARIO de los dos activos: {j[0].corr(j[1]):.2f}")
    # y el regimen: cuantas horas coinciden en alcista
    ra = (datos["BTCUSD"].close > datos["BTCUSD"].ema200).astype(int)
    re = (datos["ETHUSD"].close > datos["ETHUSD"].ema200).astype(int)
    ja, je = ra.align(re, join="inner")
    print(f"  coinciden en régimen (ambos alcistas o ambos bajistas): {(ja == je).mean()*100:.0f} % de las horas")

    print("\n" + "=" * 100)
    print("3 · DE DONDE SALE EL DINERO")
    print("=" * 100)
    for sym in TODOS:
        t = ops[sym]
        r = np.sort(t.r.to_numpy())[::-1]
        tot = r.sum()
        print(f"\n{sym}  ({len(r)} operaciones, {tot:+.1f} R)")
        for k in (1, 3, 5, 10):
            pct = k / len(r) * 100
            print(f"   las {k:2d} mejores ({pct:4.1f} % de las ops) aportan {r[:k].sum():>+8.1f} R "
                  f"= {r[:k].sum()/tot*100:>5.0f} % del total")
        print(f"   sin ellas, las {len(r)-10} restantes suman {r[10:].sum():+.1f} R")
        print(f"   acierto {np.mean(r > 0)*100:.1f} % · ganadora media {r[r>0].mean():+.2f} R · "
              f"perdedora media {r[r<0].mean():+.2f} R")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
