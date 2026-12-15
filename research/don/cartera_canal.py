"""Caída de CARTERA de las configuraciones candidatas. Sin esto no se puede decidir.

Las caídas individuales no se suman: el despliegue ya mide que 108,8 R sueltas se quedan en 39,7 R
juntas. Y dos de los tres candidatos EMPEORAN su caída individual (ETHUSD 19,6 -> 43,0 R; GOLD
27,1 -> 43,7 R), así que hay que ver qué le hace eso al conjunto antes de tocar nada.

Se compara la curva de cartera ordenando TODAS las operaciones por fecha de salida, que es cuando el
R se realiza. Mismo riesgo por operación en todos los instrumentos, que es como opera la Mesa.
"""
import sys, pathlib
import numpy as np, pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent.parent))
from research.montecarlo.base import BROKER, carga, operaciones   # noqa: E402
from research.don.frecuencia import regimen                        # noqa: E402
from mesa import estrategia_don as don                             # noqa: E402

CONFIGS = {
    "actual (200/200/150/150)":        {"BTCUSD": 200, "XAUUSD": 200, "NAS100": 150, "ETHUSD": 150},
    "solo US100Cash a 50":             {"BTCUSD": 200, "XAUUSD": 200, "NAS100": 50,  "ETHUSD": 150},
    "US100Cash y ETHUSD a 50":         {"BTCUSD": 200, "XAUUSD": 200, "NAS100": 50,  "ETHUSD": 50},
    "los tres (GOLD 100 incluido)":    {"BTCUSD": 200, "XAUUSD": 100, "NAS100": 50,  "ETHUSD": 50},
}

CACHE = {}


def ops(sy, canal):
    if (sy, canal) in CACHE:
        return CACHE[(sy, canal)]
    if ("dd", sy) not in CACHE:          # un DataFrame no admite `or`: hay que preguntar por la clave
        CACHE[("dd", sy)] = carga(sy)
    dd = CACHE[("dd", sy)]
    p = don.params_desplegados(BROKER[sy])
    reg = regimen(dd, p)
    lad = ((dd.close > dd.high.rolling(canal).max().shift()) & reg).to_numpy().astype(int)
    o = operaciones(dd, lad)
    CACHE[(sy, canal)] = o
    return o


def cartera(cfg, desde="2016-12-29"):
    """Solo el tramo donde los CUATRO tienen historia, como hace el despliegue."""
    tr = []
    for sy, c in cfg.items():
        o = ops(sy, c).copy()
        o["sym"] = BROKER[sy]
        tr.append(o)
    t = pd.concat(tr)
    t = t[pd.to_datetime(t.t_sal) >= pd.Timestamp(desde)].sort_values("t_sal")
    r = t.r.to_numpy()
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:] - eq).max())
    anios = (pd.to_datetime(t.t_sal).iloc[-1] - pd.to_datetime(t.t_sal).iloc[0]).days / 365.25
    sd = r.std(ddof=1)
    return {"n": len(r), "ops_anio": len(r) / anios, "total": r.sum(), "r": r.mean(), "dd": dd,
            "t": r.mean() / sd * np.sqrt(len(r)), "r_por_caida": r.sum() / dd if dd > 0 else 0.0,
            "anios": anios}


if __name__ == "__main__":
    print(__doc__)
    print("=" * 104)
    print(f"  {'configuración':<30}{'n':>6}{'ops/año':>9}{'total R':>10}{'R medio':>10}"
          f"{'caída':>9}{'R/caída':>9}{'t':>8}")
    print("-" * 104)
    base = None
    for nombre, cfg in CONFIGS.items():
        m = cartera(cfg)
        if base is None:
            base = m
        print(f"  {nombre:<30}{m['n']:>6}{m['ops_anio']:>9.1f}{m['total']:>+10.1f}{m['r']:>+10.3f}"
              f"{m['dd']:>9.1f}{m['r_por_caida']:>9.2f}{m['t']:>+8.2f}")
    print("-" * 104)
    print(f"  Tramo común: {base['anios']:.1f} años desde 2016-12-29 (cuando los cuatro tienen historia)")
    print("\n  R/caída es lo que importa para el riesgo: cuánto rinde por cada unidad de caída máxima.")
