"""¿Mejora el Nasdaq con TRAILING en vez de TP fijo? Se replica la estructura del BTC_H1_BREAKOUT que ya
corre en produccion (Donchian + SL 1,5 ATR + trail 6 ATR + 120 velas) y se compara con mi version de TP fijo.
"""
import sys, sqlite3
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
DB="C:/Users/Shaken/Documents/Miniverso/BRAIN/quant_lab/market.db"
def met(rs):
    if not rs: return dict(n=0,pf=0,r=0,total=0,dd=0,t=0,win=0,racha=0,gan=0,per=0)
    a=np.array(rs); g,p=a[a>0].sum(),-a[a<0].sum(); eq=np.cumsum(a)
    dd=float((np.maximum.accumulate(np.concatenate([[0.0],eq]))[1:]-eq).max())
    sd=a.std(ddof=1) if len(a)>1 else 0
    rach=mx=0
    for x in a:
        rach=rach+1 if x<0 else 0; mx=max(mx,rach)
    return dict(n=len(a),pf=float(g/p) if p>0 else float("inf"),r=float(a.mean()),total=float(a.sum()),
                dd=dd,t=float(a.mean()/sd*np.sqrt(len(a))) if sd>0 else 0.0,win=float((a>0).mean()*100),
                racha=mx, gan=float(a[a>0].mean()) if (a>0).any() else 0, per=float(a[a<0].mean()) if (a<0).any() else 0)
def carga(sym,punto=0.01):
    c=sqlite3.connect("file:"+DB+"?mode=ro",uri=True)
    d=pd.read_sql("select ts,open,high,low,close,spread from bars where symbol=? and tf='H1' order by ts",c,params=(sym,)); c.close()
    d["time"]=pd.to_datetime(d.ts,unit="s" if d.ts.iloc[0]<1e11 else "ms"); d=d.set_index("time").drop(columns=["ts"])
    d["spread"]=d["spread"].fillna(d["spread"].median())*punto
    h,l,cl=d.high,d.low,d.close
    tr=pd.concat([h-l,(h-cl.shift()).abs(),(l-cl.shift()).abs()],axis=1).max(axis=1)
    d["atr"]=tr.rolling(14).mean(); d["atr100"]=tr.rolling(100).mean()
    d["sma800"]=cl.rolling(800).mean()
    d["reg"]=np.where(cl>cl.ewm(span=200,adjust=False).mean(),1,-1)
    return d.dropna()
def senales(d,n_don,f_vol=False,f_sma=False):
    alto=d.high.rolling(n_don).max().shift()
    s=(d.close>alto)&(d.reg==1)                              # solo compras
    if f_vol: s&= (d.atr/d.atr100)>1.2
    if f_sma: s&= d.sma800>d.sma800.shift(50)
    return s.to_numpy().astype(int)
def sim(d,lados,sl_atr,tp_r=None,trail=None,max_hold=48):
    o,h,l,c=d.open.to_numpy(),d.high.to_numpy(),d.low.to_numpy(),d.close.to_numpy()
    atr,sp=d.atr.to_numpy(),d.spread.to_numpy(); n=len(d); rs=[]; i=1
    while i<n-1:
        if lados[i-1]<=0 or atr[i-1]<=0: i+=1; continue
        ent=o[i]; a0=atr[i-1]; rpx=sl_atr*a0
        if rpx<=0: i+=1; continue
        stop=ent-rpx; tp=ent+rpx*tp_r if tp_r else None
        pico=ent; res=None; j=i
        for j in range(i,min(i+max_hold,n)):
            if l[j]<=stop: res=(stop-ent)/rpx; break
            if tp and h[j]>=tp: res=tp_r; break
            pico=max(pico,h[j])
            if trail: stop=max(stop, pico-trail*a0)
        if res is None: res=(c[j]-ent)/rpx
        rs.append(res-sp[i]/rpx); i=j+1
    return rs
D={"NASDAQ":carga("NAS100"), "GOLD":carga("XAUUSD")}
VAR=[("A mío: TP 4R, 48 velas",      50, False,False, 1.5, 4.0, None, 48),
     ("B trail 6ATR, 120 velas",     50, False,False, 1.5, None, 6.0, 120),
     ("C trail 4ATR, 120 velas",     50, False,False, 1.5, None, 4.0, 120),
     ("D Donchian 200 + trail 6",   200, False,False, 1.5, None, 6.0, 120),
     ("E D + filtro volatilidad",   200, True, False, 1.5, None, 6.0, 120),
     ("F E + pendiente SMA800",     200, True, True,  1.5, None, 6.0, 120)]
for sym,d in D.items():
    print(f"\n=== {sym} ({(d.index[-1]-d.index[0]).days/365:.1f} años) · solo compras ===")
    print(f"{'variante':28} {'n':>5} {'PF':>5} {'acierto':>8} {'R medio':>8} {'total':>8} {'caída':>7} {'racha':>6} {'t':>6} {'gana':>6} {'pierde':>7}")
    for nom,N,fv,fs,sl,tp,tr,mh in VAR:
        m=met(sim(d,senales(d,N,fv,fs),sl,tp,tr,mh))
        if m["n"]<20: print(f"{nom:28} (muy pocas: {m['n']})"); continue
        print(f"{nom:28} {m['n']:>5} {m['pf']:>5.2f} {m['win']:>7.1f}% {m['r']:>+8.3f} {m['total']:>+8.1f} "
              f"{m['dd']:>7.1f} {m['racha']:>6} {m['t']:>+6.2f} {m['gan']:>+6.2f} {m['per']:>+7.2f}")
