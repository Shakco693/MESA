
exec(open('/workspace/ganadoras_manual_20261229/h_common.py').read())
T=T.reset_index(drop=True)
def giveback(act,g):
  R2=T.R.copy()
  for s in T.sym.unique():
    d=p.H[s]['d'];f=p.H[s]['f'];o=d.open.values;c=d.close.values;hi=d.high.values;lo=d.low.values;sp=d.spread_usd.values;A=f.h_a.values
    for idx,r in T[T.sym==s].iterrows():
      e=o[r.i+1];dist=1.5*A[r.i];mfe=0
      for k in range(r.i+1,r.ex):
        fav=(hi[k]-e) if r.side>0 else (e-lo[k]);mfe=max(mfe,fav/dist)
        rc=r.side*(c[k]-e)/dist-sp[k]/dist
        if mfe>=act and rc<=mfe*(1-g):
          if rc>R2[idx] or True: R2[idx]=max(rc,-1.0)
          break
  return R2
rows=[]
for part in ['IS','OOS']: rows.append(('base',part,ev(T[T.part==part])))
for act in [1.0,1.2]:
  for g in [0.35,0.5]:
    T['Rg']=giveback(act,g)
    for part in ['IS','OOS']: rows.append((f'H3 giveback act{act} g{g}',part,ev(T[T.part==part],'Rg')))
for n,pa,e in rows: print(n.ljust(28),pa,e)

