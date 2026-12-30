"""DON, MOM y ORB contra el azar con H1 real. Repite el listón del protocolo sin el tramo de velas diarias."""
from comun import *
rng = np.random.default_rng(3)
for f, s in PATAS:
    d = carga_h1(s); sl, ss, rl, rs, T = lab.prepara(d, s, f); n = len(d); r, e, la = lab.corre(sl, ss, T, 400, n); a = lab.azar(rl, rs, T, int((la > 0).sum()), int((la < 0).sum()), 400, rng, 400, n); m = lab.met(r)
    y = pd.Series(r, d.srv.dt.year.to_numpy()[e]); bl = y.groupby((y.index - y.index.min()) // 3).sum()
    print(f"{f} {s:10} desde {d.srv.iloc[0]:%Y-%m} n {m['n']:4} PF {m['PF']} R medio {m['R']:+.3f} t {m['t']} caída {m['DD']} percentil {100*(a<r.mean()).mean():.1f} | bloques de 3 años {[round(v,1) for v in bl]}")
