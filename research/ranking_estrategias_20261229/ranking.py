
import io,re,glob,json,csv,collections,datetime as dt,statistics as st
D=r'C:\Users\Shaken\AppData\Roaming\MetaQuotes\Terminal\BB16F565FAAA6B23A20C26C49416FF05'
REPO=r'C:\Users\Shaken\Documents\mesa_trading_btc'
CS={'GOLD':100,'BTCUSD':1,'ETHUSD':1,'US100Cash':1,'EURUSD':100000,'USDJPY':1000}
def T(day,hms): return dt.datetime.strptime(day+' '+hms[:8],'%Y%m%d %H:%M:%S')
def rcsv(name):
  return io.open(D+'\\MQL5\\Files\\'+name,encoding='utf-8',errors='replace').read().replace('\r','').split('\n')
# ---- known owners
MESA={}
for l in io.open(REPO+r'\data\operaciones_cerradas.jsonl',encoding='utf-8'):
  if l.strip(): o=json.loads(l); MESA[str(o['ticket'])]=o
GE={}
rows=list(csv.DictReader(rcsv('NEXUS_TRADE_ENTRIES.csv')))
for r in rows: GE[r['pos_id']]=r
GF=collections.defaultdict(list)
for r in csv.DictReader(rcsv('NEXUS_TRADES_FULL.csv')): GF[r['c_pos_id']].append(r)
# EA open lines from MQL5 logs
EAO=[]; GTK={}
rx_ab=re.compile(r'(S\d+): ABIERTA (VENTA|COMPRA) ([\d.]+) lot en ([\d.]+)')
rx_gab=re.compile(r'\[ABRE\] (BUY|SELL) (.+?) vol ([\d.]+) entry [\d.]+ SL ([\d.]+) TP ([\d.]+) ret \d+ done at ([\d.]+)')
rx_gex=re.compile(r'\[AUTO\]\[EXECUTED\] (\S+?)_\S* ticket=(\d+)')
for p in sorted(glob.glob(D+r'\MQL5\Logs\2026*.log')):
  day=p[-12:-4]
  for l in io.open(p,encoding='utf-16',errors='replace'):
    f=l.rstrip('\r\n').split('\t')
    if len(f)<5: continue
    ea=f[3].split(' ')[0]; t=T(day,f[2])
    a=rx_ab.search(f[4])
    if a: EAO.append(dict(ea=ea,sym=f[3].split('(')[1].split(',')[0],t=t,strat=a.group(1),side='sell' if a.group(2)=='VENTA' else 'buy',v=float(a.group(3)),px=float(a.group(4)))); continue
    a=rx_gab.search(f[4])
    if a and ea=='GOLD_NEXUS': EAO.append(dict(ea=ea,sym='GOLD',t=t,strat=a.group(2),side=a.group(1).lower(),v=float(a.group(3)),px=float(a.group(6)))); continue
    a=rx_gex.search(f[4])
    if a and ea=='GOLD_NEXUS': GTK[a.group(2)]=a.group(1)
DEC={}
import csv as _c,glob as _g,sys as _s
_c.field_size_limit(10**9)
for fp in _g.glob(REPO+r'\data\decisiones*.csv'):
  try:
    for r in _c.DictReader(io.open(fp,encoding='utf-8',errors='replace')):
      tk=(r.get('ticket') or '').strip()
      if tk and tk not in ('0','None','nan') and str(r.get('ejecutada','')).lower() in ('true','1','si','sí','yes'):
        DEC[tk.split('.')[0]]=r
  except Exception as ex: print('dec',fp,ex)
print('DEC tickets',len(DEC))
MAN=set()
for p in sorted(glob.glob(D+r'\MQL5\Logs\2026*.log')):
  for l in io.open(p,encoding='utf-16',errors='replace'):
    if 'MANUAL' in l and 'ticket=' in l:
      mm=re.search(r'\[MANUAL\d*\] ticket=(\d+)',l)
      if mm: MAN.add(mm.group(1))
print('MAN',len(MAN))
print('MESA',len(MESA),'GOLD entries',len(GE),'EA open lines',len(EAO))
# ---- journal reconstruction
pos={}; reqs=[]; limits=set(); unmatched=[]
rx_req=re.compile(r"^'\d+': market (buy|sell) ([\d.]+) (\S+)(?:, close #(\d+) (buy|sell) ([\d.]+) \S+ ([\d.]+))?(?: sl: ([\d.]+))?(?: tp: ([\d.]+))?$")
rx_deal=re.compile(r"^'\d+': deal #(\d+) (buy|sell) ([\d.]+) (\S+) at ([\d.]+) done \(based on order #(\d+)\)")
rx_mod=re.compile(r"^'\d+': modify #(\d+) (buy|sell) ([\d.]+) (\S+) -> sl: ([\d.]+), tp: ([\d.]+) done")
rx_lim=re.compile(r"^'\d+': order #(\d+) (buy|sell) (limit|stop) ")
def eamatch(t,s,side,v,px):
  best=None
  for e in EAO:
    if e['side']==side and abs(e['v']-v)<1e-9 and abs((t-e['t']).total_seconds())<=5 and abs(e['px']-px)<=max(0.0005*px,0.05):
      if e['sym']==s: best=e
  return best
for p in sorted(glob.glob(D+r'\Logs\2026*.log')):
  day=p[-12:-4]
  for l in io.open(p,encoding='utf-16',errors='replace'):
    f=l.rstrip('\r\n').split('\t')
    if len(f)<5 or f[3]!='Trades': continue
    m=f[4]; t=T(day,f[2])
    a=rx_req.match(m)
    if a:
      side,v,s,cl,_,_,_,sl,tp=a.groups()
      reqs.append(dict(t=t,side=side,v=float(v),s=s,close=cl,sl=float(sl or 0),tp=float(tp or 0)))
      reqs[:]=[r for r in reqs if (t-r['t']).total_seconds()<60]; continue
    a=rx_lim.match(m)
    if a: limits.add(a.group(1)); continue
    a=rx_mod.match(m)
    if a:
      if a.group(1) in pos: pos[a.group(1)]['sl']=float(a.group(5)); pos[a.group(1)]['tp']=float(a.group(6))
      continue
    a=rx_deal.match(m)
    if not a: continue
    did,side,v,s,px,oid=a.groups(); v=float(v); px=float(px)
    r=None
    for q in reversed(reqs):
      if q['side']==side and abs(q['v']-v)<1e-9 and q['s']==s and (t-q['t']).total_seconds()<30: r=q; break
    if r: reqs.remove(r)
    P=None; kind=None
    if r and r['close'] and r['close'] in pos: P=pos[r['close']]; kind='CLOSE_REQ'
    elif r and r['close']: unmatched.append((t,s,side,v,px,'close_unknown')); continue
    else:
      known = oid in MESA or oid in DEC or oid in GE or oid in limits or (r is not None) or eamatch(t,s,side,v,px) is not None
      cands=[Q for Q in pos.values() if Q['s']==s and Q['side']!=side and Q['rem']>=v-1e-9]
      if not known and cands:
        def sc(Q):
          d=min([abs(px-x) for x in (Q['sl'],Q['tp']) if x>0] or [1e9]); return (d,Q['t'])
        P=min(cands,key=sc); d=sc(P)[0]
        kind='SL' if P['sl']>0 and abs(px-P['sl'])==d and d<0.002*px else ('TP' if P['tp']>0 and abs(px-P['tp'])==d and d<0.002*px else 'CLOSE_OTHER')
      else:
        e=eamatch(t,s,side,v,px)
        pos[oid]=dict(id=oid,s=s,side=side,v=v,rem=v,t=t,px=px,sl=(r or {}).get('sl',0),tp=(r or {}).get('tp',0),closes=[],ea=e)
        continue
    P['closes'].append((t,v,px,kind)); P['rem']=round(P['rem']-v,6)
# ---- H4 trend context
H4={}
for s in ['GOLD','BTCUSD','ETHUSD','US100Cash']:
  try:
    j=json.load(open(REPO+r'\research\ganadoras_manual_20261229\data\%s_H4.json'%s))
    v=j['velas']; cl=[x['close'] for x in v]; e20=[];e50=[];a=b=None
    for c in cl:
      a=c if a is None else a+(c-a)*2/21; b=c if b is None else b+(c-b)*2/51; e20.append(a); e50.append(b)
    H4[s]=[(dt.datetime.fromtimestamp(x['time'],dt.UTC).replace(tzinfo=None)-dt.timedelta(hours=8), 1 if e20[i]>e50[i] else -1) for i,x in enumerate(v)]
  except Exception as ex: print('h4',s,ex)
def h4trend(s,t):
  arr=H4.get(s); 
  if not arr or t<arr[50][0]: return None
  tr=None
  for tt,d in arr:
    if tt+dt.timedelta(hours=4)<=t: tr=d
    else: break
  return tr
def session(h):
  if h>=18 or h<2: return 'ASIA'
  if h<7: return 'LONDRES'
  if h<15: return 'NY'
  return 'NY_TARDE'
out=[]
for P in pos.values():
  if not P['closes']: continue
  sgn=1 if P['side']=='buy' else -1
  pnl=sum((px-P['px'])*sgn*v*CS.get(P['s'],1) for t,v,px,k in P['closes'])
  owner='SIN_ATRIBUIR'; strat='?'; src='journal'
  if P['id'] in MESA:
    o=MESA[P['id']]; owner='MESA'; strat=o.get('estrategia','?'); pnl=float(o['pnl_usd']); src='mesa_jsonl'
  elif P['id'] in GE:
    g=GE[P['id']]
    if g['source']!='AUTO' or 'MANUAL' in g['comment']: owner='MANUAL'; strat='GOLD_panel_'+g['source']
    else:
      owner='GOLD_NEXUS'; c=g['comment']
      strat='H1R426' if 'H1R426' in c else (g['motor'] if g['motor'] not in ('NINGUNO','') else c)
    if P['id'] in GF: pnl=sum(float(x['net']) for x in GF[P['id']]); src='nexus_full'
  elif P['ea']:
    e=P['ea']
    if e['ea']=='GOLD_NEXUS':
      owner='MANUAL' if 'MANUAL' in e['strat'] else 'GOLD_NEXUS'
      st_=e['strat']; strat='H1R426' if 'H1R426' in st_ else (re.sub(r'^NEXUS AUTO ','',st_).split(' ')[0])
    else: owner=e['ea']; strat=e['strat']
  elif P['id'] in GTK: owner='GOLD_NEXUS'; strat=GTK[P['id']]
  elif P['id'] in DEC: owner='MESA'; d_=DEC[P['id']]; strat=(d_.get('estrategia') or '?')+('_'+d_['agil_patron'] if d_.get('agil_patron') else ''); src='decisiones'
  elif P['id'] in MAN: owner='MANUAL'; strat='manual_MANUAL331'
  tc=P['closes'][-1][0]
  out.append(dict(id=P['id'],owner=owner,strat=strat,sym=P['s'],side=P['side'],vol=P['v'],open_t=P['t'],close_t=tc,
    hold_h=round((tc-P['t']).total_seconds()/3600,2),pnl=round(pnl,2),exit='|'.join(k for *_,k in P['closes']),src=src,
    ses=session(P['t'].hour),h4=h4trend(P['s'],P['t']),partial=P['rem']>1e-9))
# MESA tickets not found in journal
found={o['id'] for o in out}
miss=[k for k in MESA if k not in found]
for k in miss:
  o=MESA[k]; tc=dt.datetime.fromisoformat(o['ts_utc']).astimezone(dt.timezone(dt.timedelta(hours=-6))).replace(tzinfo=None)
  out.append(dict(id=k,owner='MESA',strat=o.get('estrategia','?'),sym=o['simbolo'],side='buy' if o.get('lado')=='COMPRA' else 'sell',vol=o.get('volumen'),open_t=None,close_t=tc,hold_h=None,pnl=float(o['pnl_usd']),exit=o.get('cerrada_por',''),src='mesa_only',ses=None,h4=None,partial=False))
print('MESA tickets not in journal',len(miss),'closed positions',len(out),'unmatched',len(unmatched))
json.dump(out,open('trades_reales.json','w'),default=str,indent=0)
with open('trades_reales.csv','w',newline='') as fh:
  w=csv.DictWriter(fh,fieldnames=list(out[0].keys())); w.writeheader(); [w.writerow(o) for o in sorted(out,key=lambda o:str(o['close_t']))]
