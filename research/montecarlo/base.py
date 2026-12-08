"""Banco de pruebas comun: carga de BRAIN, senales DON y simulador con trailing.
Lo usan los estudios de Monte Carlo, cartera y temporalidades."""
import sqlite3
import numpy as np, pandas as pd

DB = "C:/Users/Shaken/Documents/Miniverso/BRAIN/quant_lab/market.db"
PUNTO = {"BTCUSD":0.01,"XAUUSD":0.01,"NAS100":0.01,"SILVER":0.001,"US500":0.01,"ETHUSD":0.01,"EURUSD":0.00001}
# como se llaman en el broker (lo que opera la Mesa)
BROKER = {"BTCUSD":"BTCUSD","XAUUSD":"GOLD","NAS100":"US100Cash","ETHUSD":"ETHUSD"}


def met(rs):
    if not rs:
        return dict(n=0, pf=0, r=0, total=0, dd=0, t=0, win=0, racha=0)
    a = np.array(rs, dtype=float)
    g, p = a[a > 0].sum(), -a[a < 0].sum()
    eq = np.cumsum(a)
    dd = float((np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:] - eq).max())
    sd = a.std(ddof=1) if len(a) > 1 else 0.0
    r = mx = 0
    for x in a:
        r = r + 1 if x < 0 else 0
        mx = max(mx, r)
    return dict(n=len(a), pf=float(g/p) if p > 0 else float("inf"), r=float(a.mean()),
                total=float(a.sum()), dd=dd, t=float(a.mean()/sd*np.sqrt(len(a))) if sd > 0 else 0.0,
                win=float((a > 0).mean()*100), racha=mx)


def carga(sym, tf="H1"):
    c = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
    d = pd.read_sql("select ts,open,high,low,close,spread from bars where symbol=? and tf=? order by ts",
                    c, params=(sym, tf)); c.close()
    if d.empty:
        return d
    d["time"] = pd.to_datetime(d.ts, unit="s" if d.ts.iloc[0] < 1e11 else "ms")
    d = d.set_index("time").drop(columns=["ts"])
    d["spread"] = d["spread"].fillna(d["spread"].median()) * PUNTO[sym]
    h, l, cl = d.high, d.low, d.close
    tr = pd.concat([h-l, (h-cl.shift()).abs(), (l-cl.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(14).mean()
    d["ema200"] = cl.ewm(span=200, adjust=False).mean()
    return d.dropna()


def senal(d, n_don=200):
    """DON: cierre sobre el máximo de n_don velas Y sobre la EMA200. Solo compras."""
    return ((d.close > d.high.rolling(n_don).max().shift()) & (d.close > d.ema200)).to_numpy().astype(int)


def operaciones(d, lados, sl_atr=1.5, trail=6.0, max_hold=120):
    """Devuelve una fila por operación con su fecha, para poder montar la curva de cartera."""
    o, h, l, c = (d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy())
    atr, sp, idx = d.atr.to_numpy(), d.spread.to_numpy(), d.index
    n = len(d); out = []; i = 1
    while i < n - 1:
        if lados[i-1] <= 0 or atr[i-1] <= 0:
            i += 1; continue
        ent = o[i]; a0 = atr[i-1]; rpx = sl_atr * a0
        if rpx <= 0:
            i += 1; continue
        stop = ent - rpx; pico = ent; res = None; j = i
        for j in range(i, min(i + max_hold, n)):
            if l[j] <= stop:
                res = (stop - ent) / rpx; break
            pico = max(pico, h[j]); stop = max(stop, pico - trail * a0)
        if res is None:
            res = (c[j] - ent) / rpx
        out.append(dict(t_ent=idx[i], t_sal=idx[j], r=res - sp[i]/rpx))
        i = j + 1
    return pd.DataFrame(out)
