
import sys,io,contextlib,pickle
sys.path.insert(0,'/workspace/aprender_ganadoras')
import numpy as np,pandas as pd
with contextlib.redirect_stdout(io.StringIO()):
  import mesa_trades as mt
p=mt.p
T=pd.read_pickle('/workspace/aprender_ganadoras/mesa_feat.pkl')
BAL=81495.5
T['pct']=np.where(T.q=='A+',.25,.15)
def ev(g,col='R'):
  g=g.sort_values('exit');u=(g[col]*BAL/100*g.pct).values
  day=(g.exit-pd.Timedelta(hours=6)).dt.floor('D');dd=pd.Series(u,index=day.values).groupby(level=0).sum()
  cal=pd.date_range(day.min(),day.max(),freq='D')
  eq=np.r_[0,np.cumsum(u)]
  return dict(n=len(u),usd=round(u.sum()),pf=round(u[u>0].sum()/-u[u<0].sum(),2),dd=round(np.max(np.maximum.accumulate(eq)-eq)),
   gol=int((u>100).sum()),green_act=round((dd>0).mean()*100,1),green_cal=round((dd>0).sum()/len(cal)*100,1),tpd=round(len(u)/len(cal),2))
# validate R path
out=[]
chk=[]
for s in T.sym.unique():
  d=p.H[s]['d'];f=p.H[s]['f']
  o=d.open.values;c=d.close.values;h=d.high.values;l=d.low.values;sp=d.spread_usd.values;tm=pd.to_datetime(d.time.values) if 'time' in d else pd.to_datetime(d.index)
  A=f.h_a.values
  for idx,r in T[T.sym==s].iterrows():
    e=o[r.i+1];dist=1.5*A[r.i]
    seg=slice(r.i+1,r.ex+1)
    if r.R<=-0.99:
      adv=(e-l[seg].min()) if r.side>0 else (h[seg].max()-e)
      chk.append(adv/dist)
    out.append((idx,e,dist))
print('stop-hit adverse/dist median',np.median(chk),np.percentile(chk,[10,90]))

