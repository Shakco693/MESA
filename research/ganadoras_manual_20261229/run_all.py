import sys
src=open('h_tests.py').read().split("print('time col'")[0]
exec(src)
T['part']=np.where(T.entry<pd.Timestamp('2025-05-26'),'IS','OOS')
g3=open('/workspace/ganadoras_manual_20261229/h3_giveback.py').read();exec(g3[g3.index('def giveback'):g3.index('rows=[]')])
rows=[]
def rep(name,mask=None,col='R'):
  for part in ['IS','OOS']:
    g=T[T.part==part] if mask is None else T[(T.part==part)&mask]
    rows.append((name,part,ev(g,col)))
rep('base')
ba=(T.d1b<0)&(T.h4b<0)
rep('H1 bloquear contra H4+D1',~ba)
for X in [0.7,1.0]:
  T['R_t']=timeexit(16,0,X);rep(f'H2 cierre 16:00UTC(10:15 UTC-6) si>={X}R',None,'R_t')
for act,g in [(1.0,0.5),(1.2,0.5)]:
  T['Rg']=giveback(act,g);rep(f'H3 giveback act{act} g{g}',None,'Rg')
import json
for n,pa,e in rows: print(n.ljust(40),pa,{k:(float(v) if hasattr(v,'item') else v) for k,v in e.items()})
json.dump([(n,pa,{k:(float(v) if hasattr(v,'item') else v) for k,v in e.items()}) for n,pa,e in rows],open('/workspace/ganadoras_manual_20261229/resultados.json','w'),indent=1)
