"""La barrida de liquidez CON filtro de régimen. La última pista de BRAIN.

De donde sale. `brain.db::learning_patterns` registra que el setup LIQUIDITY_SWEEP en regimen
TRENDING acierta el 71-75 % y gana dinero en 54 operaciones en vivo. Ese es el patron BL de la
familia PA, que esta Mesa midio en PF 0,71 sobre 5.221 operaciones y apago el 13-dic.

La diferencia es el filtro: PA disparaba BL en cualquier regimen. El cerebro solo lo cuenta como
ganador cuando el mercado esta en TENDENCIA. Es la misma estructura que arreglo el Oro esta semana
—la idea era buena y le faltaba saber CUANDO—, y por eso merece medirse en serio.

Dos cosas se corrigen respecto a PA, y hay que tenerlas presentes al comparar:

  1. EL FILTRO DE REGIMEN, que es la hipotesis.
  2. LA ENTRADA A TIEMPO. PA entraba 1,19 ATR tarde de mediana porque esperaba hasta tres velas M5
     de confirmacion (ADR-0018). Aqui se entra en la apertura de la vela siguiente al patron. Si
     esto saliera bien, habria que separar cuanto aporta cada cosa.

Uso: python -m research.familias.barrida
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except (AttributeError, ValueError):
    pass

DB = "C:/Users/Shaken/Documents/Miniverso/BRAIN/quant_lab/market.db"
PUNTO = {"BTCUSD": 0.01, "ETHUSD": 0.01, "XAUUSD": 0.01, "NAS100": 0.01}
NOMBRE = {"XAUUSD": "GOLD", "NAS100": "US100Cash"}
N_AZAR = 400


def carga_m15(sym: str) -> pd.DataFrame:
    c = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
    d = pd.read_sql("select ts,open,high,low,close,spread from bars where symbol=? and tf='M15' order by ts",
                    c, params=(sym,))
    c.close()
    if d.empty:
        return d
    d["time"] = pd.to_datetime(d.ts, unit="s" if d.ts.iloc[0] < 1e11 else "ms")
    d = d.set_index("time").drop(columns=["ts"])
    d["spread"] = d["spread"].fillna(d["spread"].median()) * PUNTO[sym]
    h, l, c_ = d.high, d.low, d.close
    tr = pd.concat([h - l, (h - c_.shift()).abs(), (l - c_.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(14).mean()
    return d.dropna(subset=["atr"])


def eficiencia(c: pd.Series, n: int) -> pd.Series:
    """Razon de Kaufman. Alta = el mercado va a algun sitio; baja = va y viene."""
    avance = (c - c.shift(n)).abs()
    camino = c.diff().abs().rolling(n).sum()
    return (avance / camino).replace([np.inf, -np.inf], np.nan)


def barrida(d: pd.DataFrame, n_canal=20, ef_min=None, n_ef=50) -> np.ndarray:
    """BL: barre el extremo de `n_canal` velas y CIERRA de vuelta dentro, en la mitad contraria.

    Es la definicion de mesa/estrategia_pa.py, sin el filtro de tendencia direccional de PA y con
    el de REGIMEN del cerebro: `ef_min` exige que la razon de eficiencia llegue a ese valor.
    """
    alto = d.high.rolling(n_canal).max().shift()
    bajo = d.low.rolling(n_canal).min().shift()
    rango = d.high - d.low
    # barre el maximo y cierra en la mitad INFERIOR de su propia vela -> venta
    vende = (d.high > alto) & (d.close < alto) & (d.close <= d.high - 0.5 * rango)
    # barre el minimo y cierra en la mitad SUPERIOR -> compra
    compra = (d.low < bajo) & (d.close > bajo) & (d.close >= d.low + 0.5 * rango)
    if ef_min is not None:
        vale = (eficiencia(d.close, n_ef) >= ef_min).fillna(False)
        vende, compra = vende & vale, compra & vale
    return np.where(compra, 1, np.where(vende, -1, 0)).astype(int)


def ejecutar(d, lados, sl_atr=1.0, tp_r=1.5, max_hold=32, spread_x=1.0):
    """Entra en la APERTURA de la vela siguiente. Cierra en objetivo, stop o `max_hold` velas."""
    o, h, l, c = (d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy())
    atr, sp, idx = d.atr.to_numpy(), d.spread.to_numpy() * spread_x, d.index
    n = len(d)
    out, i = [], 1
    while i < n - 1:
        lado = int(lados[i - 1])
        if lado == 0 or not np.isfinite(atr[i - 1]) or atr[i - 1] <= 0:
            i += 1
            continue
        rpx = sl_atr * atr[i - 1]
        if rpx <= 0:
            i += 1
            continue
        ent = o[i]
        stop, obj = ent - lado * rpx, ent + lado * tp_r * rpx
        res, j = None, i
        for j in range(i, min(i + max_hold, n)):
            toca_stop = (l[j] <= stop) if lado > 0 else (h[j] >= stop)
            toca_obj = (h[j] >= obj) if lado > 0 else (l[j] <= obj)
            if toca_stop:                 # si en la misma vela tocan los dos, se asume lo malo
                res = -1.0
                break
            if toca_obj:
                res = tp_r
                break
        if res is None:
            res = (c[j] - ent) * lado / rpx
        out.append(dict(t_ent=idx[i], t_sal=idx[j], lado=lado, r=res - sp[i] / rpx))
        i = j + 1
    return pd.DataFrame(out)


def met(t, anios):
    if not len(t):
        return None
    r = t.sort_values("t_sal").r.to_numpy()
    g, p = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())
    tt = r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 1 and r.std(ddof=1) else 0.0
    return {"n": len(r), "acierto": float(np.mean(r > 0) * 100), "pf": g / p if p else 99.0,
            "r_medio": float(r.mean()), "total": float(r.sum()), "caida": dd, "t": float(tt),
            "ops_anio": len(r) / anios}


VARIANTES = [("sin filtro (como PA)", None), ("eficiencia >= 0,20", 0.20),
             ("eficiencia >= 0,30", 0.30), ("eficiencia >= 0,40", 0.40),
             ("eficiencia >= 0,50", 0.50)]


def main() -> int:
    print("=" * 112)
    print("LA BARRIDA DE LIQUIDEZ CON FILTRO DE RÉGIMEN  ·  M15  ·  objetivo 1,5 R, stop 1,0 ATR")
    print("=" * 112)
    print("El cerebro dice que acierta el 71-75 % en régimen TRENDING sobre 54 operaciones en vivo.")
    print("Aquí se mide sobre todo el histórico, con el spread real descontado.\n")
    filas = []
    for sym in ("BTCUSD", "ETHUSD", "XAUUSD", "NAS100"):
        d = carga_m15(sym)
        if d.empty or len(d) < 5000:
            print(f"{NOMBRE.get(sym, sym)}: sin M15 suficiente ({len(d)} velas)")
            continue
        anios = (d.index[-1] - d.index[0]).days / 365.25
        print(f"\n{NOMBRE.get(sym, sym)}  ({anios:.1f} años · {len(d):,} velas M15)")
        print(f"  {'variante':22} {'n':>6} {'ops/año':>8} {'acierto':>8} {'PF':>6} {'R medio':>9} "
              f"{'total':>9} {'t':>7}")
        for et, ef in VARIANTES:
            m = met(ejecutar(d, barrida(d, 20, ef)), anios)
            if not m:
                continue
            marca = "  <<<" if m["acierto"] >= 55 and m["t"] >= 2.5 and m["n"] >= 300 else ""
            print(f"  {et:22} {m['n']:>6} {m['ops_anio']:>8.0f} {m['acierto']:>7.1f}% {m['pf']:>6.2f} "
                  f"{m['r_medio']:>+9.3f} {m['total']:>+8.1f}R {m['t']:>+7.2f}{marca}")
            filas.append({"sym": NOMBRE.get(sym, sym), "variante": et, "ef": ef, **m})
    r = pd.DataFrame(filas)
    r.to_csv(ROOT / "research" / "familias" / "barrida_pasada1.csv", index=False)

    print("\n" + "=" * 112)
    print("¿EL FILTRO DE RÉGIMEN ARREGLA LA BARRIDA?")
    print("=" * 112)
    if not len(r):
        print("  sin datos")
        return 0
    base = r[r.ef.isna()]
    con = r[r.ef.notna()]
    print(f"  sin filtro:  R medio {base.r_medio.mean():+.3f} · acierto {base.acierto.mean():.1f} % "
          f"· {(base.r_medio > 0).sum()} de {len(base)} instrumentos en positivo")
    print(f"  con filtro:  R medio {con.r_medio.mean():+.3f} · acierto {con.acierto.mean():.1f} % "
          f"· {(con.r_medio > 0).sum()} de {len(con)} combinaciones en positivo")
    ok = r[(r.r_medio > 0) & (r.t >= 2.5) & (r.n >= 300)]
    print(f"\n  Pasan n>=300, R medio>0 y t>=2,5: {len(ok)}")
    for x in ok.sort_values("t", ascending=False).itertuples():
        print(f"    {x.sym:10} {x.variante:22} acierto {x.acierto:>5.1f} % · t {x.t:+.2f} · "
              f"total {x.total:+.1f}R")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
