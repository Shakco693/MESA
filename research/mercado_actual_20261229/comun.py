"""Familias H1 en la ventana actual. MESA_VELAS=<carpeta con SIMBOLO_H1.parquet de XM>. Necesita pandas numba pyarrow."""
import pathlib, sys, warnings
warnings.filterwarnings("ignore")
AQUI = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI.parents[1]), str(AQUI.parent / "revision_20261229")]
import numpy as np, pandas as pd
import banco as lab

lab.SW["ETHUSD"] = (.5295/1447.25, .353/1447.25, -1)
DESDE, CORTE, HASTA = pd.Timestamp("2024-01-01"), pd.Timestamp("2026-01-01"), pd.Timestamp("2026-12-30")
_senales = lab.senales
_NO = lambda d: pd.Series(False, d.index)


def sen(d, s, f):
    c, h, l = d.close, d.high, d.low
    if f == "ORB": return _senales(d.assign(time_utc=d.srv), s, "ORB")            # hora de servidor (ADR-0025)
    if f in ("DON", "DON_CORTO"):                                                 # sin filtro de spread (ADR-0026)
        p = dict(m=1.5, tp=8., tr=6., be=0., bb=0., mh=120); n = 200 if s in ("BTCUSD", "GOLD") else 150
        if s == "GOLD":
            g = c.groupby(d.srv.dt.normalize()).last(); e = g.ewm(span=200, adjust=False).mean(); q = np.sign(g - e).shift(); reg = d.srv.dt.normalize().map(q)
        else: reg = np.sign(c - c.ewm(span=200, adjust=False).mean())
        if f == "DON": return (c > h.rolling(n).max().shift()) & (reg > 0), _NO(d), reg > 0, _NO(d), d.atr, p
        return _NO(d), (c < l.rolling(n).min().shift()) & (reg < 0), _NO(d), reg < 0, d.atr, p
    if f.startswith("DIA"):                                                       # la señal del día D se ve al cerrar la 1ª vela de D+1
        n = int(f[3:]); dia = d.srv.dt.normalize(); g = d.groupby(dia).agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
        e = np.sign(g.close.ewm(span=20, adjust=False).mean() - g.close.ewm(span=50, adjust=False).mean())
        x = pd.Series(np.where((e > 0) & (g.close > g.high.rolling(n).max().shift()), 1, np.where((e < 0) & (g.close < g.low.rolling(n).min().shift()), -1, 0)), g.index)
        pri = dia != dia.shift(); v = dia.map(x.shift()).fillna(0); r = dia.map(e.shift()).fillna(0)
        return pri & (v > 0), pri & (v < 0), pri & (r > 0), pri & (r < 0), d.atr, dict(m=1.5, tp=8., tr=6., be=0., bb=0., mh=120)
    if f == "MOM" and s == "ETHUSD":                                              # en vivo opera los dos lados
        return _senales(d, "BTCUSD", "MOM")
    return _senales(d, s, f)


lab.senales = sen


def corre(d, f, s, extra=None, desde=DESDE):
    """Operaciones que ENTRAN en la ventana. Devuelve tabla y lo necesario para el azar."""
    n = len(d); i0 = int(d.srv.searchsorted(desde)); sl, ss, rl, rs, T = lab.prepara(d, s, f, extra=extra); r, e, la = lab.corre(sl, ss, T, i0, n)
    x = np.where(la > 0, T[1][e], T[3][e]); t = d.srv.to_numpy()
    return pd.DataFrame(dict(r=r, ent=t[e], sal=t[x], la=la, fam=f, sym=s)), (rl, rs, T, i0, n)


def linea(o):
    if not len(o): return "n 0"
    m = lab.met(o.r.to_numpy()); a, b = o.r[o.ent < CORTE].sum(), o.r[o.ent >= CORTE].sum()
    return f"n {m['n']:4} acierto {100*(o.r>0).mean():4.0f}% PF {float(m.get('PF', 0)):4.2f} R {o.r.sum():+7.1f} t {float(m.get('t', 0)):+5.2f} caída {float(m.get('DD', 0)):5.1f} | 2024-25 {a:+6.1f}  2026 {b:+6.1f}"


def sharpe(r, sal, a, b):
    q = pd.Series(np.asarray(r, float), pd.DatetimeIndex(sal).normalize()); q = q[(q.index >= a) & (q.index < b)].groupby(level=0).sum().reindex(pd.date_range(a, b, inclusive="left"), fill_value=0.)
    e = q.cumsum(); dd = (e.cummax().clip(lower=0) - e).max(); return q.mean() / q.std() * 365.25 ** .5, q.sum(), dd
