"""DON en Bitcoin con los 13,9 anos de H1 del BRAIN. Se prueban mi variante y la S1 del BTC_H1_BREAKOUT
que ellos ya tienen en produccion (Donchian 200 + pendiente SMA800 + ATR14/ATR100>1,2, SL 1,5, trail 6, 120).
Y se confirma el Oro con la misma vara."""
import sys, sqlite3
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
DB="C:/Users/Shaken/Documents/Miniverso/BRAIN/quant_lab/market.db"
def met(rs):
    if not rs: return dict(n=0,pf=0,r=0,total=0,dd=0,t=0,win=0,racha=0)
    a=np.array(rs); g,p=a[a>0].sum(),-a[a<0].sum(); eq=np.cumsum(a)
    dd=float((np.maximum.accumulate(np.concatenate([[0.0],eq]))[1:]-eq).max())
    sd=a.std(ddof=1) if len(a)>1 else 0
    r=mx=0
    for x in a: r=r+1 if x<0 else 0; mx=max(mx,r)
    return dict(n=len(a),pf=float(g/p) if p>0 else float("inf"),r=float(a.mean()),total=float(a.sum()),
                dd=dd,t=float(a.mean()/sd*np.sqrt(len(a))) if sd>0 else 0.0,win=float((a>0).mean()*100),racha=mx)
def carga(sym,punto=0.01):
    c=sqlite3.connect("file:"+DB+"?mode=ro",uri=True)
    d=pd.read_sql("select ts,open,high,low,close,spread from bars where symbol=? and tf='H1' order by ts",c,params=(sym,)); c.close()
    d["time"]=pd.to_datetime(d.ts,unit="s" if d.ts.iloc[0]<1e11 else "ms"); d=d.set_index("time").drop(columns=["ts"])
    d["spread"]=d["spread"].fillna(d["spread"].median())*punto
    h,l,cl=d.high,d.low,d.close
    tr=pd.concat([h-l,(h-cl.shift()).abs(),(l-cl.shift()).abs()],axis=1).max(axis=1)
    d["atr"]=tr.rolling(14).mean(); d["atr100"]=tr.rolling(100).mean()
    d["sma800"]=cl.rolling(800).mean(); d["ema200"]=cl.ewm(span=200,adjust=False).mean()
    return d.dropna()
def senales(d,n_don,corto=False,f_vol=False,f_sma=False,f_ema=True):
    alto=d.high.rolling(n_don).max().shift(); bajo=d.low.rolling(n_don).min().shift()
    L=(d.close>alto); S=(d.close<bajo) if corto else pd.Series(False,index=d.index)
    if f_ema: L&=(d.close>d.ema200); S&=(d.close<d.ema200)
    if f_sma: L&=(d.sma800>d.sma800.shift(50)); S&=(d.sma800<d.sma800.shift(50))
    if f_vol: v=(d.atr/d.atr100)>1.2; L&=v; S&=v
    return np.where(L,1,np.where(S,-1,0)).astype(int)
def sim(d,lados,sl_atr=1.5,trail=6.0,max_hold=120):
    o,h,l,c=d.open.to_numpy(),d.high.to_numpy(),d.low.to_numpy(),d.close.to_numpy()
    atr,sp=d.atr.to_numpy(),d.spread.to_numpy(); n=len(d); rs=[]; i=1
    while i<n-1:
        lado=lados[i-1]
        if lado==0 or atr[i-1]<=0: i+=1; continue
        ent=o[i]; a0=atr[i-1]; rpx=sl_atr*a0
        if rpx<=0: i+=1; continue
        stop=ent-lado*rpx; ext=ent; res=None; j=i
        for j in range(i,min(i+max_hold,n)):
            if (l[j]<=stop) if lado>0 else (h[j]>=stop): res=(stop-ent)*lado/rpx; break
            ext=max(ext,h[j]) if lado>0 else min(ext,l[j])
            stop=max(stop,ext-trail*a0) if lado>0 else min(stop,ext+trail*a0)
        if res is None: res=(c[j]-ent)*lado/rpx
        rs.append(res-sp[i]/rpx); i=j+1
    return rs
D={"BTCUSD":carga("BTCUSD"), "GOLD":carga("XAUUSD"), "NASDAQ":carga("NAS100")}
for k,v in D.items(): print(f"{k}: {len(v):,} velas H1  {v.index[0]:%Y-%m-%d} → {v.index[-1]:%Y-%m-%d} ({(v.index[-1]-v.index[0]).days/365:.1f} años)")
VAR=[("DON mío: D200 solo compras", 200, False,False,False),
     ("S1 BRAIN: D200 L/S + vol+sma", 200, True, True, True),
     ("D200 L/S sin filtros extra",   200, True, False,False),
     ("D200 compras + vol",           200, False,True, False)]
print(f"\n{'inst':8} {'variante':30} {'n':>5} {'PF':>6} {'acierto':>8} {'R medio':>8} {'total':>8} {'caída':>7} {'racha':>6} {'t':>6}")
MEJOR={}
for sym,d in D.items():
    for nom,N,corto,fv,fs in VAR:
        lados=senales(d,N,corto,fv,fs)
        m=met(sim(d,lados))
        if m["n"]<30: print(f"{sym:8} {nom:30} (pocas: {m['n']})"); continue
        print(f"{sym:8} {nom:30} {m['n']:>5} {m['pf']:>6.2f} {m['win']:>7.1f}% {m['r']:>+8.3f} "
              f"{m['total']:>+8.1f} {m['dd']:>7.1f} {m['racha']:>6} {m['t']:>+6.2f}")
        if sym not in MEJOR or m["t"]>MEJOR[sym][1]["t"]: MEJOR[sym]=((nom,N,corto,fv,fs),m)
