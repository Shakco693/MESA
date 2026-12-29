import json,glob,pandas as pd,numpy as np
for f in sorted(glob.glob('/workspace/rentab_mesa/h1_*.json')):
  a=pd.DataFrame(json.load(open(f)))
  if a.empty: print(f,'0');continue
  a['t']=pd.to_datetime(a.t);sp=a.t.quantile(.7)
  out=[]
  for nm,b in [('IS',a[a.t<sp]),('OOS',a[a.t>=sp]),('2026H2',a[a.t>='2026-07-01'])]:
    x=b.R.values;g=x[x>0].sum();l=-x[x<0].sum();eq=np.cumsum(x);dd=(np.maximum.accumulate(eq)-eq).max() if len(x) else 0
    days=(b.t.max()-b.t.min()).days or 1
    out.append('%s n=%d t/d=%.2f PF=%.2f R=%+.1f DD=%.1f wr=%.0f%% g3=%d'%(nm,len(x),len(x)/days,g/l if l else 99,x.sum(),dd,(x>0).mean()*100,(x>=3).sum()))
  print(f.split('/')[-1],'split',sp.date(),'|',' | '.join(out))
