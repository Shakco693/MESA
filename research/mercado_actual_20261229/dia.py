"""DIA con canal 10 (instalado el 15-dic) y 20 (el de su evidencia), solo H1 real. ¿Qué aportan las operaciones de más?"""
from comun import *
for s in ("BTCUSD", "ETHUSD"):
    d = lab.carga(s)
    for f in ("DIA10", "DIA20"):
        o, _ = corre(d, f, s, desde=pd.Timestamp("2017-01-01")); a, b = o[o.ent < DESDE], o[o.ent >= DESDE]; print(f"{f} {s} hasta 2023: n {len(a)} R {a.r.sum():+.1f} t {float(lab.met(a.r.to_numpy())['t']):+.2f} | 2024-26 {linea(b)}")
