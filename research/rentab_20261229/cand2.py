import sys,json
exec(open('/workspace/rentab_mesa/cand.py').read().split("C={}")[0])
C={}
for s in SYMS:
  C['lh0-1_'+s]={s:hb(s,[0,1])}
  C['asia18-1_'+s]={s:hb(s,[18,19,20,21,22,23,0,1])}
C['lh0-2_all']={s:hb(s,[0,1,2]) for s in SYMS}
C['lh23-1_all']={s:hb(s,[23,0,1]) for s in SYMS}
C['lh0-1_all']={s:hb(s,[0,1]) for s in SYMS}
C['lh1_all']={s:hb(s,[1]) for s in SYMS}
C['lh0_all']={s:hb(s,[0]) for s in SYMS}
C['lh0-1_noUS100']={s:hb(s,[0,1]) for s in SYMS if s!='US100Cash'}
for k in C:
  out=evalcfg(p,{},C[k],persym=False)
  print('==',k,'| IS',fmtp(out['IS']),'| OOS',fmtp(out['OOS']));sys.stdout.flush()
# symloss variants
for sl in [{'BTCUSD':3},{'BTCUSD':2},{'BTCUSD':3,'ETHUSD':1},{'BTCUSD':2,'ETHUSD':1,'GOLD':1,'US100Cash':1}]:
  p.setcfg({});o={}
  for part in ['IS','OOS']:
    rows=p.portfolio(part,symloss=sl);o[part]=pstats(rows,ndays(p,part))
  print('== symloss',sl,'| IS',fmtp(o['IS']),'| OOS',fmtp(o['OOS']));sys.stdout.flush()
