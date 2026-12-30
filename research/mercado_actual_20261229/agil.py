"""AGIL (4 activos) y SWEEP de oro con M15 de XM. Ejecutar en la carpeta con xm_*_M15.parquet y sigxm_*.parquet."""
import sys
from comun import *
sys.argv = sys.argv[:1]
import agil_xm_senales as X; from agil_xm_senales import *; from agil_xm_resultado import prep; from agil_hipotesis import sim
def tabla(m, t): return pd.DataFrame(dict(r=t[:, 2], ent=m.index[t[:, 0].astype(int)], la=t[:, 1]))
def barrida(a):
    m, h, ii = a; out = []
    for i in ii:
        T = m.index[i] + pd.Timedelta(minutes=15); kh = h.index.searchsorted(T - pd.Timedelta(hours=1), "right"); g, _ = sw.evaluar(m[O4].iloc[i-399:i+1], h.iloc[max(0, kh-900):kh], float(m.open.iloc[i+1]), float(m.sp.iloc[i+1]), "GOLD", set())
        if g: out.append((i+1, g.lado, "SWEEP", abs(g.entrada-g.stop) + (float(m.sp.iloc[i+1]) if g.lado > 0 else 0), g.atr_m15))
    return out
if __name__ == "__main__":
    rng = np.random.default_rng(7)
    for s in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash"):          # EURUSD tiene otra salida: ver revision_20261229/agil_eurusd.py
        m, h, ar = prep(s); q = pd.read_parquet(f"sigxm_{s}.parquet"); q = q[m.index[q.i] >= DESDE]; t = sim(ar, s, q); o = tabla(m, t); i0 = m.index.searchsorted(DESDE)
        H = (m.index.hour * 4 + m.index.minute // 15).to_numpy(); idx = {k: np.flatnonzero((H == k) & (np.arange(len(m)) > max(400, i0)) & (np.arange(len(m)) < len(m) - 2)) for k in range(96)}
        q0 = pd.DataFrame(dict(i=t[:, 0].astype(int), lado=t[:, 1].astype(int))).merge(q[["i", "dsl", "atrh1"]], on="i"); Z = []
        for _ in range(100):
            w = q0.copy(); n = np.array([rng.choice(idx[H[i]]) for i in q0.i]); fz = ar[0][n] / ar[0][q0.i]; w["i"] = n; w["dsl"] *= fz; w["atrh1"] *= fz; Z.append(sim(ar, s, w.sort_values("i"))[:, 2].mean())
        print(f"  AGIL {s:10} {linea(o)} | azar misma hora {100*np.mean(np.array(Z)<o.r.mean()):5.1f} | desde {o.ent.min():%Y-%m}", flush=True)
        if s == "GOLD":
            hi, lo = m.high.rolling(20).max().shift(), m.low.rolling(20).min().shift(); ii = [i for i in np.flatnonzero((m.high > hi) | (m.low < lo)) if 400 < i < len(m) - 2 and m.index[i] >= DESDE]; sw.SIMBOLOS = ("GOLD",)
            with mp.get_context("fork").Pool(5) as p: B = sorted(sum(p.map(barrida, [(m, h, ii[k::40]) for k in range(40)]), []))
            q = pd.DataFrame(B, columns=["i", "lado", "patron", "dsl", "atrh1"]); print(f"  SWEEP GOLD      {linea(tabla(m, sim(ar, 'GOLD', q, mh=192, be=1.5, bb=.05, tr=2.5)))}", flush=True)
