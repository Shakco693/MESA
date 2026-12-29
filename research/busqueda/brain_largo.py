"""Revalidar la ruptura Donchian con la historia LARGA de BRAIN: Oro 25 anos, Nasdaq 15.
La pregunta clave: el Oro salia "indistinguible del azar" en 10 anos de mercado alcista.
Con 25 anos -incluido el bajista 2011-2015- ¿cambia algo? ¿Y el Nasdaq aguanta 15 anos?"""
import sys, sqlite3
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
def met(rs):
    if not rs: return dict(n=0,pf=0,r=0,total=0,dd=0,t=0,win=0)
    a=np.array(rs); g,p=a[a>0].sum(),-a[a<0].sum(); eq=np.cumsum(a)
    dd=float((np.maximum.accumulate(np.concatenate([[0.0],eq]))[1:]-eq).max())
    sd=a.std(ddof=1) if len(a)>1 else 0
    return dict(n=len(a), pf=float(g/p) if p>0 else float("inf"), r=float(a.mean()),
                total=float(a.sum()), dd=dd, t=float(a.mean()/sd*np.sqrt(len(a))) if sd>0 else 0.0,
                win=float((a>0).mean()*100))
DB="C:/Users/Shaken/Documents/Miniverso/BRAIN/quant_lab/market.db"
MAX_HOLD=48
def carga(sym, punto=0.01):
    c=sqlite3.connect("file:"+DB+"?mode=ro",uri=True)
    d=pd.read_sql("select ts,open,high,low,close,spread from bars where symbol=? and tf='H1' order by ts",
                  c, params=(sym,)); c.close()
    d["time"]=pd.to_datetime(d.ts, unit="s" if d.ts.iloc[0]<1e11 else "ms")
    d=d.set_index("time").drop(columns=["ts"])
    d["spread"]=d["spread"].fillna(d["spread"].median())*punto
    h,l,cl=d.high,d.low,d.close
    tr=pd.concat([h-l,(h-cl.shift()).abs(),(l-cl.shift()).abs()],axis=1).max(axis=1)
    d["atr"]=tr.rolling(14).mean()
    d["reg"]=np.where(cl>cl.ewm(span=200,adjust=False).mean(),1,-1)
    return d.dropna()
def donchian(d,n):
    alto,bajo=d.high.rolling(n).max().shift(), d.low.rolling(n).min().shift()
    s=np.where(d.close>alto,1,np.where(d.close<bajo,-1,0))
    return (s*(d.reg.to_numpy()==s)).astype(int)
def sim(d,lados,sl_atr,tp_r):
    o,h,l,c=d.open.to_numpy(),d.high.to_numpy(),d.low.to_numpy(),d.close.to_numpy()
    atr,sp=d.atr.to_numpy(),d.spread.to_numpy(); n=len(d); rs=[]; i=1
    while i<n-1:
        lado=lados[i-1]
        if lado==0 or atr[i-1]<=0: i+=1; continue
        ent=o[i]; rpx=sl_atr*atr[i-1]
        if rpx<=0: i+=1; continue
        stop,tp=ent-lado*rpx,ent+lado*rpx*tp_r; res=None; j=i
        for j in range(i,min(i+MAX_HOLD,n)):
            if (l[j]<=stop) if lado>0 else (h[j]>=stop): res=-1.0; break
            if (h[j]>=tp) if lado>0 else (l[j]<=tp): res=tp_r; break
        if res is None: res=(c[j]-ent)*lado/rpx
        rs.append(res-sp[i]/rpx); i=j+1
    return rs
D={"GOLD (XAUUSD)":carga("XAUUSD"), "NASDAQ (NAS100)":carga("NAS100")}
for k,v in D.items(): print(f"{k}: {len(v):,} velas H1  {v.index[0]:%Y-%m-%d} → {v.index[-1]:%Y-%m-%d}  ({(v.index[-1]-v.index[0]).days/365:.1f} años)")
print(f"\n{'inst':16} {'N':>3} {'SL':>4} {'TP':>4} | {'TODO n':>7} {'PF':>5} {'t':>6} | {'SOLO COMPRAS n':>15} {'PF':>5} {'R':>7} {'t':>6}")
for k,d in D.items():
    for N in (20,50):
        for sl,tp in ((1.5,4.0),(2.0,3.0)):
            lados=donchian(d,N); solo=np.where(lados>0,1,0)
            a=met(sim(d,lados,sl,tp)); b=met(sim(d,solo,sl,tp))
            print(f"{k:16} {N:>3} {sl:>4} {tp:>4} | {a['n']:>7} {a['pf']:>5.2f} {a['t']:>+6.2f} | "
                  f"{b['n']:>15} {b['pf']:>5.2f} {b['r']:>+7.3f} {b['t']:>+6.2f}")
print(f"\n=== solo compras, Donchian 50 SL1,5 TP4, POR PERIODO DE 5 AÑOS ===")
for k,d in D.items():
    lados=np.where(donchian(d,50)>0,1,0)
    print(f"\n{k}")
    for a0 in range(2000,2030,5):
        sub=d[(d.index.year>=a0)&(d.index.year<a0+5)]
        if len(sub)<2000: continue
        m=met(sim(sub,lados[d.index.get_indexer(sub.index)],1.5,4.0))
        if m["n"]<30: continue
        print(f"   {a0}-{a0+4}  n{m['n']:>5} PF {m['pf']:>5.2f} acierto {m['win']:>4.1f}% R {m['r']:>+6.3f} "
              f"total {m['total']:>+7.1f} t {m['t']:>+5.2f}  {'+' if m['total']>0 else '-'}")
