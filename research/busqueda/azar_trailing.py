"""Prueba final: las variantes con trailing contra 400 carteras de compras al azar en el mismo regimen."""
import sys
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")
exec(open("research/busqueda/trailing.py",encoding="utf-8").read().split('D={"NASDAQ"')[0])
rng=np.random.default_rng(23)
D={"NASDAQ":carga("NAS100"), "GOLD":carga("XAUUSD")}
PRUEBAS=[("NASDAQ","B Donchian 50 + trail 6ATR",50,6.0),
         ("NASDAQ","D Donchian 200 + trail 6ATR",200,6.0),
         ("GOLD","B Donchian 50 + trail 6ATR",50,6.0),
         ("GOLD","D Donchian 200 + trail 6ATR",200,6.0)]
print(f"{'inst':8} {'variante':30} {'ops':>5} {'R real':>8} {'azar':>8} {'p95':>8} {'percentil':>10}  veredicto")
for sym,nom,N,tr in PRUEBAS:
    d=D[sym]; n=len(d)
    real=met(sim(d,senales(d,N),1.5,None,tr,120))
    validos=np.where(d.reg.to_numpy()==1)[0]; validos=validos[(validos>1)&(validos<n-1)]
    ms=[]
    for _ in range(400):
        pick=rng.choice(validos,size=min(len(validos),int(real["n"]*2.2)),replace=False)
        az=np.zeros(n,dtype=int); az[pick]=1
        ms.append(met(sim(d,az,1.5,None,tr,120))["r"])
    a=np.array(ms); pct=100*(a<real["r"]).mean()
    v=("APORTA" if pct>=95 else "indistinguible del azar" if pct>=5 else "peor que el azar")
    print(f"{sym:8} {nom:30} {real['n']:>5} {real['r']:>+8.3f} {a.mean():>+8.3f} {np.percentile(a,95):>+8.3f} "
          f"{pct:>9.0f}%  {v}")
