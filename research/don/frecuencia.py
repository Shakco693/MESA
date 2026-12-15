"""¿Cuántas operaciones al año se pueden hacer SIN perder la ventaja?

HIPÓTESIS, registrada antes de medir (15-dic-2026)
--------------------------------------------------
El usuario pide operaciones a diario. Hoy la Mesa hace ~97 al año (una cada 3,8 días). Pasar a una
diaria son ~250: dos veces y media más.

[ADR-0010](../../docs/adr/0010-frecuencia-diaria-no-alcanzable.md) ya refutó las **98 al día** —el
spread se lleva el 33-81 % del riesgo en M5—, pero eso medía bajar de temporalidad. Aquí se mide la
otra palanca, la única que queda sin agotar en H1: **acortar el canal**.

    H: existe un canal más corto que suba la frecuencia manteniendo el listón del proyecto
       (percentil ≥95 contra 400 carteras al azar, t ≥ 2 y R medio > 0) en los CUATRO instrumentos.

Es la palanca que ya se intentó el 8-dic: acortar de 200 a 150 subió las operaciones un 13 % y tumbó
a GOLD al percentil 91 y a BTCUSD al 93 ([ADR-0004](../../docs/adr/0004-canal-por-instrumento.md)).
De ahí salió el reparto actual: 150 en US100Cash y ETHUSD, 200 en GOLD y BTCUSD. Lo que nunca se
barrió es qué pasa MÁS ABAJO, que es justo lo que haría falta para una operación diaria.

Se rechaza si al bajar el canal el percentil cae por debajo de 95 antes de alcanzar la frecuencia
pedida. Se acepta si algún canal llega a ~250 ops/año de cartera con los cuatro por encima de 95.

El método es el de `scripts/auditoria.py`: tantas entradas al azar como operaciones reales, dentro
del MISMO régimen de cada instrumento, con la MISMA gestión. Es la única comparación que distingue
una ventaja de estar largo en un activo que sube.
"""
import sys, pathlib
import numpy as np, pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
from research.montecarlo.base import BROKER, carga, met, operaciones   # noqa: E402
from mesa import estrategia_don as don                                  # noqa: E402

CANALES = [200, 150, 100, 70, 50]
CARTERAS = 100          # resolución de 1 punto de percentil: basta para separar 95 de 90
LISTON = 95.0


def regimen(dd, p):
    """El régimen DESPLEGADO del instrumento (Oro en días desde el 14-dic, el resto EMA200 H1)."""
    if p.regimen_dias:
        d1 = dd[["close"]].resample("1D").agg({"close": "last"}).dropna()
        md = d1.close.ewm(span=p.regimen_dias, adjust=False).mean()
        arr = (d1.close > md).astype(int).shift(1)
        dias = pd.Series(dd.index.normalize(), index=dd.index)
        return arr.reindex(dias.to_numpy()).fillna(0).to_numpy() > 0
    return (dd.close > dd.ema200).to_numpy()


def mide(sy, canal, rng):
    b = BROKER[sy]
    dd = carga(sy)
    p = don.params_desplegados(b)
    reg = regimen(dd, p)
    lad = ((dd.close > dd.high.rolling(canal).max().shift()) & reg).to_numpy().astype(int)
    o = operaciones(dd, lad)
    if o.empty:
        return None
    m = met(list(o.r))
    anios = (dd.index[-1] - dd.index[0]).days / 365.25
    pool = np.flatnonzero(reg)
    az = np.empty(CARTERAS)
    for k in range(CARTERAS):
        x = np.zeros(len(dd), dtype=int)
        x[rng.choice(pool, size=min(len(o), len(pool)), replace=False)] = 1
        oa = operaciones(dd, x)
        az[k] = oa.r.mean() if len(oa) else 0.0
    return {"n": m["n"], "ops_anio": m["n"] / anios, "pf": m["pf"], "r": m["r"], "t": m["t"],
            "dd": m["dd"], "pct": 100.0 * (m["r"] > az).mean(), "anios": anios}


if __name__ == "__main__":
    print(__doc__.split("El método")[0])
    print("=" * 96)
    rng = np.random.default_rng(11)
    tabla = {}
    for sy in BROKER:
        b = BROKER[sy]
        print(f"\n{b}  (canal desplegado: {don.params_desplegados(b).donchian_n})")
        print(f"  {'canal':>6}{'n':>7}{'ops/año':>9}{'PF':>7}{'R medio':>10}{'t':>7}"
              f"{'caída':>8}{'percentil':>11}   listón")
        for c in CANALES:
            r = mide(sy, c, rng)
            if not r:
                continue
            tabla[(b, c)] = r
            marca = "OK" if (r["pct"] >= LISTON and r["t"] >= 2 and r["r"] > 0) else "NO"
            print(f"  {c:>6}{r['n']:>7}{r['ops_anio']:>9.1f}{r['pf']:>7.2f}{r['r']:>+10.3f}"
                  f"{r['t']:>+7.2f}{r['dd']:>8.1f}{r['pct']:>10.1f} %   {marca}")

    print("\n" + "=" * 96)
    print("CARTERA: ops/año sumadas, y si los CUATRO pasan el listón a ese canal")
    print(f"  {'canal':>6}{'ops/año':>10}{'instrumentos que pasan':>26}   veredicto")
    for c in CANALES:
        rs = [tabla.get((BROKER[s], c)) for s in BROKER]
        if not all(rs):
            continue
        ops = sum(r["ops_anio"] for r in rs)
        pasan = sum(1 for r in rs if r["pct"] >= LISTON and r["t"] >= 2 and r["r"] > 0)
        print(f"  {c:>6}{ops:>10.1f}{pasan:>20} de 4      "
              f"{'SIRVE' if pasan == 4 else 'NO: rompe el listón'}")
    print("\n  Para una operación al día harían falta ~250 ops/año de cartera.")
