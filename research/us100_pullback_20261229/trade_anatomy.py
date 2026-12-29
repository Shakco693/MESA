import json,sys
import pandas as pd,numpy as np
sys.path.insert(0,'/workspace/mesa_blocks/repo')
from mesa.indicators import ema,atr,adx
D='/workspace/us100_pullback_20261229/live/'
def bars(tf):
  j=json.load(open(D+'grafico_US100Cash.json'))
  v=j[tf]['velas']; a=pd.DataFrame([x[:5] for x in v],columns=['t','open','high','low','close'])
  a.index=pd.to_datetime(a.t,unit='ms'); return a[['open','high','low','close']]
j=json.load(open(D+'grafico_US100Cash.json')); print(list(j.keys()), {k:len(j[k]['velas']) for k in j if isinstance(j[k],dict) and 'velas' in j[k]})
m=bars('M15'); h=bars('H1')
print('M15 range',m.index[0],m.index[-1])
m['e20']=ema(m.close,20); m['e8']=ema(m.close,8); m['atr']=atr(m)
m['ext']=(m.close-m.e20)/m.atr; m['rng_atr']=(m.high-m.low)/m.atr
w=m.loc['2026-12-29 05:00':'2026-12-29 12:30'].copy()
w.index=w.index-pd.Timedelta(hours=6)  # if index is UTC -> local
print(w.round(2).to_string())
h['e20']=ema(h.close,20);h['e50']=ema(h.close,50);h['atr']=atr(h);h['adx']=adx(h)
hh=h.loc['2026-12-28 18:00':'2026-12-29 12:00'].copy(); hh.index=hh.index-pd.Timedelta(hours=6)
print(hh.round(2).to_string())
if 'D1' in j:
  d=bars('D1'); print(d.tail(8))
