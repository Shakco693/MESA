import sys,json
exec(open('/workspace/rentab_mesa/cand.py').read().split("C={}")[0])
C={'eth_lh23-1':{'ETHUSD':hb('ETHUSD',[23,0,1])},'eth_lh0-2':{'ETHUSD':hb('ETHUSD',[0,1,2])},'eth_lh1':{'ETHUSD':hb('ETHUSD',[1])},'eth_lh0':{'ETHUSD':hb('ETHUSD',[0])},
 'eth_lh0-1':{'ETHUSD':hb('ETHUSD',[0,1])},'eth_lh0-1+btc_lh0-1':{'ETHUSD':hb('ETHUSD',[0,1]),'BTCUSD':hb('BTCUSD',[0,1])}}
for k in C:
  out=evalcfg(p,{},C[k],persym=True)
  print('==',k,'| IS',fmtp(out['IS']),'| OOS',fmtp(out['OOS']))
  print('   ETH IS',fmtp(out['IS ETHUSD']),'| OOS',fmtp(out['OOS ETHUSD']));sys.stdout.flush()
# yearly breakdown of eth_lh0-1 vs base, by quarter, eth only trades
import pandas as pd
res={}
for k,b in [('base',None),('fix',C['eth_lh0-1'])]:
  p.setcfg({},b);rows=p.portfolio('IS')+p.portfolio('OOS')
  a=pd.DataFrame(rows);a['q']=a.entry.dt.to_period('Q');res[k]=a.groupby('q').usd.sum()
print(pd.DataFrame(res).assign(d=lambda x:x.fix-x.base).round(0).to_string())
