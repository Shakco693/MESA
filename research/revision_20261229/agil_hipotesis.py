"""Hipotesis fijadas antes de medir: (a) solo PULLBACK, (b) solo calidad H1 fuerte (ADX>=25), (c) coste <=10 % del SL. IS 2021-23, OOS 2024-26."""
from agil_senales import *
from mesa.indicators import adx
W=pd.Timedelta(hours=1)
def prep(s,D=None):
    m,h,h4,d1=D or datos(s); dia=m.index.normalize(); wd=pd.Series(dia).shift().dt.day_of_week.to_numpy(); ch=np.r_[False,dia[1:]!=dia[:-1]]; noc=np.cumsum(np.where(ch,np.where(wd==SW[s][2],3.,1.),0.))
    return m,h,[m[x].to_numpy(float) for x in O4]+[m.sp.to_numpy(float),noc.astype(float)]
def sim(ar,s,q,ks=1.,mh=100000,be=2.,bb=.15,tr=5.):
    out=[];lib=-1
    for i,l,x,a in zip(q.i,q.lado,q.dsl,q.atrh1):
        if i<=lib or not a>0: continue
        r,j=salida(*ar,i,l,a,x,12*x,tr,be,bb,mh,SW[s][0],SW[s][1],ks,1.); out.append((i,l,r,j)); lib=j
    return np.array(out)
if __name__=="__main__":
    f=lambda r:" ".join(f"{k} {float(v):g}" for k,v in met(r).items())
    for s in sys.argv[1:]:
        m,h,ar=prep(s); q=pd.read_parquet(f"sig_{s}.parquet"); ax=adx(h,14).set_axis(h.index+W).reindex(m.index,method="ffill").to_numpy(); y=m.index.year.to_numpy()
        V={"base":np.ones(len(q),bool),"a solo PULLBACK":(q.patron=="PULLBACK_M15").to_numpy(),"b ADX H1>=25":ax[q.i-1]>=25,"c spread<=10% SL":(ar[4][q.i]/q.dsl<=.10).to_numpy()}
        for n,k in V.items():
            t=sim(ar,s,q[k]); yy=y[t[:,0].astype(int)]; print(f"{s} {n:17} IS {f(t[yy<2024,2])} | OOS {f(t[yy>=2024,2])}",flush=True)
