from agil_hipotesis import *
sw.SIMBOLOS=("GOLD",)
def tr_(a):
    ii,=a; out=[]
    for i in ii:
        T=m.index[i]+pd.Timedelta(minutes=15); kh=h.index.searchsorted(T-W,"right"); g,_=sw.evaluar(m[O4].iloc[i-399:i+1],h.iloc[max(0,kh-900):kh],float(m.open.iloc[i+1]),float(m.sp.iloc[i+1]),"GOLD",set())
        if g: out.append((i+1,g.lado,"SWEEP",abs(g.entrada-g.stop)+(float(m.sp.iloc[i+1]) if g.lado>0 else 0),g.atr_m15))
    return out
m,h,ar=prep("GOLD",datos("GOLD") if len(sys.argv)<2 else None); sh,sl=m.high.rolling(20).max().shift(),m.low.rolling(20).min().shift(); ii=[i for i in np.flatnonzero((m.high>sh)|(m.low<sl)) if 400<i<len(m)-2]
if __name__=="__main__":
    with mp.get_context("fork").Pool(8) as p: S=sorted(sum(p.map(tr_,[(ii[k::64],) for k in range(64)]),[]))
    q=pd.DataFrame(S,columns=["i","lado","patron","dsl","atrh1"]); q.to_parquet("sig_SWEEP.parquet"); f=lambda r:" ".join(f"{k} {float(v):g}" for k,v in met(r).items())
    # el trailing vivo solo empieza en +1,5R; aqui se aplica desde el principio salvo que quede bajo el SL inicial
    t=sim(ar,"GOLD",q,mh=192,be=1.5,bb=.05,tr=2.5); print("SWEEP GOLD",len(q),"señales |",f(t[:,2]),"| spread x1.5",f(sim(ar,"GOLD",q,1.5,192,1.5,.05,2.5)[:,2]),"| compras",f(t[t[:,1]>0,2]),"| ventas",f(t[t[:,1]<0,2]))
