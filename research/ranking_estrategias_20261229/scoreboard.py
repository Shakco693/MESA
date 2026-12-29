
import json,collections,sys
T=json.load(open('trades_reales.json'))
since=sys.argv[1] if len(sys.argv)>1 else '2026-12-01'
T=[t for t in T if str(t['close_t'])>=since]
def key(t):
  if t['owner']=='SIN_ATRIBUIR': return ('SIN_ATRIB',t['sym'])
  if t['owner']=='MESA': return ('MESA',t['sym']+':'+t['strat'])
  return (t['owner'],t['sym']+':'+t['strat'])
G=collections.defaultdict(list)
for t in T: G[key(t)].append(t); G[(key(t)[0],'*TOTAL')].append(t)
res=[]
for k,v in G.items():
  p=[x['pnl'] for x in v]; w=[x for x in p if x>0]; l=[x for x in p if x<=0]
  hold=[x['hold_h'] for x in v if x['hold_h'] is not None]
  ses=collections.Counter(x['ses'] for x in v if x['ses']).most_common(2)
  sd=collections.Counter(x['side'] for x in v)
  al=[x for x in v if x['h4'] is not None]
  alg=sum(1 for x in al if (x['h4']==1)==(x['side']=='buy'))
  wal=[x for x in al if x['pnl']>0]; walg=sum(1 for x in wal if (x['h4']==1)==(x['side']=='buy'))
  res.append(dict(k=k,n=len(v),wr=round(100*len(w)/len(v)),net=round(sum(p),2),pf=round(sum(w)/-sum(l),2) if l and sum(l)<0 else None,
    aw=round(sum(w)/len(w),1) if w else 0,al=round(sum(l)/len(l),1) if l else 0,gol=sum(1 for x in p if x>100),best=max(p),worst=min(p),
    hold=round(sum(hold)/len(hold),1) if hold else None,ses=ses,side=dict(sd),h4al=f"{alg}/{len(al)}",h4al_win=f"{walg}/{len(wal)}",
    first=min(str(x['close_t']) for x in v)[:10]))
res.sort(key=lambda r:(r['k'][0],-r['net']))
for r in res: print(r)
json.dump(res,open('scoreboard_%s.json'%since[:10],'w'),default=str,indent=1)
