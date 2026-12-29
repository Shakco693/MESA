
exec(open('/workspace/ganadoras_manual_20261229/h_common.py').read())
T=T.reset_index(drop=True)
res={}
def timeexit(hour,minute,X,only_sells=False):
  R2=T.R.copy()
  for s in T.sym.unique():
    d=p.H[s]['d'];f=p.H[s]['f']
    o=d.open.values;c=d.close.values;sp=d.spread_usd.values
    tm=pd.to_datetime(d['time'].values) if 'time' in d.columns else pd.to_datetime(d.index)
    hh=tm.hour.values;mm=tm.minute.values
    A=f.h_a.values
    for idx,r in T[T.sym==s].iterrows():
      if only_sells and r.side>0: continue
      e=o[r.i+1];dist=1.5*A[r.i]
      ks=np.flatnonzero((hh[r.i+1:r.ex]==hour)&(mm[r.i+1:r.ex]==minute))
      for k in ks:
        k=k+r.i+1
        rr=r.side*(c[k]-e)/dist-sp[k]/dist
        if rr>=X: R2[idx]=rr;break
  return R2
print('time col' , 'time' in p.H['GOLD']['d'].columns)
rows=[]
def rep(name,mask=None,col='R'):
  for part in ['IS','OOS']:
    g=T[T.part==part] if mask is None else T[(T.part==part)&mask]
    rows.append((name,part,ev(g,col)))
rep('base')
both_against=(T.d1b<0)&(T.h4b<0)
rep('H1 bloquear contra H4+D1',~both_against)
rep('H1b bloquear contra H4+D1 solo GOLD/US100',~(both_against&T.sym.isin(['GOLD','US100Cash'])))
# loser profile stats
for part in ['IS','OOS']:
  g=T[T.part==part]
  for k,gg in g.groupby(both_against): print(part,'both_against' if k else 'not',len(gg),round(gg.R.mean(),3),round(gg.R.sum(),1))
# time exits: 16:00 bar close (UTC) ~ 10:15 UTC-6; and 14:30 NY open
for (h_,m_) in [(16,0),(14,30)]:
  for X in [0.5,0.7,1.0]:
    T['R_t']=timeexit(h_,m_,X)
    rep(f'H2 cierre {h_:02d}:{m_:02d}UTC si >= {X}R','R_t' and None,'R_t')
for name,part,e in rows: print(name.ljust(42),part,e)

