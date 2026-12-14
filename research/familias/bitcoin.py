"""Los cuatro huecos de Bitcoin: stop, piramide, volumen y canal de salida. Ver BITCOIN.md.

Cada variante se compara contra lo DESPLEGADO (DON canal 200, SL 1,5 ATR, trail 6 ATR) sobre la
misma serie y con el mismo ejecutor, para que la diferencia venga de la idea y no del arnes.

La metrica que decide es el R por unidad de CAIDA, no el total: ganar mas aguantando mas no es
mejorar. Y el percentil usa la implementacion de scripts/auditoria.py —tantas entradas al azar como
operaciones reales, dentro del regimen—, no una propia mas floja.

Uso: python -m research.familias.bitcoin
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "montecarlo"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except (AttributeError, ValueError):
    pass

from base import carga                                  # noqa: E402
from research.familias.motor import caida, t_stat       # noqa: E402

CANAL, SL_BASE, TRAIL_BASE, MAX_HOLD = 200, 1.5, 6.0, 120
PREVIAS_BTC = 15          # 13 variantes del 13-dic + 2 del regimen diario del 14-dic
T_MIN, PCT_MIN, Q_BH = 2.5, 95.0, 0.10
N_AZAR = 400


# ------------------------------------------------------------------ ejecutor con extras
def correr(d, sl_atr=SL_BASE, trail=TRAIL_BASE, max_hold=MAX_HOLD, canal=CANAL,
           piramide=None, vol_min=None, canal_salida=None):
    """DON con los cuatro extras opcionales. Con todo a None reproduce lo desplegado.

    `piramide`: (R al que se añade, cuántas unidades extra como máximo). La unidad extra entra al
        precio de ese momento y comparte el mismo stop, así que el riesgo total nunca pasa de 1 R
        por unidad: si el stop salta, la segunda unidad pierde menos que la primera.
    `vol_min`: la ruptura solo cuenta si el volumen de ticks supera este múltiplo de su mediana.
    `canal_salida`: se sale al romper el mínimo de estas velas, en vez de por trailing de ATR.
    """
    o, h, l, c = (d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy())
    atr, sp, idx = d.atr.to_numpy(), d.spread.to_numpy(), d.index
    alto = d.high.rolling(canal).max().shift().to_numpy()
    ema = d.ema200.to_numpy()
    señal = (c > alto) & (c > ema)
    if vol_min is not None:
        v = d["tick_volume"].to_numpy(float) if "tick_volume" in d else None
        if v is None:
            raise RuntimeError("la serie no trae tick_volume")
        med = pd.Series(v).rolling(500).median().to_numpy()
        señal = señal & (v > vol_min * med)
    suelo_sal = d.low.rolling(canal_salida).min().shift().to_numpy() if canal_salida else None

    n = len(d)
    out, i = [], 1
    while i < n - 1:
        if not señal[i - 1] or not np.isfinite(atr[i - 1]) or atr[i - 1] <= 0:
            i += 1
            continue
        a0 = atr[i - 1]
        rpx = sl_atr * a0
        if rpx <= 0:
            i += 1
            continue
        ent = o[i]
        stop = ent - rpx
        pico = ent
        unidades = [ent]                 # precios de entrada de cada unidad
        extra_max = piramide[1] if piramide else 0
        umbral = piramide[0] * rpx if piramide else None
        res, j = None, i
        for j in range(i, min(i + max_hold, n)):
            if l[j] <= stop:
                res = sum((stop - e) for e in unidades) / (rpx * len(unidades))
                break
            if canal_salida is not None and np.isfinite(suelo_sal[j]) and l[j] <= suelo_sal[j]:
                px = min(o[j], suelo_sal[j])
                res = sum((px - e) for e in unidades) / (rpx * len(unidades))
                break
            pico = max(pico, h[j])
            if canal_salida is None:
                stop = max(stop, pico - trail * a0)
            if umbral is not None and len(unidades) <= extra_max and h[j] >= ent + umbral * len(unidades):
                unidades.append(ent + umbral * len(unidades))     # añade al precio del disparo
        if res is None:
            res = sum((c[j] - e) for e in unidades) / (rpx * len(unidades))
        out.append(dict(t_ent=idx[i], t_sal=idx[j], r=res - sp[i] / rpx, unidades=len(unidades)))
        i = j + 1
    return pd.DataFrame(out)


def met(t: pd.DataFrame, anios: float) -> dict:
    if not len(t):
        return {"n": 0}
    r = t.sort_values("t_sal").r.to_numpy()
    g, p = r[r > 0].sum(), -r[r < 0].sum()
    dd = caida(r)
    return {"n": len(r), "pf": g / p if p else 99.0, "acierto": float(np.mean(r > 0) * 100),
            "r_medio": float(r.mean()), "total": float(r.sum()), "caida": dd,
            "r_por_caida": r.sum() / max(dd, 1e-9), "t": t_stat(r),
            "ops_anio": len(r) / anios}


def wf(t):
    t = t.sort_values("t_sal")
    p = n = 0
    for ini in range(2013, 2027, 3):
        g = t[(t.t_sal.dt.year >= ini) & (t.t_sal.dt.year < ini + 3)]
        if len(g):
            n += 1
            p += g.r.sum() > 0
    return p, n


VARIANTES = [
    ("base: SL 1,5 trail 6", dict()),
    ("B1 SL 1,0 ATR", dict(sl_atr=1.0)),
    ("B1 SL 2,0 ATR", dict(sl_atr=2.0)),
    ("B1 SL 2,5 ATR", dict(sl_atr=2.5)),
    ("B1 SL 3,0 ATR", dict(sl_atr=3.0)),
    ("B2 pirámide +2R x1", dict(piramide=(2.0, 1))),
    ("B2 pirámide +2R x2", dict(piramide=(2.0, 2))),
    ("B2 pirámide +3R x2", dict(piramide=(3.0, 2))),
    ("B3 volumen > 1,0x", dict(vol_min=1.0)),
    ("B3 volumen > 1,5x", dict(vol_min=1.5)),
    ("B4 salida canal 50", dict(canal_salida=50)),
    ("B4 salida canal 100", dict(canal_salida=100)),
    ("B4 salida canal 20", dict(canal_salida=20)),
]


def main() -> int:
    d = carga("BTCUSD")
    anios = (d.index[-1] - d.index[0]).days / 365.25
    tiene_vol = "tick_volume" in d
    print("=" * 118)
    print(f"BITCOIN - los cuatro huecos.  {anios:.1f} años, {len(d):,} velas H1"
          f"{'' if tiene_vol else '   (SIN volumen: B3 se omite)'}")
    print(f"Benjamini-Hochberg contará las de aquí + {PREVIAS_BTC} previas sobre Bitcoin")
    print("=" * 118 + "\n")
    print(f"{'variante':24} {'n':>5} {'PF':>6} {'acierto':>8} {'R medio':>9} {'total':>9} "
          f"{'caída':>8} {'R/caída':>9} {'t':>7} {'wf':>5}")
    filas, base_rc = [], None
    for et, kw in VARIANTES:
        if kw.get("vol_min") is not None and not tiene_vol:
            print(f"{et:24} sin datos de volumen en la serie de investigación")
            continue
        try:
            t = correr(d, **kw)
        except Exception as e:
            print(f"{et:24} error: {type(e).__name__}: {str(e)[:50]}")
            continue
        m = met(t, anios)
        if not m.get("n"):
            print(f"{et:24} sin operaciones")
            continue
        p, nb = wf(t)
        if base_rc is None:
            base_rc = m["r_por_caida"]
        marca = "" if et.startswith("base") else f"  {(m['r_por_caida']/base_rc-1)*100:+5.1f} %"
        print(f"{et:24} {m['n']:>5} {m['pf']:>6.2f} {m['acierto']:>7.1f}% {m['r_medio']:>+9.3f} "
              f"{m['total']:>+8.1f}R {m['caida']:>7.1f}R {m['r_por_caida']:>9.2f} {m['t']:>+7.2f} "
              f"{p}/{nb}{marca}")
        filas.append({"variante": et, "wf_pos": p, "wf_tot": nb, **m})
    r = pd.DataFrame(filas)
    r.to_csv(ROOT / "research" / "familias" / "bitcoin_pasada1.csv", index=False)
    print("\n" + "=" * 118)
    print("LAS QUE MEJORAN EL R POR UNIDAD DE CAÍDA  (ganar más aguantando más no es mejorar)")
    print("=" * 118)
    mejores = r[(r.r_por_caida > base_rc) & (r.t >= T_MIN) & (r.n >= 150)].sort_values(
        "r_por_caida", ascending=False)
    if not len(mejores):
        print(f"  Ninguna supera el {base_rc:.2f} de lo desplegado con t ≥ {T_MIN} y n ≥ 150.")
    for x in mejores.itertuples():
        print(f"  {x.variante:24} R/caída {x.r_por_caida:>6.2f} (+{(x.r_por_caida/base_rc-1)*100:.1f} %) "
              f"t={x.t:+.2f} wf={x.wf_pos}/{x.wf_tot}")
    print(f"\n  tabla completa en research/familias/bitcoin_pasada1.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
