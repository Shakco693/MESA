
import sys,os,io,contextlib,pickle,json
sys.path.insert(0,'/workspace/ea_audit_lab'); os.chdir('/workspace/ea_audit_lab')
import numpy as np,pandas as pd
from common import prep,params,simulate
with contextlib.redirect_stdout(io.StringIO()):
  import nexus as nx
RISK_USD=81495.50*0.0025
SPLIT=pd.Timestamp('2025-05-26')
def to_utc(t):
  idx=pd.DatetimeIndex(t)
  return idx.tz_localize('Europe/Athens',ambiguous=np.zeros(len(idx),bool),nonexistent='shift_forward').tz_convert('UTC').tz_localize(None)
def met(r,days):
  r=np.asarray(r,float); u=r*RISK_USD
  if len(u)==0: return dict(n=0)
  gp=u[u>0].sum(); gl=-u[u<0].sum(); eq=np.r_[0,np.cumsum(u)]
  d=pd.Series(u).groupby(np.asarray(days)).sum()
  span=max(1,(pd.Timestamp(max(days))-pd.Timestamp(min(days))).days+1)
  return dict(n=len(u),usd=round(u.sum()),pf=round(gp/gl,2) if gl else 99,gol=int((u>100).sum()),
    dpos=int((d>0).sum()),dact=int(len(d)),tpd=round(len(u)/span,2),dd=round(float(np.max(np.maximum.accumulate(eq)-eq))))
def h1r426(sym):
  df,h=prep(sym)
  hc=df.h_close.values; hourly=((df.time+pd.Timedelta(minutes=15)).dt.minute==0).values; ah=df.h_atr.values
  bull=(hc>df.h_sma800.values)&(df.h_e20.values>df.h_e50.values); bear=(hc<df.h_sma800.values)&(df.h_e20.values<df.h_e50.values)
  lo4=df.low.rolling(4).min().values;hi4=df.high.rolling(4).max().values;op4=df.open.shift(3).values
  don=np.where(hourly&(hc>df.h_hi24.values)&bull,1,np.where(hourly&(hc<df.h_lo24.values)&bear,-1,0))
  pb=hourly&bull&(lo4<=df.h_e20.values+.3*ah)&(hc>df.h_e20.values)&(hc>op4)
  ps=hourly&bear&(hi4>=df.h_e20.values-.3*ah)&(hc<df.h_e20.values)&(hc<op4)
  s=np.where(don!=0,don,np.where(pb,1,np.where(ps,-1,0)))
  s=np.where(np.abs(hc-df.h_sma20.values)>2.5*ah,0,s)
  st=[dict(sig=s,dist=1.5*ah,p=params(tp=10,be=1.5,lock=.1,trailmode=2,trail_atr=4,hold=96*5,maxopen=1))]
  return df,st
def s8(sym):
  d,st=nx.build(sym); return d,[st[3]]
def run(df,st):
  t=simulate(df,st,300,len(df),1.)
  t['entry_utc']=to_utc(df.time.values[t.i.values]); t['exit_utc']=to_utc(df.time.values[t.j.values])+pd.Timedelta(minutes=15)
  return t
M=pickle.load(open('/workspace/aprender_ganadoras/mesa_trades.pkl','rb'))
def combine(mesa,copy):
  ev=[(r.entry,r.exit,r.side,r.R,'M') for r in mesa.itertuples()]+[(r.entry_utc,r.exit_utc,int(r.dir),r.r,'C') for r in copy.itertuples()]
  ev.sort(key=lambda z:z[0]); busy=None; kept=[]
  for e in ev:
    if busy is not None and e[0]<busy: continue
    kept.append(e); busy=e[1]
  return kept
def parallel(mesa,copy):
  # both run (different bots, same symbol): anti-hedge = copy skipped if MESA opposite open; MESA same-dir block = MESA skipped if copy same-dir open
  ev=[(r.entry,r.exit,r.side,r.R,'M') for r in mesa.itertuples()]+[(r.entry_utc,r.exit_utc,int(r.dir),r.r,'C') for r in copy.itertuples()]
  ev.sort(key=lambda z:z[0]); openl=[]; kept=[]
  for e in ev:
    openl=[o for o in openl if o[1]>e[0]]
    if any(o[2]!=e[2] for o in openl): continue
    if e[4]=='M' and any(o[2]==e[2] and o[4]=='C' for o in openl): continue
    if any(o[4]==e[4] for o in openl): continue
    kept.append(e); openl.append(e)
  return kept
res={}
cases=[('H1R426',s,h1r426) for s in ['ETHUSD','BTCUSD','US100Cash','GOLD']]+[('S8',s,s8) for s in ['GOLD']]
for nm,sym,fn in cases:
  with contextlib.redirect_stdout(io.StringIO()):
    df,st=fn(sym)
  c=run(df,st); m=M[sym]
  lo=max(c.entry_utc.min(),m.entry.min()); hi=min(c.entry_utc.max(),m.entry.max())
  c=c[(c.entry_utc>=lo)&(c.entry_utc<=hi)]; m=m[(m.entry>=lo)&(m.entry<=hi)]
  for per,(a,b) in {'IS':(lo,SPLIT),'OOS':(SPLIT,hi+pd.Timedelta(days=1))}.items():
    cc=c[(c.entry_utc>=a)&(c.entry_utc<b)]; mm=m[(m.entry>=a)&(m.entry<b)]
    day=lambda x:[(pd.Timestamp(v)-pd.Timedelta(hours=6)).floor('D') for v in (x if hasattr(x,'__iter__') else [x])]
    r1=met(cc.r,day(cc.exit_utc)); r0=met(mm.R,day(mm.exit))
    k=combine(mm,cc); r2=met([z[3] for z in k],[day([z[1]])[0] for z in k])
    k2=parallel(mm,cc); r3=met([z[3] for z in k2],[day([z[1]])[0] for z in k2])
    ov=np.mean([((mm.side==d)&(mm.entry<=e+pd.Timedelta(hours=2))&(mm.exit>e)).any() for e,d in zip(cc.entry_utc,cc.dir)]) if len(cc) else 0
    key=f'{nm} {sym} {per}'
    res[key]=dict(ventana=f'{a.date()}->{b.date()}',solo=r1,mesa=r0,mesa_mas_copia_1slot=r2,mesa_y_motor_en_otro_bot=r3,overlap_mesa_pct=round(100*ov))
    print(key,res[key],flush=True)
os.makedirs('/workspace/ranking_estrategias_20261229',exist_ok=True)
json.dump(res,open('/workspace/ranking_estrategias_20261229/cross_results.json','w'),indent=1,default=str)
