#!/usr/bin/env python3
"""Research only: simultaneous same-direction exposure caps. No MT5 connection.
Reuses cierre_positivo/lab2.py and mesa_blocks/port.py on the assistant box."""
import sys,os,io,contextlib,pickle,inspect,textwrap,json,heapq
sys.dont_write_bytecode=True
OUT=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,'/workspace/cierre_positivo');sys.path.insert(0,'/workspace/mesa_blocks')
os.chdir('/workspace/cierre_positivo')
import port, pandas as pd, numpy as np
from lab2 import *

# Derive a coroutine from the original P.run; only inject a decision point.
src=textwrap.dedent(inspect.getsource(port.P.run))
lines=src.splitlines(keepends=True)
ix=[i for i,l in enumerate(lines) if l.strip()=='if reason:']
assert len(ix)==1
ind=lines[ix[0]][:len(lines[ix[0]])-len(lines[ix[0]].lstrip())]
lines[ix[0]:ix[0]]=[ind+'if reason is None:'+chr(10),ind+' reason=(yield q)'+chr(10)]
new=''.join(lines)
ns=dict(port.__dict__)
exec(compile(new,'/workspace/mesa_blocks/port.py','exec'),ns)
run_co=ns['run']

with contextlib.redirect_stdout(io.StringIO()):
 p=Lab2();p.setcfg({})

CRYPTO={'BTCUSD','ETHUSD'}
SYMS4=list(SYMS)

def load_ea(gold_new=False):
 E=pickle.load(open('/workspace/aprender_ganadoras/ea_trades.pkl','rb'))
 out=[]
 for s in SYMS4:
  if gold_new and s=='GOLD':
   S=pickle.load(open('/workspace/gold_protection_20261229/trades.pkl','rb'))
   g=pd.concat([S[('both | Actual v4.29',per)][0] for per in ['IS','OOS']])
   en=to_utc_safe(pd.DatetimeIndex(g.time)); ex=to_utc_safe(pd.DatetimeIndex(g['exit']))+pd.Timedelta(minutes=15)
   o=p.H[s]
   # align to the MESA GOLD window and use the MESA per-symbol split
   start=to_utc_safe(pd.DatetimeIndex([pd.Timestamp('2024-01-02')]))[0]
   split=to_utc_safe(pd.DatetimeIndex([o['d'].index[o['split']]]))[0]
   end=to_utc_safe(pd.DatetimeIndex([o['d'].index[-1]]))[0]+pd.Timedelta(minutes=15)
   for k,r in enumerate(g.itertuples()):
    if en[k]<start or en[k]>end: continue
    out.append(dict(sym=s,side=int(r.dir),entry=en[k],exit=ex[k],R=float(r.r),usd=float(r.usd),
                    part='IS' if en[k]<split else 'OOS',src='EA',slot='H1runner' if r.s==0 else 'legacy_M15'))
   continue
  for r in E[s].itertuples():
   out.append(dict(sym=s,side=int(r.dir),entry=r.entry_utc,exit=r.exit_utc,R=float(r.r),usd=float(r.usd),
                   part=r.part,src='EA',slot=r.slot))
 return out

EA=load_ea(False)

VARIANTS={
 'a_base':dict(),
 'b_mesa_max2':dict(cap=2),
 'c_mesa_max3':dict(cap=3),
 'd2_mesa_ea_max2':dict(cap=2,ea=True),
 'd3_mesa_ea_max3':dict(cap=3,ea=True),
 'd4_mesa_ea_max4':dict(cap=4,ea=True),
 'e_cripto_max1':dict(crypto=True),
}
EXTRA={
 'e2_cripto_max1_mesa_ea':dict(crypto=True,ea=True),
}

def simulate(part,cfg,ea=EA,live=False,order=None):
 order=list(SYMS4 if order is None else order)
 eps=[e for e in ea if e['part']==part]
 eps.sort(key=lambda e:e['entry'])
 eidx=0;ea_active=[];active=[];blocked=[];accepted=[]
 gens={};heap={};hp=[]
 for rank,s in enumerate(order):
  g=run_co(p,s,1.,part=part,symloss=3 if s=='BTCUSD' else 2)
  gens[s]=g
  try:
   q=next(g);hp.append((q['entry'],rank,s));heap[s]=q
  except StopIteration: pass
 heapq.heapify(hp)
 while hp:
  t,rank,s=heapq.heappop(hp)
  q=heap[s]
  while eidx<len(eps) and eps[eidx]['entry']<=t:
   ea_active.append(eps[eidx]);eidx+=1
  ea_active=[e for e in ea_active if e['exit']>t]
  active=[a for a in active if a['exit']>t]
  reason=None
  if live:
   # Existing live MESA rules against EAs: anti-hedge + BLOQUEADO_APILAMIENTO_SIMBOLO
   if any(e['sym']==s for e in ea_active):
    reason='live_ea_conflict'
  if reason is None:
   pool=active+(ea_active if cfg.get('ea') else [])
   same=[a for a in pool if a['side']==q['side']]
   if cfg.get('cap') and len(same)>=cfg['cap']:
    reason='exposure_cap'
   elif cfg.get('crypto') and s in CRYPTO and any(a['sym'] in CRYPTO for a in same):
    reason='crypto_cap'
  o=p.H[s];f=o['f'];d=o['d']
  qual=f['quality'].values[q['i']]
  risk=BAL*(0.0025 if qual=='A+' else 0.0015)
  q=dict(q);q.update(qual=qual,usd=q['R']*risk,src='MESA')
  pex,pr=p.part[s].get(q['i'],(-1,0.))
  if pex>=0:
   q['p_usd']=pr*risk;q['p_exit']=to_utc_safe(pd.DatetimeIndex([d.index[pex]]))[0]+pd.Timedelta(minutes=15)
  if reason:
   q['reason']=reason;blocked.append(q)
  else:
   active.append(q);accepted.append(q)
  try:
   nq=gens[s].send(reason);heap[s]=nq;heapq.heappush(hp,(nq['entry'],rank,s))
  except StopIteration: pass
 return accepted,blocked

def metrics(rows,part):
 st=pstats(rows,ndays(p,part))
 a=pd.DataFrame(rows)
 u=a.usd.astype(float).values
 gp=u[u>0].sum();gl=-u[u<0].sum()
 days=(a.exit-pd.Timedelta(hours=6)).dt.floor('D')
 daily=a.assign(day=days).groupby('day').usd.sum()
 return dict(n=int(st['n']),usd=round(float(a.usd.sum()),2),R=round(float(a.R.sum()),2),
   pf=round(float(st['pf']),3),pf_usd=round(float(gp/gl),3) if gl else None,
   dd=int(st['ddusd']),green=float(st['green']),gol=int(st['gol']),golpd=float(st['golpd']),
   gol_days=int(a.loc[a.usd>100,'exit'].sub(pd.Timedelta(hours=6)).dt.floor('D').nunique()),
   worst=int(st['worst']),active_days=int(len(daily)))

def key(q):return (q['sym'],q['i'])
def brief(rows):
 return dict(n=len(rows),R=round(sum(q['R'] for q in rows),2),usd=round(sum(q['usd'] for q in rows),2),
             gol=sum(q['usd']>100 for q in rows))

def scenario(ea=EA,live=False,order=None,variants=None):
 variants=variants or {**VARIANTS,**EXTRA}
 res={};saved={}
 for part in ['IS','OOS']:
  eps=[e for e in ea if e['part']==part]
  for name,cfg in variants.items():
   tr,bl=simulate(part,cfg,ea,live,order)
   saved[name,part]=tr
   base=saved[('a_base',part)]
   bk={key(q):q for q in base};tk={key(q):q for q in tr}
   res.setdefault(name,{})[part]=dict(
      mesa=metrics(tr,part),combined=metrics(tr+eps,part),
      blocked=brief([q for q in bl if q['reason'] in ('exposure_cap','crypto_cap')]),
      removed=brief([bk[k] for k in bk.keys()-tk.keys()]),
      replacement=brief([tk[k] for k in tk.keys()-bk.keys()]))
 return res,saved

def main():
 result={'primary':None}
 primary,saved=scenario()
 for part in ['IS','OOS']:
  orig=p.portfolio(part);mine=saved['a_base',part]
  norm=lambda rr:sorted((q['sym'],q['i'],q['R'],round(q['usd'],6)) for q in rr)
  assert norm(orig)==norm(mine),'baseline mismatch '+part
  prev=pd.read_pickle('/workspace/rentab_mesa/trades_base.pkl')
  assert len(prev[prev.part==part])==len(mine)
 result['primary']=primary
 result['ea_only']={part:metrics([e for e in EA if e['part']==part],part) for part in ['IS','OOS']}

 # verify caps
 for (name,part),tr in saved.items():
  cfg={**VARIANTS,**EXTRA}[name]
  if cfg.get('cap') and not cfg.get('ea'):
   for q in tr:
    cnt=sum(1 for a in tr if a['entry']<=q['entry']<=a['exit'] and a['exit']>q['entry'] and a['side']==q['side'])
    assert cnt<=cfg['cap'],(name,part,cnt)

 result['live_existing_ea_rules'],_=scenario(live=True)
 result['reverse_order'],_=scenario(order=list(reversed(SYMS4)))
 ea_new=load_ea(True)
 ea_new=[e for e in ea_new if not(e['sym']=='ETHUSD' and e['slot']=='S6_H1don72')]
 result['sensitivity_gold429'],_=scenario(ea=ea_new)
 ea_actual=[e for e in ea_new if e['sym']!='US100Cash']
 result['sensitivity_no_us100_ea'],_=scenario(ea=ea_actual)
 result['live_gold429'],_=scenario(ea=ea_new,live=True)
 result['live_no_us100_ea'],_=scenario(ea=ea_actual,live=True)
 result['live_reverse_order'],_=scenario(live=True,order=list(reversed(SYMS4)))

 with open(os.path.join(OUT,'resultados.json'),'w') as fh:
  json.dump(result,fh,indent=1,ensure_ascii=False,default=lambda x:int(x) if isinstance(x,np.integer) else float(x))
 rows=[]
 for (name,part),tr in saved.items():
  for q in tr:
   rows.append(dict(variant=name,part=part,sym=q['sym'],side=q['side'],entry_utc=q['entry'],exit_utc=q['exit'],R=q['R'],usd=q['usd']))
 pd.DataFrame(rows).to_csv(os.path.join(OUT,'trades_variantes.csv'),index=False)
 for sc in ['primary','live_existing_ea_rules']:
  print('=====',sc)
  for scope in ['mesa','combined']:
   print('---',scope)
   for name,v in result[sc].items():
    for part,m in v.items():
     x=m[scope]
     print(f"{name:25s} {part:3s} n={x['n']:4d} $={x['usd']:+8.0f} R={x['R']:+7.1f} PF={x['pf']:.3f} PFusd={x['pf_usd']:.3f} DD={x['dd']:5d} green={x['green']:4.1f}% gol={x['golpd']:.3f} worst={x['worst']:6d} | blocked {m['blocked']['n']}")

if __name__=='__main__':main()
