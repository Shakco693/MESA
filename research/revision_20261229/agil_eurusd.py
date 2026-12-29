"""AGIL en EURUSD con su salida real (perfil M15): de-risk 1R, parcial 40 % y BE a 1,4R, runner 4,5R, cierre a las 2 h sin avance.
Dos ordenes dentro de cada vela: pesimista (stop antes que avance) y optimista (avance antes que stop). La verdad esta entre ambos."""
from agil_xm_resultado import *
s="EURUSD"; m,h,ar=prep(s); o,hi,lo,c,sp,noc=ar; n=len(o); q=pd.read_parquet("sigxm_EURUSD.parquet")
e8,e20=(m.close.ewm(span=k,adjust=False).mean().to_numpy() for k in(8,20)); at=ag.calc_atr(m[O4],14).to_numpy(); RR_=float(ag.RR_OBJETIVO)
def una(i,l,x,opt,ks):
    e=o[i]; sl=-1.; tp=RR_; par=False; der=False; mx=0.; g=0.; peso=1.; cm=ks*sp[i]/x; sw_=(SW[s][0] if l>0 else SW[s][1])*e/x; R=lambda p:l*(p-e)/x
    for j in range(i,min(i+2000,n)):
        a,b=(R(hi[j]),R(lo[j])) if l>0 else (R(lo[j]),R(hi[j]))      # a = a favor, b = en contra
        def fin(r): return g+peso*r-cm-sw_*(noc[j]-noc[i])*peso
        if R(o[j])<=sl: return fin(R(o[j])),j
        def avanza():
            nonlocal sl,tp,par,der,mx,g,peso
            mx=max(mx,a)
            if not der and a>=1.: sl=max(sl,-.35); der=True
            if not par and a>=1.4: g+=.4*1.4; peso=.6; par=True; sl=max(sl,.15); tp=max(tp,4.5)
            if par:
                for u,v in ag.PROFIT_LOCK_ESCALONES:
                    if mx>=u: sl=max(sl,v)
        if not opt and b<=sl: return fin(sl),j
        antes=sl; avanza()
        if a>=tp: return fin(tp),j
        if opt and b<=antes: return fin(antes),j
        if R(c[j])<=sl: return fin(sl),j
        if par and j>=60:
            w=slice(j-2,j+1)
            k=(min(e20[j]-.3*at[j],lo[w].min()-.15*at[j]) if l>0 else max(e20[j]+.3*at[j],hi[w].max()+.15*at[j]))
            if 0<=R(k)<R(c[j]): sl=max(sl,R(k))
            if l*(c[j]-e8[j])<0:
                k=(lo[j]-.05*at[j]) if l>0 else (hi[j]+.05*at[j])
                if 0<=R(k)<R(c[j]): sl=max(sl,R(k))
        if not par and j-i+1>=8 and R(c[j])<.4: return fin(R(c[j])),j
    return fin(R(c[j])),j
def corre_(opt,ks=1.):
    out=[];lib=-1
    for i,l,x in zip(q.i,q.lado,q.dsl):
        if i<=lib: continue
        r,j=una(i,l,x,opt,ks); out.append((i,l,r,j)); lib=j
    return np.array(out)
print("spread medio en R",round(float((sp[q.i]/q.dsl).median()),3),"RR",RR_)
for et,op in(("pesimista",0),("optimista",1)):
    t=corre_(op); y=m.index.year.to_numpy()[t[:,0].astype(int)]; print("EURUSD",et,f(t[:,2]),"| por año",{int(a):round(float(t[y==a,2].sum())) for a in np.unique(y)})
print("optimista sin spread ni swap~",f(corre_(1,0.)[:,2]))
