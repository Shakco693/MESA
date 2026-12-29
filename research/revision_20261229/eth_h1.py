from banco import *
import banco as lab
lab.B="./"; lab.SW["ETHUSD"]=(.5295/1447.25,.353/1447.25,-1)
_s=lab.senales
def sen(d,s,f):
    if f=="DON":
        c=d.close; reg=(c>c.ewm(span=200,adjust=False).mean())&(d.spf/d.atr<=LIM); Z=pd.Series(False,d.index); return (c>d.high.rolling(150).max().shift())&reg,Z,reg,Z,d.atr,dict(m=1.5,tp=8.,tr=6.,be=0.,bb=0.,mh=120)
    L,S,rl,rs,a,p=_s(d,"BTCUSD",f); return L,S,rl,rs,a,p
lab.senales=sen; d=carga("ETHUSD"); d["spf"]=d.sp0; n=len(d); rec=int((d.srv<"2021-01-01").sum()); rng=np.random.default_rng(2)
print("ETH % velas spread/ATR>.12, 2021+:",round((d.sp0/d.atr>.12)[rec:].mean()*100,1),"ultimos 12m",round((d.sp0/d.atr>.12)[-8760:].mean()*100,1))
for f,LIM in(("DON",.12),("DON",9e9),("MOM",0),("SQZ",0)):
    sl,ss,rl,rs,T=prepara(d,"ETHUSD",f); r,e,la=corre(sl,ss,T,400,n)
    for q,de in(("todo",400),("2021+",rec)):
        k=e>=de
        if k.sum()<5: print(f,LIM,q,"n",int(k.sum())); continue
        a=azar(rl,rs,T,int((la[k]>0).sum()),int((la[k]<0).sum()),600,rng,de,n); print(f,LIM,q,str(met(r[k])).replace("np.float64",""),"pct",round((a<r[k].mean()).mean()*100,1),"azar",round(a.mean(),3))
