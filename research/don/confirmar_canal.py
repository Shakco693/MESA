"""Confirmación del canal por instrumento: ¿sobrevive el indicio al protocolo entero?

QUÉ SE CONFIRMA
---------------
`research/don/frecuencia.py` dejó un INDICIO (grado C): US100Cash y ETHUSD aguantan un canal de 50 y
GOLD de 100 sin bajar del percentil 95, lo que daría ~139 operaciones al año frente a 93,2. BTCUSD no
aguanta nada por debajo de 200 y se queda como control.

Eso se midió con 100 carteras y eligiendo el mejor canal DESPUÉS de ver los datos. Aquí se le aplica
el listón del proyecto (research/familias/PROTOCOLO.md):

    1. ≥10 años y ≥100 operaciones
    2. R medio > 0 y t ≥ 2,0
    3. percentil ≥95 contra 400 carteras de entradas al azar en el mismo régimen
    4. Benjamini-Hochberg q=0,10 sobre TODAS las variantes probadas (las 20 celdas del barrido)
    5. walk-forward positivo por bloques
    6. meseta de parámetros: el canal elegido no puede ser un pico aislado

El punto 5 del protocolo original —«replicar sin reajustar»— es justo lo que esta propuesta NO hace:
ajusta el canal a cada instrumento. Eso ya tiene precedente aceptado ([ADR-0004]) pero allí se usó
para RESTRINGIR (dejar 200 donde 150 fallaba), no para acortar. Es la debilidad estructural de la
idea y la meseta es lo único que puede compensarla: si las celdas vecinas también valen, el canal no
está elegido a dedo.
"""
import sys, pathlib
import numpy as np, pandas as pd
from scipy import stats

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
from research.montecarlo.base import BROKER, carga, met, operaciones   # noqa: E402
from research.don.frecuencia import regimen                             # noqa: E402
from mesa import estrategia_don as don                                  # noqa: E402

CANDIDATO = {"XAUUSD": 100, "NAS100": 50, "ETHUSD": 50, "BTCUSD": 200}   # BTCUSD = control, sin cambio
ACTUAL = {"XAUUSD": 200, "NAS100": 150, "ETHUSD": 150, "BTCUSD": 200}
CARTERAS = 400
BLOQUE_ANIOS = 3


def corre(sy, canal, dd=None, p=None):
    b = BROKER[sy]
    dd = carga(sy) if dd is None else dd
    p = p or don.params_desplegados(b)
    reg = regimen(dd, p)
    lad = ((dd.close > dd.high.rolling(canal).max().shift()) & reg).to_numpy().astype(int)
    return operaciones(dd, lad), reg, dd


def percentil(dd, reg, o, rng, n=CARTERAS):
    pool = np.flatnonzero(reg)
    r_real = o.r.mean()
    az = np.empty(n)
    for k in range(n):
        x = np.zeros(len(dd), dtype=int)
        x[rng.choice(pool, size=min(len(o), len(pool)), replace=False)] = 1
        oa = operaciones(dd, x)
        az[k] = oa.r.mean() if len(oa) else 0.0
    return 100.0 * (r_real > az).mean(), float(az.mean())


def walk_forward(o):
    """R medio por bloques de 3 años naturales."""
    if o.empty:
        return []
    o = o.copy()
    o["anio"] = pd.to_datetime(o.t_ent).dt.year
    a0, a1 = int(o.anio.min()), int(o.anio.max())
    out = []
    for ini in range(a0, a1 + 1, BLOQUE_ANIOS):
        tr = o[(o.anio >= ini) & (o.anio < ini + BLOQUE_ANIOS)]
        if len(tr) >= 10:
            out.append((f"{ini}-{min(ini + BLOQUE_ANIOS - 1, a1)}", len(tr), float(tr.r.mean())))
    return out


if __name__ == "__main__":
    print(__doc__.split("El punto 5")[0])
    print("=" * 100)
    rng = np.random.default_rng(11)
    pvals, etiquetas = [], []

    for sy in ("XAUUSD", "NAS100", "ETHUSD", "BTCUSD"):
        b = BROKER[sy]
        cand, act = CANDIDATO[sy], ACTUAL[sy]
        control = " (control: no cambia)" if cand == act else ""
        print(f"\n{'=' * 100}\n{b}: canal {act} -> {cand}{control}")
        dd = carga(sy)
        p = don.params_desplegados(b)
        for etiqueta, canal in (("actual", act), ("candidato", cand)):
            if canal == act and etiqueta == "candidato":
                continue
            o, reg, _ = corre(sy, canal, dd, p)
            m = met(list(o.r))
            anios = (dd.index[-1] - dd.index[0]).days / 365.25
            pc, az = percentil(dd, reg, o, rng)
            pv = float(stats.t.sf(m["t"], df=max(1, m["n"] - 1))) if m["t"] > 0 else 1.0
            print(f"  {etiqueta:<10} canal {canal:>3} · n {m['n']:>4} · {m['n']/anios:>5.1f} ops/año · "
                  f"PF {m['pf']:.2f} · R {m['r']:+.3f} (azar {az:+.3f}) · t {m['t']:+.2f} · "
                  f"caída {m['dd']:.1f} R · percentil {pc:.1f} % · p {pv:.4f}")
            if etiqueta == "candidato":
                pvals.append(pv); etiquetas.append(f"{b} canal {canal}")
                wf = walk_forward(o)
                pos = sum(1 for _, _, r in wf if r > 0)
                print(f"             walk-forward: {pos} de {len(wf)} bloques positivos  "
                      + " · ".join(f"{k} {r:+.2f}" for k, _, r in wf))
                # meseta: celdas vecinas del canal elegido
                vec = [c for c in (cand - 20, cand - 10, cand, cand + 10, cand + 20) if c >= 20]
                res = []
                for c in vec:
                    oc, _, _ = corre(sy, c, dd, p)
                    mc = met(list(oc.r))
                    res.append((c, mc["r"], mc["t"]))
                buenas = sum(1 for _, r, t in res if r > 0 and t >= 2)
                print(f"             meseta: {buenas} de {len(res)} celdas con R>0 y t>=2  "
                      + " · ".join(f"{c}:t{t:+.2f}" for c, _, t in res))

    print("\n" + "=" * 100)
    print("BENJAMINI-HOCHBERG (q=0,10) sobre las 20 celdas del barrido de frecuencia + estas")
    total_pruebas = 20 + len(pvals)
    orden = np.argsort(pvals)
    print(f"  pruebas acumuladas: {total_pruebas} (20 del barrido 200/150/100/70/50 x 4 instrumentos)")
    for rango, i in enumerate(orden, start=1):
        umbral = 0.10 * rango / total_pruebas
        print(f"  {etiquetas[i]:<28} p {pvals[i]:.5f}  umbral BH (rango {rango}) {umbral:.5f}  "
              f"{'SOBREVIVE' if pvals[i] <= umbral else 'NO SOBREVIVE'}")
