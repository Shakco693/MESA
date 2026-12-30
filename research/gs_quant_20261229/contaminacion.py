"""¿Cuánto pesan las velas diarias metidas en el archivo H1? DON, MOM y ORB con el archivo entero y solo con H1 real."""
from comun import *
print(f"{'':16}{'archivo entero':>34}{'solo H1 real':>42}{'  tramo diario'}")
for f, s in PATAS:
    a, b = lab.carga(s, recorta=False), carga_h1(s); x, y = Pata(a, f, s).corre(), Pata(b, f, s).corre(); ini = b.srv.iloc[0]; z = x[x.ent < ini]
    m = lambda q: f"n {len(q):5} PF {lab.met(q.r.to_numpy()).get('PF')} R {q.r.sum():+7.1f} t {lab.met(q.r.to_numpy()).get('t')}"
    print(f"{f} {s:11} {m(x):>36} {m(y):>36} (desde {ini:%Y-%m})  n {len(z)} R {z.r.sum():+.1f}")
