"""¿Replica «solo recortar» fuera de lo que se usó para elegirla? MESA_VELAS_EXTRA=<carpeta con US500Cash_H1.parquet>."""
import os
from comun import *
rng = np.random.default_rng(11)
_s = lab.senales
def sen(d, s, f):
    if f == "DON" and s in ("US500Cash", "EURUSD"): return _s(d, "ETHUSD", "DON")   # canal 150 + EMA200, como US100Cash y ETHUSD
    return _s(d, "BTCUSD" if s == "ETHUSD" and f != "DON" else s, f)
lab.senales = sen
lab.SW["US500Cash"] = lab.SW["US100Cash"]; lab.SW["EURUSD"] = (.0000728/1.0827, -.0000129/1.0827, 2)
tmp = lab.B
def datos(s):
    if s == "US500Cash": lab.B = os.environ["MESA_VELAS_EXTRA"].rstrip("/") + "/"
    try:
        if s != "EURUSD": return carga_h1(s)
        lee = pd.read_parquet
        def eur(f):
            x = lee(f).reset_index(drop=True); x["server_epoch"] = x.time; x["spread"] = x.spread * 1e-5 / .01
            x["time_utc"] = pd.to_datetime(x.time, unit="s").dt.tz_localize("Europe/Athens", ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert("UTC").ffill(); return x
        pd.read_parquet = eur
        try: return carga_h1(s)
        finally: pd.read_parquet = lee
    finally: lab.B = tmp
def peso(x, t):
    v = gs.exponential_volatility(x, .94); q = ayer((v.rolling(252, min_periods=126).median() / v).clip(.5, 1.), t); return np.where(np.isnan(q), 1., q)
def informe(tit, casos):
    T = []
    for f, s in casos:
        d = datos(s); o = Pata(d, f, s).corre(); o["w"] = peso(diario(d), o.ent); T.append(o); a, b = o.r[o.w >= .999], o.r[o.w < .999]
        print(f"   {f} {s:10} desde {o.ent.min():%Y-%m} calma {a.mean():+.3f} (n {len(a)}) agitado {b.mean():+.3f} (n {len(b)}) | R {o.r.sum():+.0f} → {(o.r*o.w).sum():+.0f}")
    o = pd.concat(T).reset_index(drop=True); ag = (o.w < .999).astype(float); X = np.c_[np.ones(len(o)), 1 - ag]; r = o.r.to_numpy()
    b = np.linalg.solve(X.T @ X, X.T @ r); u = r - X @ b; g = o.ent.dt.to_period("W").astype(str); M = pd.DataFrame(X * u[:, None]).groupby(g.to_numpy()).sum().to_numpy(); I = np.linalg.inv(X.T @ X); se = np.sqrt((I @ M.T @ M @ I)[1, 1])
    m0, m1 = mide(o.r, o.sal), mide(o.r * o.w, o.sal); dia = o.sal.dt.normalize(); d0 = pd.date_range(dia.min(), dia.max()); q = pd.DataFrame(dict(a=o.r, b=o.r * o.w)).groupby(dia).sum().reindex(d0, fill_value=0.)
    bl = [v.to_numpy() for _, v in q.groupby(q.index.to_period("Q"))]; sh = lambda v: v.mean() / v.std() * 365.25 ** .5; z = []
    for _ in range(4000):
        v = np.concatenate([bl[i] for i in rng.integers(0, len(bl), len(bl))]); z.append(sh(v[:, 1]) - sh(v[:, 0]))
    print(f"{tit}: calma − agitado {b[1]:+.3f} R, t {b[1]/se:+.2f} | Sharpe {m0[0]:.2f} → {m1[0]:.2f}, R/caída {m0[1]:.1f} → {m1[1]:.1f} | bootstrap dSharpe 90 % [{np.quantile(z,.05):+.3f}, {np.quantile(z,.95):+.3f}] P(≤0) {np.mean(np.array(z)<=0):.3f}\n")
informe("ACTIVAS (donde se eligió)", PATAS)
informe("RÉPLICA (no usadas para elegir)", [("MOM", "GOLD"), ("MOM", "ETHUSD"), ("SQZ", "BTCUSD"), ("SQZ", "ETHUSD"), ("DON", "US500Cash"), ("DON", "EURUSD")])
