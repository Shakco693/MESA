"""¿Son mejores las señales A+ (que arriesgan 0,25 %) que las ESTANDAR (0,15 %)? Y efecto del riesgo en cuenta."""
from agil_hipotesis import *
f=lambda r:" ".join(f"{k} {float(v):g}" for k,v in met(r).items()); res={}
for s in("BTCUSD","ETHUSD","GOLD","US100Cash"):
    m,h,ar=prep(s); q=pd.read_parquet(f"sig_{s}.parquet"); t=sim(ar,s,q); i=t[:,0].astype(int); la=t[:,1]
    e8,e20=(m.close.ewm(span=k,adjust=False).mean().to_numpy() for k in(8,20)); c=m.close.to_numpy(); b15=np.where((e8>e20)&(c>e20),1,np.where((e8<e20)&(c<e20),-1,0))
    ap=np.zeros(len(t),bool)
    for k,x in enumerate(i):
        T=m.index[x]; kh=h.index.searchsorted(T-W,"right"); H=h.iloc[kh-900:kh]; r=ag.clasificar_regimen_h1(H); d=float(ag.calc_ema(H.close,20).iloc[-1]-ag.calc_ema(H.close,50).iloc[-1])
        ap[k]=r.regimen==ag.REGIMEN_TENDENCIA and np.sign(d)==la[k] and b15[x-1]==la[k] and r.atr_ratio>=1
    R=t[:,2]; print(s,"| A+",f(R[ap]),"| ESTANDAR",f(R[~ap])); res[s]=(m.index[t[:,3].astype(int)],R,ap)
A=np.concatenate([v[1][v[2]] for v in res.values()]); E=np.concatenate([v[1][~v[2]] for v in res.values()])
print("TODOS | A+",f(A),"| EST",f(E),"| t de la diferencia",round((A.mean()-E.mean())/(A.var(ddof=1)/len(A)+E.var(ddof=1)/len(E))**.5,2))
def cta(et,S,pA,pE,a):
    x=pd.concat([pd.Series(np.where(res[s][2],pA,pE)*res[s][1],index=res[s][0]) for s in S]); x=x[x.index>=a].sort_index(); e=x.cumsum(); n=(x.index.max()-pd.Timestamp(a)).days/365.25
    print(f"{et:44} {len(x)/n:4.0f} ops/año {x.sum()/n:+5.1f} %/año  caída {(e.cummax().clip(lower=0)-e).max():4.1f} %")
cta("cripto 2021-26, riesgo actual 0,25/0,15",["BTCUSD","ETHUSD"],.25,.15,"2021-12-01"); cta("cripto 2021-26, sin ETH, 0,10",["BTCUSD"],.10,.10,"2021-12-01")
cta("4 activos jun-25→, riesgo actual",list(res),.25,.15,"2025-06-04"); cta("jun-25→, sin ETH, 0,10",["BTCUSD","GOLD","US100Cash"],.10,.10,"2025-06-04")
