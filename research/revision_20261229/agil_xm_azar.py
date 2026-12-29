import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from agil_xm_senales import *
rng=np.random.default_rng(4)
for s in(sys.argv[1],):
    m,h,h4,d1=datos(s); q=pd.read_parquet(f"sigxm_{s}.parquet"); dia=m.index.normalize(); n=len(m); wd=pd.Series(dia).shift().dt.day_of_week.to_numpy(); ch=np.r_[False,dia[1:]!=dia[:-1]]; noc=np.cumsum(np.where(ch,np.where((wd==SW[s][2]),3.,1.),0.))
    ar=[m[x].to_numpy(float) for x in O4]+[m.sp.to_numpy(float),noc.astype(float)]
    tr=pd.concat([h.high-h.low,(h.high-h.close.shift()).abs(),(h.low-h.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean(); eh=lambda k:h.close.ewm(span=k,adjust=False).mean()
    al=lambda x,df,dt:x.set_axis(df.index+dt).reindex(m.index,method="ffill").to_numpy()
    H1=pd.Timedelta(hours=1); A=al(tr,h,H1); bias=al(np.sign(eh(20)-eh(50)),h,H1); e4=lambda k:h4.close.ewm(span=k,adjust=False).mean(); r4=al(np.sign(e4(50)-e4(200)),h4,4*H1)
    hu=pd.DatetimeIndex(m.utc).hour; okh=np.ones(n,bool)
    if s=="GOLD": okh=~np.isin(hu,[21,22])
    def sim(ent,la,dsl,atr,kw=1.,ks=1.):
        out=[];lib=-1
        for i,l,x,a in zip(ent,la,dsl,atr):
            if i<=lib or not a>0: continue
            r,j=salida(*ar,i,l,a,x,12*x,5.,2.,.15,100000,SW[s][0],SW[s][1],ks,kw); out.append((i,l,r,j)); lib=j
        return np.array(out)
    t0=sim(q.i,q.lado,q.dsl,q.atrh1,0.); t=sim(q.i,q.lado,q.dsl,q.atrh1); fin=int(q.i.max()); ini=int(q.i.min())
    f=lambda r:str(met(r)).replace("np.float64","")
    print("##",s,m.index[ini].date(),m.index[-1].date()); print(" sin swap",f(t0[:,2])); print(" NETO    ",f(t[:,2])," horas medias",round((t[:,3]-t[:,0]).mean()/4,1))
    y=m.index.year.to_numpy()[t[:,0].astype(int)]; print(" por año",{int(a):round(float(t[y==a,2].sum()),1) for a in np.unique(y)}," compras",f(t[t[:,1]>0,2])," ventas",f(t[t[:,1]<0,2]))
    P=dict(zip(q.i,q.patron)); pa=np.array([P[int(i)] for i in t[:,0]]); print(" patrones",{p:f(t[pa==p,2]) for p in np.unique(pa)})
    base=np.arange(ini,fin); L=base[(bias[base]>0)&(r4[base]>=0)&okh[base]]; Sx=base[(bias[base]<0)&(r4[base]<=0)&okh[base]]; nl,ns=int((q.lado>0).sum()),int((q.lado<0).sum()); az=[]
    for _ in range(300):
        e=np.r_[rng.choice(L,min(nl,len(L)),False),rng.choice(Sx,min(ns,len(Sx)),False) if ns else []].astype(int); l=np.r_[np.ones(min(nl,len(L)),int),-np.ones(len(e)-min(nl,len(L)),int)]; k=np.argsort(e); e,l=e[k],l[k]
        az.append(sim(e,l,np.maximum(1.5*A[e],5*ar[4][e]),A[e])[:,2].mean())
    az=np.array(az); print(" azar media",round(az.mean(),3),"percentil",round((az<t[:,2].mean()).mean()*100,1),flush=True)
