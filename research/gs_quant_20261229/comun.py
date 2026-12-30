"""Cartera activa de la Mesa en H1 e indicadores de gs-quant. MESA_VELAS=<carpeta con SIMBOLO_H1.parquet de XM>."""
import pathlib, sys, warnings
warnings.filterwarnings("ignore")
AQUI = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "revision_20261229"))
import numpy as np, pandas as pd
import banco as lab
import gs_quant.timeseries as gs
from gs_quant.timeseries import Window

lab.SW["ETHUSD"] = (.5295/1447.25, .353/1447.25, -1)          # data/specs_instrumentos.json
PATAS = [("DON", "BTCUSD"), ("DON", "ETHUSD"), ("DON", "GOLD"), ("DON", "US100Cash"), ("ORB", "GOLD"), ("MOM", "BTCUSD")]
_senales = lab.senales


def _sen(d, s, f):
    if f == "ORB":
        return _senales(d.assign(time_utc=d.srv), s, "ORB")   # hora de servidor (ADR-0025)
    if f == "DON":
        x = d.assign(sp0=0.)                                  # sin filtro de spread (ADR-0026)
        if s != "ETHUSD":
            return _senales(x, s, "DON")
        c = d.close; reg = c > c.ewm(span=200, adjust=False).mean(); Z = pd.Series(False, d.index)
        return (c > d.high.rolling(150).max().shift()) & reg, Z, reg, Z, d.atr, dict(m=1.5, tp=8., tr=6., be=0., bb=0., mh=120)
    return _senales(d, s, f)


lab.senales = _sen
_carga = lab.carga


def desde_h1(srv):
    """Primer instante con H1 de verdad: XM rellena los años viejos con UNA vela por día dentro del archivo H1."""
    mes = srv.dt.to_period("M"); n = mes.value_counts().sort_index(); malos = n[n < 300]
    malos = malos[malos.index < n.index[-1]]                      # el mes en curso puede ir a medias
    return srv.iloc[0] if malos.empty else (malos.index[-1] + 1).to_timestamp()


def carga_h1(s):
    d = _carga(s); d = d[d.srv >= desde_h1(d.srv)].reset_index(drop=True); d["noches"] -= d.noches.iloc[0]
    return d


class Pata:
    """Señales de una familia en un activo. `corre(quita)` repite la simulación sin las señales marcadas."""

    def __init__(self, d, fam, sym):
        self.d, self.fam, self.sym, self.n = d, fam, sym, len(d)
        sl, ss, _, _, self.T = lab.prepara(d, sym, fam)
        e = np.r_[sl, ss]; la = np.r_[np.ones(len(sl), np.int64), -np.ones(len(ss), np.int64)]
        k = (e >= 400) & (e < self.n - 1); e, la = e[k], la[k]; z = np.argsort(e, kind="stable")
        self.e, self.la = e[z], la[z]; self.t = d.srv.to_numpy()

    def corre(self, quita=None):
        e, la = (self.e, self.la) if quita is None else (self.e[~quita], self.la[~quita])
        r, ix = lab.cartera(e, la, *self.T); e, la = e[ix], la[ix]
        x = np.where(la > 0, self.T[1][e], self.T[3][e])
        return pd.DataFrame(dict(r=r, ent=self.t[e], sal=self.t[x], la=la, sym=self.sym, fam=self.fam))


def carga():
    dd = {s: carga_h1(s) for s in {s for _, s in PATAS}}
    return dd, {p: Pata(dd[p[1]], *p) for p in PATAS}


def diario(d):
    x = d.groupby(d.srv.dt.normalize()).close.last(); x.index = pd.DatetimeIndex(x.index); return x


def ayer(serie, t):
    """Valor del último día CERRADO antes de cada instante t (nunca el del propio día)."""
    dias = pd.DatetimeIndex(t).normalize(); j = serie.index.searchsorted(dias) - 1
    v = serie.to_numpy(float); return np.where(j >= 0, v[np.maximum(j, 0)], np.nan)


def mide(r, sal, desde=None, hasta=None):
    q = pd.Series(np.asarray(r, float), pd.DatetimeIndex(sal).normalize())
    a, b = pd.Timestamp(desde or q.index.min()), pd.Timestamp(hasta or q.index.max())
    q = q[(q.index >= a) & (q.index <= b)].groupby(level=0).sum().reindex(pd.date_range(a, b), fill_value=0.)
    e = q.cumsum(); dd = (e.cummax().clip(lower=0) - e).max()
    return q.mean() / q.std() * 365.25 ** .5, q.sum() / dd, q.sum(), dd
