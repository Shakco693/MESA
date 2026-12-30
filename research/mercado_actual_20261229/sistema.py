"""El sistema entero como opera: una posición por activo y hasta dos criptos a la vez, riesgo 0,10 %. Con y sin recorte por volatilidad."""
import sys
import comun  # noqa: F401  (pone las rutas)
sys.argv = sys.argv[:1]
from agil_xm_senales import *; from agil_xm_resultado import prep; from agil_hipotesis import sim
from comun import *          # al final: agil_* también define `corre`
from mesa import volatilidad as mv
D = {s: lab.carga(s) for s in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash")}; AGT = []
for s in ("BTCUSD", "GOLD", "US100Cash"):
    m, h, ar = prep(s); q = pd.read_parquet(f"sigxm_{s}.parquet"); q = q[m.index[q.i] >= DESDE]; t = sim(ar, s, q); AGT.append(pd.DataFrame(dict(r=t[:, 2], ent=m.index[t[:, 0].astype(int)], sal=m.index[t[:, 3].astype(int)], la=t[:, 1], fam="AGIL", sym=s)))
ORDEN = {"DON": 0, "DIA10": 1, "DIA20": 1, "AGIL": 2, "MOM": 3, "ORB": 4}
BASE = [("DON", s) for s in D] + [("ORB", "GOLD"), ("MOM", "BTCUSD")]
def junta(casos, agil=True):
    o = pd.concat([corre(D[s], f, s)[0] for f, s in casos] + (AGT if agil else [])); o["p"] = o.fam.map(ORDEN); o = o.sort_values(["ent", "p"]).reset_index(drop=True); o["w"] = 1.
    for s, d in D.items():
        c = d.groupby(d.srv.dt.normalize()).close.last(); k = np.flatnonzero((o.sym == s) & (o.fam.isin(["DON", "MOM", "ORB"]))); j = c.index.searchsorted(pd.DatetimeIndex(o.ent.iloc[k]).normalize())
        o.loc[k, "w"] = [mv.peso(c.iloc[max(0, i - mv.VELAS_D1):i]) for i in j]
    return o
def bloquea(o, cripto=False):
    ab, si = [], []
    for e, x, s in zip(o.ent, o.sal, o.sym):
        ab = [z for z in ab if z[0] > e]; choca = any(z[1] == s or (cripto and z[1] in ("BTCUSD", "ETHUSD") and s in ("BTCUSD", "ETHUSD")) for z in ab)
        si.append(not choca)
        if not choca: ab.append((x, s))
    return o[np.array(si)]
def fila(et, o, w=None):
    r = o.r * (o.w if w else 1.); t = sharpe(r, o.sal, DESDE, HASTA); y = sharpe(r, o.sal, CORTE, HASTA); m = r.groupby(pd.DatetimeIndex(o.sal).to_period("M")).sum()
    print(f"{et:44} n {len(o):4} acierto {100*(o.r>0).mean():3.0f}% | 3 años: Sharpe {t[0]:.2f} R {t[1]:+5.0f} caída {t[2]:3.0f} ({t[1]/3*.1:+.1f} %/año, caída {t[2]*.1:.1f} %) | 2026: Sharpe {y[0]:.2f} R {y[1]:+4.0f} caída {y[2]:3.0f} | meses + {100*(m>0).mean():.0f}%")
a = junta(BASE + [("DIA10", "BTCUSD"), ("DIA10", "ETHUSD")]); b = junta(BASE + [("DIA20", "BTCUSD"), ("DIA10", "ETHUSD")])
fila("Sin bloqueos", a); A, B = bloquea(a), bloquea(b); fila("Como opera hoy (main)", A); fila("  + recorte por volatilidad (PR #8)", A, 1); fila("  + recorte + DIA BTC canal 20", B, 1); fila("  lo mismo, con una sola cripto a la vez", bloquea(b, True), 1)
for et, z in (("sin DON BTC", b[~((b.fam == "DON") & (b.sym == "BTCUSD"))]), ("sin MOM BTC", b[b.fam != "MOM"]), ("sin AGIL BTC", b[~((b.fam == "AGIL") & (b.sym == "BTCUSD"))]), ("sin AGIL US100", b[~((b.fam == "AGIL") & (b.sym == "US100Cash"))])): fila("    para ver qué aporta: " + et, bloquea(z), 1)
h = a[a.fam.isin(["DON", "MOM", "ORB"])]; c, g = h.r[h.w >= .999], h.r[h.w < .999]; print(f"\nRecorte en la ventana actual: calma {c.mean():+.3f} R (n {len(c)}), agitado {g.mean():+.3f} R (n {len(g)}), t {(c.mean()-g.mean())/np.sqrt(c.var()/len(c)+g.var()/len(g)):+.2f}")
print("\nPor activo, como quedaría:"); print(B.groupby("sym").r.agg(["count", "sum", lambda r: (r > 0).mean()]).round(2).to_string())
rng = np.random.default_rng(1); r = (B.r * B.w).to_numpy(); z = np.array([sum(r[i:i+10].sum() for i in rng.integers(0, len(r) - 10, len(r) // 30)) for _ in range(5000)]); print(f"\nPróximos 12 meses por remuestreo (0,10 % por operación): mediana {np.median(z)*.1:+.1f} %, 90 % entre {np.quantile(z,.05)*.1:+.1f} % y {np.quantile(z,.95)*.1:+.1f} %, probabilidad de año negativo {100*np.mean(z<0):.0f} %")
