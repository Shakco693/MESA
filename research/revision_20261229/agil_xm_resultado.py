import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from agil_xm_senales import *; from agil_hipotesis import sim
f=lambda r:" ".join(f"{k} {float(v):g}" for k,v in met(r).items()) if len(r) else "n 0"
def prep(s):
    m,h,h4,d1=datos(s); dia=m.index.normalize(); wd=pd.Series(dia).shift().dt.day_of_week.to_numpy(); ch=np.r_[False,dia[1:]!=dia[:-1]]; noc=np.cumsum(np.where(ch,np.where(wd==SW[s][2],3.,1.),0.))
    return m,h,[m[x].to_numpy(float) for x in O4]+[m.sp.to_numpy(float),noc.astype(float)]
if __name__=="__main__":
    for s in("GOLD","US100Cash"):
        m,h,ar=prep(s); q=pd.read_parquet(f"sigxm_{s}.parquet"); t=sim(ar,s,q); y=m.index[t[:,0].astype(int)]; R=t[:,2]
        print(s,"TODO",f(R)); print("  spread x1.5",f(sim(ar,s,q,1.5)[:,2]))
        for a,b in((("2022"),"2024-01-01"),("2024-01-01","2025-06-01"),("2025-06-01","2027")): k=(y>=pd.Timestamp(a))&(y<pd.Timestamp(b)); print("  ",a,b,f(R[k]))
        print("   por año",{int(Y):round(float(R[y.year==Y].sum()),1) for Y in sorted(set(y.year))}); print("   compras",f(R[t[:,1]>0]),"| ventas",f(R[t[:,1]<0]))
        # azar: mismas distancias y mismo lado, hora desplazada al azar entre velas con spread y sesion iguales (misma hora del dia)
        rng=np.random.default_rng(7); H=(m.index.hour*4+m.index.minute//15).to_numpy(); idx={k:np.flatnonzero((H==k)&(np.arange(len(m))>400)&(np.arange(len(m))<len(m)-2)) for k in range(96)}
        q0=pd.DataFrame(dict(i=t[:,0].astype(int),lado=t[:,1].astype(int))); q0=q0.merge(q[["i","dsl","atrh1"]],on="i"); px=ar[0]; Z=[]
        for _ in range(300):
            w=q0.copy(); n=np.array([rng.choice(idx[H[i]]) for i in q0.i]); fz=px[n]/px[q0.i]; w["i"]=n; w["dsl"]*=fz; w["atrh1"]*=fz; Z.append(sim(ar,s,w.sort_values("i"))[:,2].mean())
        print("   percentil frente al azar",round(100*np.mean(np.array(Z)<R.mean()),1),"media azar",round(np.mean(Z),3),flush=True)
