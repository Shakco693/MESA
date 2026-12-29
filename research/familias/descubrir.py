"""Primera pasada: las cinco familias de PROTOCOLO.md sobre Oro y Bitcoin.

Esto es DESCUBRIMIENTO, no veredicto. Mide todas las variantes pre-registradas con el motor comun y
las ordena. Nada de lo que salga aqui se despliega: lo que pase este filtro va a la prueba contra el
azar, al walk-forward y al solape con DON, y lo que sobreviva todavia tiene que pasar
Benjamini-Hochberg contando TODAS las variantes probadas aqui — que es la razon de fijar el numero
de variantes de antemano y no ir añadiendo hasta que algo salga bien.

Uso: python -m research.familias.descubrir
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.familias.motor import SIMBOLOS, datos, ejecutar, ema, linea, metricas   # noqa: E402


# ------------------------------------------------------------------ las familias
def familia_A_retroceso(d, atras=50, hondo=1.0):
    """A - Retroceso en tendencia.

    Regimen alcista por EMA200; comprar cuando el precio cae `hondo` ATR por debajo de la
    EMA`atras` SIN perder el regimen, y ya esta rebotando (cierre sobre el anterior). DON entra en
    la ruptura, que es el punto mas caro; esto entra en el retroceso de la misma tendencia.
    """
    e = ema(d.close, atras)
    reg = d.close > d.ema200
    bajo = d.close < e - hondo * d.atr
    volviendo = d.close > d.close.shift()            # ya rebotando, no cuchillo cayendo
    return (reg & bajo & volviendo).astype(int).to_numpy()


def familia_B_compresion(d, vent=20, ratio=0.6):
    """B - Ruptura de compresion.

    El rango de las ultimas `vent` velas, medido en ATR, cae por debajo de `ratio` de su mediana
    historica; se entra cuando el precio sale de ese rango. El disparador es la compresion previa,
    no un maximo de N velas: la volatilidad se agrupa y tras un rango estrecho viene expansion.
    """
    alto = d.high.rolling(vent).max()
    bajo = d.low.rolling(vent).min()
    anchura = (alto - bajo) / d.atr
    comprimido = (anchura < ratio * anchura.rolling(2000).median()).shift(1).fillna(False)
    rompe_arriba = d.close > alto.shift()
    rompe_abajo = d.close < bajo.shift()
    return np.where(comprimido & rompe_arriba, 1, np.where(comprimido & rompe_abajo, -1, 0)).astype(int)


def familia_C_exceso(d, velas=5, extremo=3.0):
    """C - Exceso y vuelta.

    Tras `velas` cierres seguidos en la misma direccion Y un recorrido de `extremo` ATR, se opera
    EN CONTRA. Es reversion pura: por construccion deberia correlacionar poco con DON, que es
    tendencia, y eso es justo lo que se busca en una segunda familia.
    """
    sube = (d.close > d.close.shift()).astype(int)
    racha = sube.rolling(velas).sum()
    mov = (d.close - d.close.shift(velas)).abs() / d.atr
    grande = mov >= extremo
    return np.where((racha == velas) & grande, -1, np.where((racha == 0) & grande, 1, 0)).astype(int)


def familia_D_d1(d, rapida=20, lenta=50, canal=20):
    """D - Tendencia en D1.

    Velas diarias, cruce de medias y ruptura del canal de `canal` dias; la señal del dia vale para
    la primera vela H1 del dia siguiente. Mas lento es menos ruido; la apuesta es que solape menos
    con DON que H4, que solapaba el 86-91 % y por eso no sirvio como segunda familia.
    """
    d1 = d[["open", "high", "low", "close"]].resample("1D").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    er, el = ema(d1.close, rapida), ema(d1.close, lenta)
    alto = d1.high.rolling(canal).max().shift()
    bajo = d1.low.rolling(canal).min().shift()
    sig = pd.Series(0, index=d1.index, dtype=int)
    sig[(er > el) & (d1.close > alto)] = 1
    sig[(er < el) & (d1.close < bajo)] = -1
    sig = sig.shift(1).fillna(0).astype(int)         # la del dia D se opera el dia D+1

    dias = pd.Series(d.index.normalize(), index=d.index)
    primera = ~dias.duplicated()
    valores = sig.reindex(dias.to_numpy()).fillna(0).to_numpy().astype(int)
    s = np.zeros(len(d), dtype=int)
    s[primera.to_numpy()] = valores[primera.to_numpy()]
    return s


def familia_E_rango_nocturno(d, hora_ini=8, largo=3):
    """E - Ruptura del rango de apertura.

    Rango de las primeras `largo` velas desde las `hora_ini` (hora de servidor); se opera su
    ruptura el resto del dia. El Oro acumula informacion con el mercado cerrado y la resuelve al
    abrir; Bitcoin no cierra, asi que se espera que funcione en uno y no en el otro. Esa asimetria
    es parte de la prueba: si funcionara igual en los dos, seria señal de que mide otra cosa.
    """
    df = pd.DataFrame({"h": d.index.hour, "d": d.index.normalize(),
                       "high": d.high.to_numpy(), "low": d.low.to_numpy(),
                       "close": d.close.to_numpy()}, index=d.index)
    en_rango = (df.h >= hora_ini) & (df.h < hora_ini + largo)
    techo = df.high.where(en_rango).groupby(df.d).transform("max")
    suelo = df.low.where(en_rango).groupby(df.d).transform("min")
    despues = df.h >= hora_ini + largo
    s = np.where(despues & (df.close > techo), 1, np.where(despues & (df.close < suelo), -1, 0))
    return s.astype(int)


# ------------------------------------------------------------------ variantes pre-registradas
VARIANTES = [
    ("A retroceso 50/1.0", lambda d: familia_A_retroceso(d, 50, 1.0)),
    ("A retroceso 50/1.5", lambda d: familia_A_retroceso(d, 50, 1.5)),
    ("A retroceso 100/1.0", lambda d: familia_A_retroceso(d, 100, 1.0)),
    ("B compresion 20/0.6", lambda d: familia_B_compresion(d, 20, 0.6)),
    ("B compresion 40/0.6", lambda d: familia_B_compresion(d, 40, 0.6)),
    ("B compresion 20/0.4", lambda d: familia_B_compresion(d, 20, 0.4)),
    ("C exceso 5/3.0", lambda d: familia_C_exceso(d, 5, 3.0)),
    ("C exceso 7/4.0", lambda d: familia_C_exceso(d, 7, 4.0)),
    ("C exceso 4/2.0", lambda d: familia_C_exceso(d, 4, 2.0)),
    ("D diario 20/50/20", lambda d: familia_D_d1(d, 20, 50, 20)),
    ("D diario 10/30/10", lambda d: familia_D_d1(d, 10, 30, 10)),
    ("E rango 8h/3", lambda d: familia_E_rango_nocturno(d, 8, 3)),
    ("E rango 0h/4", lambda d: familia_E_rango_nocturno(d, 0, 4)),
]


def main() -> int:
    print("=" * 118)
    print("PRIMERA PASADA - 5 familias, 13 variantes pre-registradas, Oro y Bitcoin")
    print("=" * 118)
    print("Descubrimiento, no veredicto. Lo que pase aqui va contra el azar, al walk-forward y al")
    print("solape con DON, y luego a Benjamini-Hochberg contando las 26 pruebas (13 x 2).\n")
    filas = []
    for sym, nombre in SIMBOLOS.items():
        d, anios = datos(sym)
        print(f"\n{'-'*118}\n{nombre}  ({anios:.1f} anios, {len(d):,} velas H1)\n")
        for et, f in VARIANTES:
            try:
                lad = f(d)
            except Exception as e:
                print(f"  {et:30} error: {type(e).__name__}: {str(e)[:60]}")
                continue
            m = metricas(ejecutar(d, lad), anios)
            print(linea(et, m))
            if m.get("n"):
                filas.append({"sym": nombre, "variante": et, **m})

    r = pd.DataFrame(filas)
    print("\n" + "=" * 118)
    print("LAS QUE SUPERAN n >= 100, R MEDIO > 0 Y t >= 2,0")
    print("=" * 118)
    ok = r[(r.t >= 2.0) & (r.r_medio > 0) & (r.n >= 100)].sort_values("t", ascending=False)
    if not len(ok):
        print("  Ninguna variante supera el liston en ninguno de los dos instrumentos.")
    else:
        for x in ok.itertuples():
            print(f"  {x.sym:8} {x.variante:30} n={x.n:>5} PF={x.pf:>5.2f} R={x.r_medio:>+6.3f} "
                  f"t={x.t:>+5.2f} caida={x.caida:>6.1f}R")
        en_dos = ok.groupby("variante").size()
        dobles = list(en_dos[en_dos == 2].index)
        print(f"\n  Replicacion sin reajustar - pasan en LOS DOS: {dobles if dobles else 'ninguna'}")
    r.to_csv(ROOT / "research" / "familias" / "primera_pasada.csv", index=False)
    print(f"\n  tabla completa en research/familias/primera_pasada.csv ({len(r)} filas)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
