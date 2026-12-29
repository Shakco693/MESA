
import io,re,glob,json,csv,collections,datetime as dt
D=r'C:\Users\Shaken\AppData\Roaming\MetaQuotes\Terminal\BB16F565FAAA6B23A20C26C49416FF05'
REPO=r'C:\Users\Shaken\Documents\mesa_trading_btc'
CS={'GOLD':100,'BTCUSD':1,'ETHUSD':1,'US100Cash':1,'EURUSD':100000,'USDJPY':100000}
def T(day,hms): return dt.datetime.strptime(day+' '+hms[:8],'%Y%m%d %H:%M:%S')
pos={}   # id -> dict
reqs=[]  # pending requests
limits=set()
unmatched=[]
rx_req=re.compile(r"^'\d+': market (buy|sell) ([\d.]+) (\S+)(?:, close #(\d+) (buy|sell) ([\d.]+) \S+ ([\d.]+))?(?: sl: ([\d.]+))?(?: tp: ([\d.]+))?$")
rx_deal=re.compile(r"^'\d+': deal #(\d+) (buy|sell) ([\d.]+) (\S+) at ([\d.]+) done \(based on order #(\d+)\)")
rx_mod=re.compile(r"^'\d+': modify #(\d+) (buy|sell) ([\d.]+) (\S+) -> sl: ([\d.]+), tp: ([\d.]+) done")
rx_lim=re.compile(r"^'\d+': order #(\d+) (buy|sell) (limit|stop) ")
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
      reqs[:]=[r for r in reqs if (t-r['t']).total_seconds()<60]
      continue
    a=rx_lim.match(m)
    if a: limits.add(a.group(1)); continue
    a=rx_mod.match(m)
    if a:
      if a.group(1) in pos: pos[a.group(1)]['sl']=float(a.group(5)); pos[a.group(1)]['tp']=float(a.group(6)); pos[a.group(1)]['mods']+=1
      continue
    a=rx_deal.match(m)
    if not a: continue
    did,side,v,s,px,oid=a.groups(); v=float(v); px=float(px)
    r=None
    for q in reversed(reqs):
      if q['side']==side and abs(q['v']-v)<1e-9 and q['s']==s and (t-q['t']).total_seconds()<30: r=q; break
    if r: reqs.remove(r)
    if r and r['close']:
      P=pos.get(r['close'])
      if P is None: unmatched.append((t,s,side,v,px,'close_req_unknown',r['close'])); continue
      kind='REQ'
    elif (r and not r['close']) or oid in limits:
      pos[oid]=dict(id=oid,s=s,side=side,v=v,rem=v,t=t,px=px,sl=(r or {}).get('sl',0),tp=(r or {}).get('tp',0),closes=[],mods=0)
      continue
    else:
      # server triggered: match open position opposite side
      cands=[P for P in pos.values() if P['s']==s and P['side']!=side and P['rem']>=v-1e-9]
      if not cands: unmatched.append((t,s,side,v,px,'srv_nocand',None)); continue
      def score(P):
        d=min([abs(px-x) for x in (P['sl'],P['tp']) if x>0] or [1e9]); return (d, abs(P['rem']-v))
      P=min(cands,key=score); d=score(P)[0]
      kind='SL' if P['sl']>0 and abs(px-P['sl'])==d else ('TP' if P['tp']>0 and abs(px-P['tp'])==d else 'SRV?')
      if d>max(0.003*px,1e8*0): kind+='~'
    P['closes'].append((t,v,px,kind)); P['rem']=round(P['rem']-v,6)
rows=[]
for P in pos.values():
  sgn=1 if P['side']=='buy' else -1
  pnl=sum((px-P['px'])*sgn*v*CS.get(P['s'],1) for t,v,px,k in P['closes'])
  rows.append(dict(id=P['id'],sym=P['s'],side=P['side'],vol=P['v'],open_t=P['t'].isoformat(' '),open_px=P['px'],sl0=P['sl'],
    close_t=(P['closes'][-1][0].isoformat(' ') if P['closes'] else ''),close_px=(P['closes'][-1][2] if P['closes'] else ''),
    exit=('|'.join(k for _,_,_,k in P['closes'])),rem=P['rem'],pnl_est=round(pnl,2),nclose=len(P['closes'])))
json.dump(rows,open('journal_positions.json','w'),indent=0,default=str)
print('positions',len(rows),'still open/unclosed',sum(1 for r in rows if r['rem']>1e-9),'unmatched deals',len(unmatched))
c=collections.Counter((r['sym'],r['open_t'][:7]) for r in rows); print(sorted(c.items()))
print(collections.Counter(u[5] for u in unmatched))
print(collections.Counter(k for r in rows for k in r['exit'].split('|') if k))
for u in unmatched[:8]: print(u)
