"""Que NO sea azar: cada variante contra 400 carteras de entradas aleatorias en el mismo regimen."""
import sys
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")
exec(open("research/busqueda/btc_don.py",encoding="utf-8").read().split('D={"BTCUSD"')[0])
rng=np.random.default_rng(31)
D={"BTCUSD":carga("BTCUSD"), "GOLD":carga("XAUUSD"), "NASDAQ":carga("NAS100")}
P=[("BTCUSD","D200 compras",False),("BTCUSD","D200 compras + vol",True),
   ("GOLD","D200 compras",False),("GOLD","D200 compras + vol",True),
   ("NASDAQ","D200 compras",False)]
print(f"{'inst':8} {'variante':22} {'ops':>5} {'R real':>8} {'azar':>8} {'p95':>8} {'percentil':>10}  veredicto")
for sym,nom,fv in P:
    d=D[sym]; n=len(d)
    lados=senales(d,200,False,fv,False)
    real=met(sim(d,lados))
    validos=np.where((d.close>d.ema200).to_numpy())[0]
    if fv: validos=np.intersect1d(validos, np.where(((d.atr/d.atr100)>1.2).to_numpy())[0])
    validos=validos[(validos>1)&(validos<n-1)]
    ms=[]
    for _ in range(400):
        pick=rng.choice(validos,size=min(len(validos),int(real["n"]*2.0)),replace=False)
        az=np.zeros(n,dtype=int); az[pick]=1
        ms.append(met(sim(d,az))["r"])
    a=np.array(ms); pct=100*(a<real["r"]).mean()
    v=("APORTA" if pct>=95 else "indistinguible del azar" if pct>=5 else "peor que el azar")
    print(f"{sym:8} {nom:22} {real['n']:>5} {real['r']:>+8.3f} {a.mean():>+8.3f} {np.percentile(a,95):>+8.3f} "
          f"{pct:>9.0f}%  {v}")
