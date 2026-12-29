"""¿DON funciona tambien en Plata, S&P 500 y Ethereum? El BRAIN tiene 7 instrumentos y DON esta validada
en 3. Probar la MISMA regla en instrumentos nuevos es la prueba fuera de muestra mas limpia que existe:
datos que nunca se usaron para disenarla. Protocolo completo: IS/OOS + 400 carteras al azar."""
import sys, sqlite3
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
DB="C:/Users/Shaken/Documents/Miniverso/BRAIN/quant_lab/market.db"
PUNTO={"BTCUSD":0.01,"XAUUSD":0.01,"NAS100":0.01,"SILVER":0.001,"US500":0.01,"ETHUSD":0.01,"EURUSD":0.00001}
def met(rs):
    if not rs: return dict(n=0,pf=0,r=0,total=0,dd=0,t=0,win=0,racha=0)
    a=np.array(rs); g,p=a[a>0].sum(),-a[a<0].sum(); eq=np.cumsum(a)
    dd=float((np.maximum.accumulate(np.concatenate([[0.0],eq]))[1:]-eq).max())
    sd=a.std(ddof=1) if len(a)>1 else 0
    r=mx=0
    for x in a: r=r+1 if x<0 else 0; mx=max(mx,r)
    return dict(n=len(a),pf=float(g/p) if p>0 else float("inf"),r=float(a.mean()),total=float(a.sum()),
                dd=dd,t=float(a.mean()/sd*np.sqrt(len(a))) if sd>0 else 0.0,win=float((a>0).mean()*100),racha=mx)
def carga(sym):
    c=sqlite3.connect("file:"+DB+"?mode=ro",uri=True)
    d=pd.read_sql("select ts,open,high,low,close,spread from bars where symbol=? and tf='H1' order by ts",c,params=(sym,)); c.close()
    d["time"]=pd.to_datetime(d.ts,unit="s" if d.ts.iloc[0]<1e11 else "ms"); d=d.set_index("time").drop(columns=["ts"])
    d["spread"]=d["spread"].fillna(d["spread"].median())*PUNTO[sym]
    h,l,cl=d.high,d.low,d.close
    tr=pd.concat([h-l,(h-cl.shift()).abs(),(l-cl.shift()).abs()],axis=1).max(axis=1)
    d["atr"]=tr.rolling(14).mean(); d["ema200"]=cl.ewm(span=200,adjust=False).mean()
    return d.dropna()
def senal(d): return ((d.close>d.high.rolling(200).max().shift())&(d.close>d.ema200)).to_numpy().astype(int)
def sim(d,lados,sl=1.5,trail=6.0,mh=120):
    o,h,l,c=d.open.to_numpy(),d.high.to_numpy(),d.low.to_numpy(),d.close.to_numpy()
    atr,sp=d.atr.to_numpy(),d.spread.to_numpy(); n=len(d); rs=[]; i=1
    while i<n-1:
        if lados[i-1]<=0 or atr[i-1]<=0: i+=1; continue
        ent=o[i]; a0=atr[i-1]; rpx=sl*a0
        if rpx<=0: i+=1; continue
        stop=ent-rpx; pico=ent; res=None; j=i
        for j in range(i,min(i+mh,n)):
            if l[j]<=stop: res=(stop-ent)/rpx; break
            pico=max(pico,h[j]); stop=max(stop,pico-trail*a0)
        if res is None: res=(c[j]-ent)/rpx
        rs.append(res-sp[i]/rpx); i=j+1
    return rs
rng=np.random.default_rng(47)
NUEVOS=["SILVER","US500","ETHUSD"]; YA=["BTCUSD","XAUUSD","NAS100"]
print(f"{'instrumento':11} {'años':>5} {'n':>5} {'PF':>6} {'acierto':>8} {'R medio':>8} {'caída':>7} {'racha':>6} {'t':>6} {'percentil azar':>15}")
for sym in YA+NUEVOS:
    d=carga(sym); lados=senal(d); m=met(sim(d,lados)); n=len(d)
    if m["n"]<40: print(f"{sym:11} muestra insuficiente ({m['n']})"); continue
    val=np.where((d.close>d.ema200).to_numpy())[0]; val=val[(val>1)&(val<n-1)]
    ms=[]
    for _ in range(400):
        pick=rng.choice(val,size=min(len(val),int(m["n"]*2.0)),replace=False)
        az=np.zeros(n,dtype=int); az[pick]=1
        ms.append(met(sim(d,az))["r"])
    pct=100*(np.array(ms)<m["r"]).mean()
    marca="  <- NUEVO" if sym in NUEVOS else ""
    print(f"{sym:11} {(d.index[-1]-d.index[0]).days/365:>5.1f} {m['n']:>5} {m['pf']:>6.2f} {m['win']:>7.1f}% "
          f"{m['r']:>+8.3f} {m['dd']:>7.1f} {m['racha']:>6} {m['t']:>+6.2f} {pct:>14.0f}%{marca}")
