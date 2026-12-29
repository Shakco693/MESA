"""La prueba decisiva, ahora con la historia larga de BRAIN: Oro 25 anos, Nasdaq 15.
Con 10 anos el Oro salia indistinguible del azar. ¿Aguanta eso con 25?"""
import sys, sqlite3
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
exec(open("research/busqueda/brain_largo.py",encoding="utf-8").read().split('D={"GOLD')[0])
rng=np.random.default_rng(11)
D={"GOLD (25,5 años)":carga("XAUUSD"), "NASDAQ (15,2 años)":carga("NAS100")}
print(f"Donchian 50 solo compras, SL 1,5 ATR, TP 4 R · 400 carteras de compras al azar dentro del mismo régimen\n")
print(f"{'inst':20} {'ops':>5} {'R real':>8} {'azar medio':>11} {'azar p95':>9} {'percentil':>10}  veredicto")
for k,d in D.items():
    lados=np.where(donchian(d,50)>0,1,0)
    real=met(sim(d,lados,1.5,4.0)); n=len(d)
    validos=np.where(d.reg.to_numpy()==1)[0]; validos=validos[(validos>1)&(validos<n-1)]
    ms=[]
    for _ in range(400):
        pick=rng.choice(validos,size=min(len(validos),int(real["n"]*1.6)),replace=False)
        az=np.zeros(n,dtype=int); az[pick]=1
        ms.append(met(sim(d,az,1.5,4.0))["r"])
    a=np.array(ms); pct=100*(a<real["r"]).mean()
    v=("la ruptura APORTA" if pct>=95 else "indistinguible del azar" if pct>=5 else "peor que el azar")
    print(f"{k:20} {real['n']:>5} {real['r']:>+8.3f} {a.mean():>+11.3f} {np.percentile(a,95):>+9.3f} {pct:>9.0f}%  {v}")
