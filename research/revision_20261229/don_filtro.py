from banco import *
import banco as lab
orig=lab.senales; rng=np.random.default_rng(5)
for s in("BTCUSD","GOLD","US100Cash"):
    d=carga(s); n=len(d); rec=int((d.srv<"2021-01-01").sum()); q=(d.sp0/d.atr); print("##",s,"% velas con spread/ATR>0.12:",round((q>.12).mean()*100,1),"2021+:",round((q[rec:]>.12).mean()*100,1))
    for et,lim in(("con filtro .12",.12),("SIN filtro",9e9)):
        d2=d.copy(); d2["sp0"]=d.sp0 if lim<1 else 0.
        sl,ss,rl,rs,T=prepara(d2,s,"DON"); r,e,la=corre(sl,ss,T,400,n)
        for et2,de in(("todo",400),("2021+",rec)):
            x=r[e>=de]; a=azar(rl,rs,T,len(x),0,1000,rng,de,n); print(et,et2,str(met(x)).replace("np.float64",""),"pct",round((a<x.mean()).mean()*100,1),"azar",round(a.mean(),3))
