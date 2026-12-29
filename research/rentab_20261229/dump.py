import sys
sys.path.insert(0,'/workspace/cierre_positivo');sys.path.insert(0,'/workspace/mesa_blocks')
import os;os.chdir('/workspace/cierre_positivo')
from lab2 import *
p=Lab2()
p.setcfg({})
out=[]
for part in ['IS','OOS']:
  rows=p.portfolio(part)
  for q in rows:
    s=q['sym'];o=p.H[s];f=o['f'];d=o['d'];i=q['i']
    c=d.close.values;a=f['h_a'].values
    out.append(dict(sym=s,part=part,i=i,entry=q['entry'],exit=q['exit'],R=q['R'],usd=q['usd'],p_usd=q.get('p_usd'),side=q['side'],pat=q['pat'],qual=q['qual'],h4=f.h4.values[i],adx=f.h_adx.values[i],atrr=f.atr_ratio.values[i]))
df=pd.DataFrame(out);df.to_pickle('/workspace/rentab_mesa/trades_base.pkl')
print(len(df));print(df.groupby(['part','sym']).R.agg(['count','sum']))
# also dump candidates incl blocked for later filter tests
import pickle
pickle.dump({s:dict(split=p.H[s]['split']) for s in SYMS},open('/workspace/rentab_mesa/meta.pkl','wb'))
