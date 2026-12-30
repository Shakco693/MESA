"""Primera ronda: las 8 hipótesis de PROTOCOLO.md. Uso: python ronda1.py [n_placebos]"""
import sys
from comun import *
N = int(sys.argv[1]) if len(sys.argv) > 1 else 400
rng = np.random.default_rng(20261229)
dd, P = carga(); D = {s: diario(d) for s, d in dd.items()}
base = pd.concat([p.corre() for p in P.values()]).sort_values(["ent", "fam", "sym"]).reset_index(drop=True)
CORTES = [(None, None), (None, "2020-12-31"), ("2021-01-01", None)]
ref = [mide(base.r, base.sal, *c) for c in CORTES]
print("BASE", *(f"Sharpe {a:.2f} R/caída {b:.1f} R {c:+.0f} caída {e:.1f} |" for a, b, c, e in ref), "n", len(base))
for (f, s), g in base.groupby(["fam", "sym"]): print(f"   {f} {s:10} n {len(g):5} R {g.r.sum():+7.1f} desde {g.ent.min():%Y-%m}")

# --- eventos: Fed (oficial) y empleo (regla del calendario: tercer viernes tras la semana del día 12 del mes anterior)
fed = pd.to_datetime([x.strip() for x in open(AQUI / "fed_fechas.txt")]) + pd.Timedelta(hours=14)
emp = []
for m in pd.date_range("2001-05-01", "2026-12-01", freq="MS"):
    doce = m + pd.Timedelta(days=11); sab = doce + pd.Timedelta(days=(5 - doce.dayofweek) % 7); emp.append(sab + pd.Timedelta(days=20, hours=8.5))
aserv = lambda x: pd.DatetimeIndex(x).tz_localize("America/New_York").tz_convert("Europe/Athens").tz_localize(None)
fed, emp = aserv(fed), aserv(emp); ev = fed.append(emp).sort_values()
g = dd["GOLD"]; rango = (g.high - g.low) / g.atr.shift(); hora = g.srv.dt.floor("h")
for et, x in (("Fed", fed), ("empleo", emp)):
    q = rango[hora.isin(x.floor("h"))]; w = rango[hora.isin((x + pd.Timedelta(days=7)).floor("h"))]
    print(f"   {et}: rango de la vela del dato en oro {q.median():.2f} ATR (n {len(q)}); una semana después, misma hora {w.median():.2f}")

# --- filtros
def quita(h, p):
    t = p.t[p.e]; x = D[p.sym]
    if h == "E": v = ayer(gs.relative_strength_index(x, 14), t); return np.where(p.la > 0, v > 70, v < 30)
    if h == "F": v = ayer(gs.macd(x, 12, 26, 1) - gs.macd(x, 12, 26, 9), t); return v * p.la < 0
    if h == "G":
        b = gs.bollinger_bands(x, Window(20, 20), 2); c = ayer(x, t); return np.where(p.la > 0, c > ayer(b.iloc[:, 1], t), c < ayer(b.iloc[:, 0], t))
    if h == "H":
        tt = pd.DatetimeIndex(t); j = ev.searchsorted(tt - pd.Timedelta(hours=2)); cerca = ev[np.minimum(j, len(ev) - 1)]
        return np.asarray((cerca >= tt - pd.Timedelta(hours=2)) & (cerca <= tt + pd.Timedelta(hours=1)))
# --- pesos, uno por operación de `base`
def pesos(h):
    w = np.ones(len(base))
    if h == "A":
        for s, x in D.items():
            v = gs.exponential_volatility(x, .94); v = (v.rolling(252, min_periods=126).median() / v).clip(.5, 1.5).fillna(1.)
            k = (base.sym == s).to_numpy(); q = ayer(v, base.ent[k]); w[k] = np.where(np.isnan(q), 1., q)
    if h == "B":
        co = {}
        for a in D:
            for b in D:
                if a < b: co[a, b] = co[b, a] = gs.correlation(D[a], D[b], Window(90, 90)).dropna()
        E, X, S, L = base.ent.to_numpy(), base.sal.to_numpy(), base.sym.to_numpy(), base.la.to_numpy()
        for i in range(len(base)):
            tot = 0.
            for j in np.flatnonzero((E[:i] <= E[i]) & (X[:i] >= E[i])):
                ro = 1. if S[i] == S[j] else ayer(co[S[i], S[j]], [E[i]])[0]
                tot += max(0., np.nan_to_num(ro) * L[i] * L[j])
            w[i] = 1 / (1 + tot)
    if h == "C":
        o = np.argsort(base.sal.to_numpy(), kind="stable"); xs = base.sal.to_numpy()[o]; e = np.r_[0, np.cumsum(base.r.to_numpy()[o])]; caida = np.maximum.accumulate(e) - e
        w = np.where(caida[np.searchsorted(xs, base.ent.to_numpy(), side="left")] > 10, .5, 1.)
    if h == "D":
        dias = pd.date_range(base.sal.min().normalize(), base.sal.max().normalize()); q = pd.DataFrame({p: base[(base.fam == p[0]) & (base.sym == p[1])].pipe(lambda z: z.groupby(z.sal.dt.normalize()).r.sum()).reindex(dias, fill_value=0.) for p in P})
        for p in P: q.loc[q.index < base[(base.fam == p[0]) & (base.sym == p[1])].ent.min(), [p]] = np.nan
        inv = 1 / q.rolling(365, min_periods=180).std(); rel = inv.div(inv.mean(axis=1), axis=0).clip(.5, 2)
        for p in P:
            k = ((base.fam == p[0]) & (base.sym == p[1])).to_numpy(); v = ayer(rel[p], base.ent[k]); w[k] = np.where(np.isnan(v), 1., v)
    return w

filas = []
grupos = [np.flatnonzero((base.fam == f) & (base.sym == s)) for f, s in P]
for h, nom in zip("ABCDEFGH", ["volatilidad", "correlación", "freno en caída", "paridad de riesgo", "RSI>70 fuera", "MACD en contra fuera", "fuera de Bollinger", "dato macro"]):
    if h in "ABCD":
        w = pesos(h); obs = [mide(base.r * w, base.sal, *c) for c in CORTES]; info = f"peso medio {w.mean():.2f}, cambia {np.mean(np.abs(w-1)>.01):.0%}"; pl = []
        for _ in range(N):
            v = w.copy()
            if h == "C": v = np.roll(w, rng.integers(1, len(w)))
            else:
                for k in grupos: v[k] = np.roll(w[k], rng.integers(1, len(k)))
            pl.append(mide(base.r * v, base.sal)[:2])
    else:
        Q = {p: np.asarray(quita(h, x), bool) for p, x in P.items()}
        f = lambda Q: pd.concat([P[p].corre(Q[p]) for p in P])
        o = f(Q); obs = [mide(o.r, o.sal, *c) for c in CORTES]; info = f"ops {len(base)}→{len(o)}"; pl = []
        for _ in range(N):
            z = f({p: np.roll(q, rng.integers(1, len(q))) for p, q in Q.items()}); pl.append(mide(z.r, z.sal)[:2])
    pl = np.array(pl); p = (1 + (pl[:, 0] >= obs[0][0]).sum()) / (N + 1)
    filas.append(dict(h=h, nombre=nom, Sharpe=obs[0][0], dSharpe=obs[0][0] - ref[0][0], RDD=obs[0][1], dRDD=obs[0][1] - ref[0][1], R=obs[0][2], caida=obs[0][3], pct=100 * (pl[:, 0] < obs[0][0]).mean(), pctRDD=100 * (pl[:, 1] < obs[0][1]).mean(), p=p,
                      dS_1=obs[1][0] - ref[1][0], dS_2=obs[2][0] - ref[2][0], dRDD_1=obs[1][1] - ref[1][1], dRDD_2=obs[2][1] - ref[2][1], info=info))
t = pd.DataFrame(filas); o = t.p.rank(method="first"); k = t.p <= .10 * o / len(t); t["BH"] = o <= (o[k].max() if k.any() else 0)
print(t.round(3).to_string(index=False)); t.round(4).to_csv(AQUI / "ronda1.csv", index=False)
