"""Segunda ronda: solo A (tamaño por volatilidad), la única que rozó el listón. Meseta, patas, años, bootstrap y referencias tontas."""
from comun import *
rng = np.random.default_rng(7)
dd, P = carga(); D = {s: diario(d) for s, d in dd.items()}
base = pd.concat([p.corre() for p in P.values()]).sort_values(["ent", "fam", "sym"]).reset_index(drop=True)
grupos = {p: np.flatnonzero((base.fam == p[0]) & (base.sym == p[1])) for p in P}


def peso(beta=.94, ref=252, lo=.5, hi=1.5, solo=None):
    w = np.ones(len(base))
    for s, x in D.items():
        v = gs.exponential_volatility(x, beta); v = (v.rolling(ref, min_periods=ref // 2).median() / v).clip(lo, hi)
        k = ((base.sym == s) & (True if solo is None else base.fam == solo)).to_numpy(); q = ayer(v, base.ent[k]); w[k] = np.where(np.isnan(q), 1., q)
    return w


def pct(w, N=400):
    o = mide(base.r * w, base.sal); z = []
    for _ in range(N):
        v = w.copy()
        for k in grupos.values(): v[k] = np.roll(w[k], rng.integers(1, len(k)))
        z.append(mide(base.r * v, base.sal)[:2])
    z = np.array(z); return 100 * (z[:, 0] < o[0]).mean(), 100 * (z[:, 1] < o[1]).mean()


C = [(None, None), (None, "2020-12-31"), ("2021-01-01", None)]
ref = [mide(base.r, base.sal, *c) for c in C]
print("MESETA            dSharpe  1ª mitad  2ª mitad | dR/caída 1ª  2ª   total | percentil Sharpe / R/caída")
for et, kw in [("0,94 252 0,5-1,5 *", {}), ("0,90", dict(beta=.90)), ("0,97", dict(beta=.97)), ("ref 126", dict(ref=126)), ("ref 504", dict(ref=504)), ("0,67-1,33", dict(lo=.67, hi=1.33)), ("0,33-2", dict(lo=.33, hi=2)), ("solo recortar", dict(hi=1.)), ("solo aumentar", dict(lo=1.))]:
    w = peso(**kw); m = [mide(base.r * w, base.sal, *c) for c in C]; p = pct(w, 200)
    print(f"{et:18}{m[0][0]-ref[0][0]:+.3f}   {m[1][0]-ref[1][0]:+.3f}    {m[2][0]-ref[2][0]:+.3f}   | {m[1][1]-ref[1][1]:+.2f} {m[2][1]-ref[2][1]:+.2f} {m[0][1]-ref[0][1]:+.2f} | {p[0]:.0f} / {p[1]:.0f}")
w = peso()
print("\nPOR PATA   R medio con peso≥1 y <1, y dSharpe si solo se aplica ahí")
for p, k in grupos.items():
    v = np.ones(len(base)); v[k] = w[k]; r = base.r.to_numpy()[k]; a, b = r[w[k] >= 1], r[w[k] < 1]; t = (a.mean() - b.mean()) / np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    print(f"{p[0]} {p[1]:10} calma {a.mean():+.3f} (n {len(a)}) agitado {b.mean():+.3f} (n {len(b)}) t dif {t:+.2f} | dSharpe {mide(base.r*v, base.sal)[0]-ref[0][0]:+.3f}")
print("\nAÑO A AÑO dSharpe:", {y: round(mide(base.r * w, base.sal, f"{y}-01-01", f"{y}-12-31")[0] - mide(base.r, base.sal, f"{y}-01-01", f"{y}-12-31")[0], 2) for y in range(2014, 2027)})
# bootstrap por meses enteros, pareado
mes = base.sal.dt.to_period("M"); G = [np.flatnonzero(mes == m) for m in sorted(mes.unique())]
dia = base.sal.dt.normalize(); d0 = pd.date_range(dia.min(), dia.max()); X = pd.DataFrame(dict(a=base.r, b=base.r * w)).groupby(dia).sum().reindex(d0, fill_value=0.)
bl = [g.to_numpy() for _, g in X.groupby(X.index.to_period("Q"))]; sh = lambda q: q.mean() / q.std() * 365.25 ** .5; z = []
for _ in range(4000):
    q = np.concatenate([bl[i] for i in rng.integers(0, len(bl), len(bl))]); z.append(sh(q[:, 1]) - sh(q[:, 0]))
print(f"\nBOOTSTRAP por trimestres, dSharpe: mediana {np.median(z):+.3f}, intervalo 90 % [{np.quantile(z,.05):+.3f}, {np.quantile(z,.95):+.3f}], P(≤0) {np.mean(np.array(z)<=0):.3f}")
# ¿es más riesgo, no mejor riesgo? Con el riesgo medio igualado
print(f"RIESGO IGUALADO (peso medio 1): R {(base.r*w/w.mean()).sum():+.0f} frente a {base.r.sum():+.0f}; caída {mide(base.r*w/w.mean(), base.sal)[3]:.1f} frente a {ref[0][3]:.1f}")
print(f"TOPE 0,10 % (peso/1,5, nunca sube el riesgo actual): R {(base.r*w/1.5).sum():+.0f}, caída {mide(base.r*w/1.5, base.sal)[3]:.1f}, Sharpe {mide(base.r*w/1.5, base.sal)[0]:.2f}")
