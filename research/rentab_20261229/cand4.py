import sys,json
exec(open('/workspace/rentab_mesa/cand.py').read().split("C={}")[0])
def ho(s,hours):
  d=p.H[s]['d'];utc=pd.DatetimeIndex(d.index).tz_localize('Europe/Athens',ambiguous=np.zeros(len(d),bool),nonexistent='shift_forward').tz_convert('UTC')
  return np.isin(np.asarray(utc.hour),hours)
C={'eth_open6-7':{'ETHUSD':ho('ETHUSD',[6,7])},'eth_open5-7':{'ETHUSD':ho('ETHUSD',[5,6,7])},'eth_open6':{'ETHUSD':ho('ETHUSD',[6])}}
for k in C:
  out=evalcfg(p,{},C[k],persym=True)
  print('==',k,'| IS',fmtp(out['IS']),'| OOS',fmtp(out['OOS']))
  print('   ETH IS',fmtp(out['IS ETHUSD']),'| OOS',fmtp(out['OOS ETHUSD']));sys.stdout.flush()
