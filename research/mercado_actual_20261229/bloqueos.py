"""Referencia: 1 por activo y 2 criptos, que es lo que trae mesa/config.py.
¿Cuánto cuestan los topes de posición? Posiciones por activo (1-3, misma dirección) × criptos a la vez (1-2). Tope de cuenta 0,75 %."""
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()): from sistema import *
CR = ("BTCUSD", "ETHUSD")
def pasa(o, por_activo, criptos, max_ab=7):
    ab, si = [], []
    for e, x, s, l in zip(o.ent, o.sal, o.sym, o.la):
        ab = [z for z in ab if z[0] > e]; mio = [z for z in ab if z[1] == s]
        ok = len(ab) < max_ab and len(mio) < por_activo and all(z[2] == l for z in mio)
        if ok and s in CR and not mio: ok = len({z[1] for z in ab if z[1] in CR}) < criptos
        si.append(ok)
        if ok: ab.append((x, s, l))
    return o[np.array(si)]
def mens(o): return (o.r * o.w).groupby(pd.DatetimeIndex(o.sal).normalize()).sum().reindex(pd.date_range(DESDE, HASTA), fill_value=0.)
rng = np.random.default_rng(12); V = {(p, c): pasa(a, p, c) for p in (1, 2, 3) for c in (1, 2)}; q0 = mens(V[1, 2]); sh = lambda v: v.mean() / v.std() * 365.25 ** .5; g = q0.index.to_period("M"); M = [np.flatnonzero(g == m) for m in g.unique()]
I = [np.concatenate([M[i] for i in rng.integers(0, len(M), len(M))]) for _ in range(3000)]
for (p, c), o in V.items():
    r = o.r * o.w; x, y, t = (sharpe(r, o.sal, *k) for k in ((DESDE, CORTE), (CORTE, HASTA), (DESDE, HASTA))); q = mens(o); d = np.array([sh(q.to_numpy()[i]) - sh(q0.to_numpy()[i]) for i in I])
    print(f"por activo {p}, criptos {c}: n {len(o):4} | 2024-25 Sharpe {x[0]:.2f} R {x[1]:+4.0f} R/caída {x[1]/x[2]:4.1f} | 2026 Sharpe {y[0]:.2f} R {y[1]:+4.0f} R/caída {y[1]/y[2]:4.1f} | total R {t[1]:+4.0f} caída {t[2]:3.0f} | P(≤0) {np.mean(d<=0):.3f}", flush=True)
print("\nLo adoptado (2 por activo, familias distintas):"); o = V[2, 2]; z = o.r * o.w
for et, k in (("hoy", V[1, 2]), ("nuevo", o)):
    y = k.r * k.w; m = y.groupby(pd.DatetimeIndex(k.sal).to_period("M")).sum(); v = y.to_numpy(); L = len(v) // 3; b = np.array([sum(v[i:i+10].sum() for i in rng.integers(0, len(v) - 10, L // 10)) for _ in range(5000)]) * .1
    print(f"  {et:6} ops/año {L} acierto {100*(k.r>0).mean():.0f}% meses + {100*(m>0).mean():.0f}% | próximos 12 meses a 0,10 %: mediana {np.median(b):+.1f} % (90 %: {np.quantile(b,.05):+.1f} a {np.quantile(b,.95):+.1f}), año negativo {100*np.mean(b<0):.0f} %")
    print("         por activo", {a: (len(g), round(float((g.r*g.w).sum()))) for a, g in k.groupby("sym")}, "| por familia", {a: (len(g), round(float((g.r*g.w).sum()))) for a, g in k.groupby("fam")})
