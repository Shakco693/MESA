from agil_hipotesis import *
m,h,ar=prep("GOLD"); q=pd.read_parquet("sig_SWEEP.parquet"); o,hi,lo,c,sp,noc=ar; n=len(o); f=lambda r:" ".join(f"{k} {float(v):g}" for k,v in met(r).items())
def run(ks):
    out=[];lib=-1
    for i,l,x,a in zip(q.i,q.lado,q.dsl,q.atrh1):
        if i<=lib: continue
        e=o[i];st=e-l*x;best=e;px=None;be=False
        for j in range(i,min(i+192,n)):
            if l*(o[j]-st)<=0: px=o[j];break
            if (lo[j]<=st if l>0 else hi[j]>=st): px=st;break
            if (hi[j]>=e+12*x if l>0 else lo[j]<=e-12*x): px=e+l*12*x;break
            best=max(best,hi[j]) if l>0 else min(best,lo[j]); be=be or l*(best-e)/x>=1.5
            if be: s2=(max if l>0 else min)(e+l*.05*x,best-l*2.5*a); st=max(st,s2) if l>0 else min(st,s2)
        if px is None: px=c[j]
        sw_=(SW["GOLD"][0] if l>0 else SW["GOLD"][1])*e*(noc[j]-noc[i]); out.append((l*(px-e)-ks*sp[i]-sw_)/x); lib=j
    return np.array(out)
print("SWEEP salida exacta",f(run(1)),"| spread x1.5",f(run(1.5)))
