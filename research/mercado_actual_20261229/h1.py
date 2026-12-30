"""Todas las familias H1 (abran o no hoy) en la ventana actual."""
from comun import *
rng = np.random.default_rng(29)
CASOS = [("DON", s) for s in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash")] + [("ORB", "GOLD"), ("MOM", "BTCUSD"), ("DIA10", "BTCUSD"), ("DIA10", "ETHUSD")]
FUERA = [("DIA20", "BTCUSD"), ("DIA20", "ETHUSD"), ("MOM", "ETHUSD"), ("MOM", "GOLD"), ("SQZ", "BTCUSD"), ("SQZ", "ETHUSD")] + [("DON_CORTO", s) for s in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash")]
D = {s: lab.carga(s) for s in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash")}
filas = []
for tit, cs in (("ABREN HOY", CASOS), ("NO ABREN HOY", FUERA)):
    print(tit)
    for f, s in cs:
        o, (rl, rs, T, i0, n) = corre(D[s], f, s); a = lab.azar(rl, rs, T, int((o.la > 0).sum()), int((o.la < 0).sum()), 400, rng, i0, n)
        print(f"  {f:9} {s:10} {linea(o)} | azar {100*np.mean(a<o.r.mean()):5.1f} | compras {o.r[o.la>0].sum():+6.1f} ventas {o.r[o.la<0].sum():+6.1f}", flush=True)
