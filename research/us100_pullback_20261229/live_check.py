import json,sys
import pandas as pd
sys.path.insert(0,'/workspace/mesa_blocks/repo')
from mesa.indicators import adx,ema,atr
j=json.load(open('/workspace/us100_pullback_20261229/live/grafico_US100Cash.json'))
h=pd.DataFrame([x[:5] for x in j['H1']['velas']],columns=['t','open','high','low','close']); h.index=pd.to_datetime(h.t,unit='ms')
print('H1',h.index[0],h.index[-1])
A=adx(h,14)
for ts in ['2026-12-24 17:00','2026-12-28 13:00','2026-12-28 15:00','2026-12-29 08:15']:
  T=pd.Timestamp(ts); c=A[A.index+pd.Timedelta(hours=1)<=T]
  now=c.iloc[-1]; prev=c.iloc[-5]
  print(ts,'UTC  ADX',round(now,2),'hace4h',round(prev,2),'bloquea' if (now<20 and now<prev) else 'pasa')
