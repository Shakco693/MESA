"""¿Alguno de los rasgos que el BRAIN mineo anade valor a DON? Se prueban como FILTROS sobre la familia
ya validada, con IS/OOS en los tres instrumentos. Prior escéptico: el propio BRAIN concluyo
'0 filters add value; 7 hurt'. Solo se adopta lo que mejore FUERA de muestra en >=2 de 3."""
import sys, sqlite3
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
DB="C:/Users/Shaken/Documents/Miniverso/BRAIN/quant_lab/market.db"
IS=0.65
def met(rs):
    if not rs: return dict(n=0,pf=0,r=0,total=0,dd=0,t=0,win=0)
    a=np.array(rs); g,p=a[a>0].sum(),-a[a<0].sum(); eq=np.cumsum(a)
    dd=float((np.maximum.accumulate(np.concatenate([[0.0],eq]))[1:]-eq).max())
    sd=a.std(ddof=1) if len(a)>1 else 0
    return dict(n=len(a),pf=float(g/p) if p>0 else float("inf"),r=float(a.mean()),total=float(a.sum()),
                dd=dd,t=float(a.mean()/sd*np.sqrt(len(a))) if sd>0 else 0.0,win=float((a>0).mean()*100))
def carga(sym,punto=0.01):
    c=sqlite3.connect("file:"+DB+"?mode=ro",uri=True)
    d=pd.read_sql("select ts,open,high,low,close,spread from bars where symbol=? and tf='H1' order by ts",c,params=(sym,)); c.close()
    d["time"]=pd.to_datetime(d.ts,unit="s" if d.ts.iloc[0]<1e11 else "ms"); d=d.set_index("time").drop(columns=["ts"])
    d["spread"]=d["spread"].fillna(d["spread"].median())*punto
    h,l,cl=d.high,d.low,d.close
    tr=pd.concat([h-l,(h-cl.shift()).abs(),(l-cl.shift()).abs()],axis=1).max(axis=1)
    d["atr"]=tr.rolling(14).mean(); d["atr100"]=tr.rolling(100).mean()
    d["ema50"]=cl.ewm(span=50,adjust=False).mean(); d["ema200"]=cl.ewm(span=200,adjust=False).mean()
    # rasgos que el BRAIN mineo
    d["ema50_slope"]=(d.ema50-d.ema50.shift(20))/d.atr                      # pendiente en ATR
    lo50,hi50=l.rolling(50).min(),h.rolling(50).max()
    d["pos_in_range50"]=(cl-lo50)/(hi50-lo50).replace(0,np.nan)             # 0=suelo 1=techo
    d["er20"]=(cl-cl.shift(20)).abs()/cl.diff().abs().rolling(20).sum().replace(0,np.nan)  # eficiencia
    d["ret_atr_5"]=(cl-cl.shift(5))/d.atr
    d["vol_ratio"]=d.atr/d.atr100
    d["hora"]=d.index.hour
    return d.dropna()
def base(d):
    alto=d.high.rolling(200).max().shift()
    return ((d.close>alto)&(d.close>d.ema200)).to_numpy()
FILTROS={
 "(sin filtro)":        lambda d: np.ones(len(d),bool),
 "ema50_slope alto":    lambda d: (d.ema50_slope>d.ema50_slope.rolling(500).median()).to_numpy(),
 "pos_in_range50 alto": lambda d: (d.pos_in_range50>0.8).to_numpy(),
 "er20 alto":           lambda d: (d.er20>d.er20.rolling(500).median()).to_numpy(),
 "ret_atr_5 alto":      lambda d: (d.ret_atr_5>d.ret_atr_5.rolling(500).median()).to_numpy(),
 "vol_ratio alto":      lambda d: (d.vol_ratio>1.2).to_numpy(),
 "sesión Londres":      lambda d: ((d.hora>=8)&(d.hora<16)).to_numpy(),
 "sesión NY":           lambda d: ((d.hora>=16)&(d.hora<24)).to_numpy(),
}
def sim(d,lados,sl_atr=1.5,trail=6.0,max_hold=120):
    o,h,l,c=d.open.to_numpy(),d.high.to_numpy(),d.low.to_numpy(),d.close.to_numpy()
    atr,sp=d.atr.to_numpy(),d.spread.to_numpy(); n=len(d); rs=[]; i=1
    while i<n-1:
        if lados[i-1]<=0 or atr[i-1]<=0: i+=1; continue
        ent=o[i]; a0=atr[i-1]; rpx=sl_atr*a0
        if rpx<=0: i+=1; continue
        stop=ent-rpx; pico=ent; res=None; j=i
        for j in range(i,min(i+max_hold,n)):
            if l[j]<=stop: res=(stop-ent)/rpx; break
            pico=max(pico,h[j]); stop=max(stop,pico-trail*a0)
        if res is None: res=(c[j]-ent)/rpx
        rs.append(res-sp[i]/rpx); i=j+1
    return rs
D={"BTCUSD":carga("BTCUSD"),"GOLD":carga("XAUUSD"),"NASDAQ":carga("NAS100")}
print(f"{'filtro':22} | " + " | ".join(f"{s:^30}" for s in D))
print(f"{'':22} | " + " | ".join(f"{'n':>5} {'PF IS':>6} {'PF OOS':>7} {'t OOS':>7}" for _ in D))
res={}
for nom,f in FILTROS.items():
    cel=[]
    for sym,d in D.items():
        lados=(base(d)&f(d)).astype(int)
        k=int(len(d)*IS)
        a=met(sim(d.iloc[:k],lados[:k])); b=met(sim(d.iloc[k:],lados[k:]))
        res.setdefault(nom,{})[sym]=(a,b)
        cel.append(f"{b['n']:>5} {a['pf']:>6.2f} {b['pf']:>7.2f} {b['t']:>+7.2f}")
    print(f"{nom:22} | " + " | ".join(cel))
print()
b0={s:res["(sin filtro)"][s][1] for s in D}
print("¿mejora el PF FUERA de muestra respecto a no filtrar?")
for nom in FILTROS:
    if nom=="(sin filtro)": continue
    mej=[s for s in D if res[nom][s][1]["pf"]>b0[s]["pf"] and res[nom][s][1]["n"]>=40]
    print(f"   {nom:22} mejora en {len(mej)}/3  {mej if mej else ''}")
