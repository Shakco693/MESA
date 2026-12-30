import os, sys, numpy as np, pandas as pd, numba as nb
B=os.environ["MESA_VELAS"].rstrip("/") + "/"   # carpeta con SIMBOLO_H1.parquet y _M5.parquet de XM
# swap por noche como fraccion del precio, de data/specs_instrumentos.json (dic-2026); triple: dia de la semana del servidor
SW={"BTCUSD":(17.2915/46474.45,11.5277/46474.45,-1),"GOLD":(.7475/3794.6,-.1653/3794.6,2),"US100Cash":(4.87/26887.5,-.65/26887.5,4)}
def desde_h1(srv):
    """Primer instante con H1 de verdad: XM rellena los años viejos con UNA vela por día dentro del archivo H1."""
    n=srv.dt.to_period("M").value_counts().sort_index(); malos=n[(n<300)&(n.index<n.index[-1])]
    return srv.iloc[0] if malos.empty else (malos.index[-1]+1).to_timestamp()
def carga(s,recorta=True):
    d=pd.read_parquet(B+f"{s}_H1.parquet")
    d["srv"]=pd.to_datetime(d.server_epoch,unit="s"); d=d.sort_values("srv").reset_index(drop=True)
    if recorta: d=d[d.srv>=desde_h1(d.srv)].reset_index(drop=True)
    sp=d.spread*0.01; piso=(sp/d.close)[d.srv>="2025-01-01"].median()
    d["sp"]=np.maximum(sp,piso*d.close); d["sp0"]=sp
    h,l,c=d.high,d.low,d.close
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    d["atr"]=tr.rolling(14).mean(); d["atrw"]=tr.ewm(alpha=1/14,adjust=False).mean()
    dia=d.srv.dt.normalize(); wd=dia.dt.dayofweek.to_numpy(); t3=SW[s][2]
    cambio=(dia!=dia.shift()).to_numpy(); prev=dia.shift().dt.dayofweek.to_numpy()
    n=np.where(cambio,np.where((prev==t3),3.,1.),0.)
    if t3<0: n=np.where(cambio,(dia-dia.shift()).dt.days.fillna(0).clip(0,5),0.)
    n[0]=0; d["noches"]=np.cumsum(n)
    return d
@nb.njit(cache=True)
def salida(o,h,l,c,sp,noc,i,lado,atr,dsl,tpd,trail,be_r,be_b,mh,sl_s,sl_c,kspread,kswap):
    # entrada en la apertura de la vela i; orden conservador: el SL se mira antes que el TP y que el trailing
    n=len(o); e=o[i]; st=e-lado*dsl; best=e; j=i; px=np.nan
    while j<min(i+mh,n):
        if lado*(o[j]-st)<=0: px=o[j]; break
        if (l[j]<=st if lado>0 else h[j]>=st): px=st; break
        tp=e+lado*tpd
        if (h[j]>=tp if lado>0 else l[j]<=tp): px=tp; break
        best=max(best,h[j]) if lado>0 else min(best,l[j])
        ns=best-lado*trail*atr
        if be_r>0 and lado*(best-e)/dsl>=be_r:
            b=e+lado*be_b*dsl; ns=max(ns,b) if lado>0 else min(ns,b)
        st=max(st,ns) if lado>0 else min(st,ns)
        j+=1
    if np.isnan(px): j=min(i+mh,n)-1; px=c[j]
    sw=(sl_s if lado>0 else sl_c)*e*(noc[j]-noc[i])
    return (lado*(px-e)-kspread*sp[i]-kswap*sw)/dsl, j
@nb.njit(cache=True)
def todas(o,h,l,c,sp,noc,atr,ok,k,mult_sl,tp_sl,trail,be_r,be_b,mh,ss,sc,ks,kw,lado):
    n=len(o); R=np.full(n,np.nan); X=np.zeros(n,np.int64)
    for i in range(1,n-1):
        a=atr[i-1]
        if not(a>0): continue
        R[i],X[i]=salida(o,h,l,c,sp,noc,i,lado,a,mult_sl*a,tp_sl*mult_sl*a,trail,be_r,be_b,mh,ss,sc,ks,kw)
    return R,X
@nb.njit(cache=True)
def cartera(ent,lad,RL,XL,RS,XS):
    out=np.empty(len(ent)); idx=np.empty(len(ent),np.int64); m=0; lib=-1
    for q in range(len(ent)):
        i=ent[q]
        if i<=lib: continue
        r=RL[i] if lad[q]>0 else RS[i]
        if np.isnan(r): continue
        out[m]=r; idx[m]=q; m+=1; lib=XL[i] if lad[q]>0 else XS[i]
    return out[:m],idx[:m]
def met(r):
    if len(r)<2: return dict(n=len(r))
    e=np.cumsum(r); dd=(np.maximum.accumulate(np.r_[0,e])[1:]-e).max(); p=-r[r<0].sum()
    return dict(n=len(r),PF=round(r[r>0].sum()/p,2) if p>0 else 99,R=round(r.mean(),3),tot=round(r.sum(),1),t=round(r.mean()/r.std(ddof=1)*len(r)**.5,2),DD=round(dd,1))
def senales(d,s,fam):
    c,h,l,o=d.close,d.high,d.low,d.open; hu=d.time_utc.dt.hour
    if fam=="DON":
        n={"BTCUSD":200,"GOLD":200,"US100Cash":150}[s]; mx=h.rolling(n).max().shift()
        if s=="GOLD":
            g=c.groupby(d.srv.dt.normalize()).last(); e=g.ewm(span=200,adjust=False).mean(); b=(g>e).shift().fillna(False).astype(bool)
            reg=d.srv.dt.normalize().map(b).astype(bool)
        else: reg=c>c.ewm(span=200,adjust=False).mean()
        reg&=(d.sp0/d.atr<=.12)
        return ((c>mx)&reg),pd.Series(False,d.index),reg,pd.Series(False,d.index),d.atr,dict(m=1.5,tp=8.,tr=6.,be=0.,bb=0.,mh=120)
    if fam=="MOM":
        e=c.ewm(span=100,adjust=False).mean(); a=d.atr; mx=h.rolling(30).max().shift(); mn=l.rolling(30).min().shift(); f=2.2*a>=4*d.sp0
        if s=="GOLD": f&=~hu.isin([20,21,22,23])
        L=(c>mx)&(c>e)&((c-mx)/a<=2)&f; S=(c<mn)&(c<e)&((mn-c)/a<=2)&f; rs=(c<e)&f
        if s!="BTCUSD": S&=False; rs&=False
        return L,S,(c>e)&f,rs,a,dict(m=2.2,tp=12.,tr=6.,be=1.5,bb=.1,mh=168)
    if fam=="ORB":
        e=c.ewm(span=100,adjust=False).mean(); a=d.atr; dia=d.time_utc.dt.normalize(); asia=h.where(hu<=6)
        ah=asia.groupby(dia).transform("max"); na=asia.notna().groupby(dia).transform("sum"); f=hu.between(7,11)&(na>=4)&(1.5*a>=4*d.sp0)
        L=(c>ah)&(c>e)&((c-ah)/a<=2)&f; L&=~L.astype(int).groupby(dia).cumsum().gt(1)
        Z=pd.Series(False,d.index); return L,Z,(c>e)&f,Z,a,dict(m=1.5,tp=12.,tr=6.,be=1.5,bb=.1,mh=24)
    if fam=="SQZ":
        a=d.atrw; m=c.rolling(20).mean(); w=4*c.rolling(20).std()/m; comp=(w<w.rolling(50).median()).shift().fillna(False).astype(bool)
        mx=h.rolling(12).max().shift(); mn=l.rolling(12).min().shift()
        # H4 cerrada: ADX14 y EMA20/50
        b=d.srv.dt.floor("4h"); g=d.groupby(b).agg(high=("high","max"),low=("low","min"),close=("close","last")); H,LL,C=g.high,g.low,g.close
        tr=pd.concat([H-LL,(H-C.shift()).abs(),(LL-C.shift()).abs()],axis=1).max(axis=1); u=H.diff(); v=-LL.diff(); W=lambda x:x.ewm(alpha=1/14,adjust=False).mean()
        pdi=W(u.where((u>v)&(u>0),0.))/W(tr); mdi=W(v.where((v>u)&(v>0),0.))/W(tr); adx=W(100*(pdi-mdi).abs()/(pdi+mdi)).fillna(0)
        E=lambda n:C.ewm(span=n,adjust=False).mean(); dr=pd.Series(np.where(adx>=20,np.sign(E(20)-E(50)),0),g.index)
        cerr=((d.srv.dt.hour%4)==3); dh=pd.Series(np.where(cerr,b.map(dr),b.map(dr.shift())),d.index)
        L=comp&(c>mx)&(c>o)&((c-mx)/a<=2)&(dh!=-1); S=comp&(c<mn)&(c<o)&((mn-c)/a<=2)&(dh!=1)
        return L,S,comp&(dh!=-1),comp&(dh!=1),a,dict(m=2.2,tp=12.,tr=5.5,be=1.5,bb=.1,mh=168)
def prepara(d,s,fam,ks=1.,kw=1.,extra=None):
    L,S,rl,rs,a,p=senales(d,s,fam); p={**p,**(extra or {})}
    ar=[d[x].to_numpy(float) for x in("open","high","low","close","sp","noches")]; ss,sc,_=SW[s]
    f=lambda lado: todas(*ar,a.to_numpy(float),np.ones(1),0.,p["m"],p["tp"],p["tr"],p["be"],p["bb"],p["mh"],ss,sc,ks,kw,lado)
    RL,XL=f(1); RS,XS=f(-1); q=lambda x:np.flatnonzero(np.asarray(x,bool))+1
    return q(L),q(S),q(rl),q(rs),(RL,XL,RS,XS)
def corre(sl,ss,T,desde=0,n=10**9):
    e=np.r_[sl,ss]; la=np.r_[np.ones(len(sl),np.int64),-np.ones(len(ss),np.int64)]; k=(e>=desde)&(e<n-1); e,la=e[k],la[k]; z=np.argsort(e,kind="stable"); e,la=e[z],la[z]
    r,ix=cartera(e,la,*T); return r,e[ix],la[ix]
def azar(rl,rs,T,nl,ns,N,rng,desde,n):
    out=[]; rl=rl[(rl>=desde)&(rl<n-1)]; rs=rs[(rs>=desde)&(rs<n-1)]
    for _ in range(N):
        # se sortean con holgura y se recorta: mismas operaciones por lado que la estrategia
        a=rng.choice(rl,min(len(rl),nl),replace=False) if nl else rl[:0]; b=rng.choice(rs,min(len(rs),ns),replace=False) if ns else rs[:0]
        r,_,_=corre(a,b,T,desde,n); out.append(r.mean())
    return np.array(out)
