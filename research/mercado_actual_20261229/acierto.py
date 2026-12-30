"""¿Se puede acertar la mayoría de señales sin perder dinero? Objetivo fijo cercano contra la salida actual. Elige 2024-25, juzga 2026."""
import sys
import comun  # noqa: F401  (pone las rutas)
sys.argv = sys.argv[:1]
from agil_xm_senales import *; from agil_xm_resultado import prep; from agil_hipotesis import sim
from comun import *          # al final: agil_* también define `corre`
H1 = [("DON", s) for s in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash")] + [("ORB", "GOLD"), ("MOM", "BTCUSD"), ("DIA10", "BTCUSD"), ("DIA10", "ETHUSD")]
D = {s: lab.carga(s) for s in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash")}; AG = {}
for s in ("BTCUSD", "GOLD", "US100Cash"):
    m, h, ar = prep(s); q = pd.read_parquet(f"sigxm_{s}.parquet"); AG[s] = (m, ar, q[m.index[q.i] >= DESDE])
def tablas(k):
    out = [corre(D[s], f, s, None if k is None else dict(tp=float(k), tr=1e6, be=0.))[0] for f, s in H1]
    for s, (m, ar, q) in AG.items():
        if k is None: t = sim(ar, s, q)
        else:
            z = []; lib = -1
            for i, l, x, a in zip(q.i, q.lado, q.dsl, q.atrh1):
                if i <= lib or not a > 0: continue
                r, j = salida(*ar, i, l, a, x, k * x, 1e6, 0., 0., 100000, SW[s][0], SW[s][1], 1., 1.); z.append((i, l, r, j)); lib = j
            t = np.array(z)
        out.append(pd.DataFrame(dict(r=t[:, 2], ent=m.index[t[:, 0].astype(int)], sal=m.index[t[:, 3].astype(int)], la=t[:, 1], fam="AGIL", sym=s)))
    return out
print(f"{'salida':14}{'acierto':>8}{'  2024-25: Sharpe':>18}{'R':>8}{'caída':>7}   | 2026: Sharpe{'R':>8}{'caída':>7}{'acierto':>9} | por familia en 2026")
for k in (None, .5, 1., 1.5, 2., 3.):
    T = tablas(k); o = pd.concat(T); a, b = o[o.ent < CORTE], o[o.ent >= CORTE]; x, y = sharpe(a.r, a.sal, DESDE, CORTE), sharpe(b.r, b.sal, CORTE, HASTA)
    fam = " ".join(f"{f.replace('10','')} {g.r.sum():+.0f}" for f, g in b.groupby("fam"))
    print(f"{'actual' if k is None else f'objetivo {k:g} R':14}{100*(o.r>0).mean():7.0f}%{x[0]:18.2f}{x[1]:8.0f}{x[2]:7.0f}   | {y[0]:12.2f}{y[1]:8.0f}{y[2]:7.0f}{100*(b.r>0).mean():8.0f}% | {fam}", flush=True)
o = pd.concat(tablas(None)); r = o.r.sort_values(ascending=False); d = o.groupby(pd.DatetimeIndex(o.sal).to_period("M")).r.sum()
print(f"\nSISTEMA ACTUAL: {len(o)} operaciones, el 10 % mejor aporta {r.iloc[:len(r)//10].sum():+.0f} R de {r.sum():+.0f}; ganadora media {o.r[o.r>0].mean():.2f} R, perdedora media {o.r[o.r<=0].mean():.2f} R; meses positivos {100*(d>0).mean():.0f} %")
