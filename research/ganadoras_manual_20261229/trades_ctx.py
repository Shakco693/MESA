
import json,numpy as np,pandas as pd
def load(s,tf):
  j=json.load(open(f'data/{s}_{tf}.json'));d=pd.DataFrame(j['velas']);d['t']=pd.to_datetime(d.time,unit='s');return d,j
def ema(x,n):return x.ewm(span=n,adjust=False).mean()
def atr(d,n=14):
  pc=d.close.shift();tr=pd.concat([d.high-d.low,(d.high-pc).abs(),(d.low-pc).abs()],axis=1).max(axis=1);return tr.rolling(n).mean()
# offset check
g,_=load('GOLD','M15')
print('GOLD M15 last',g.t.iloc[-1],g.close.iloc[-1])
for off in [0,2]:
  t=pd.Timestamp('2026-12-29 11:00')+pd.Timedelta(hours=off)
  r=g[g.t==t];print('off',off,r[['open','high','low','close']].values.tolist())
TR=[('659390744','GOLD',-1,0.08,3594.03,'05:00:01',3562.46,19.675,100),('659430950','GOLD',-1,0.05,3593.74,'05:46:13',3562.46,30.0,100),
('659208758','BTCUSD',-1,0.2,48614.95,'01:45:01',48166.15,612.5,1),('659273779','ETHUSD',-1,6.11,1558.72,'03:00:21',1542.86,20.04,1)]
OFF=0
import sys
if len(sys.argv)>1: OFF=int(sys.argv[1])
for tk,s,side,vol,e,ot,x,dist,cs in TR:
  m,_=load(s,'M15');h,_=load(s,'H1');h4,_=load(s,'H4')
  for d in (m,h,h4): d['t']=d.t-pd.Timedelta(hours=OFF)
  to=pd.Timestamp('2026-12-29 '+ot)+pd.Timedelta(hours=6);tc=pd.Timestamp('2026-12-29 16:24:40')
  seg=m[(m.t>=to.floor('15min'))&(m.t<=tc)]
  mfe=(e-seg.low.min()) if side<0 else seg.high.max()-e; mae=(seg.high.max()-e) if side<0 else e-seg.low.min()
  tmin=seg.loc[seg.low.idxmin(),'t']
  after=m[m.t>tc.floor('15min')]
  h['e20']=ema(h.close,20);h['e50']=ema(h.close,50);h['a']=atr(h);h4['e20']=ema(h4.close,20);h4['e50']=ema(h4.close,50)
  m['a']=atr(m)
  hb=h[h.t<to.floor('h')].iloc[-1];h4b=h4[h4.t<to.floor('4h')].iloc[-1];mb=m[m.t<to.floor('15min')].iloc[-1]
  # D1 from H4
  dd=h4.set_index('t').close.resample('1D').last().dropna();d1=ema(dd,20);d1t='BAJ' if dd[dd.index<to.floor('D')].iloc[-1]<d1[d1.index<to.floor('D')].iloc[-1] else 'ALC'
  hc=h[h.t<=tc.floor('h')].iloc[-1]
  print(f"#{tk} {s} usd={(e-x)*vol*cs*(-side)*-1:.2f} R={(e-x)*(-side)*-1/dist:.2f} MFE={mfe:.2f} ({mfe/dist:.2f}R) MAE={mae:.2f} ({mae/dist:.2f}R) low@{(tmin-pd.Timedelta(hours=6)).strftime('%H:%M')}UTC-6 captured={(e-x)/mfe*100:.0f}%")
  print(f"   entry ctx H1 e20/e50 {'BAJ' if hb.e20<hb.e50 else 'ALC'} close-e20={(hb.close-hb.e20)/hb.a:+.2f}ATRh1 ATRh1={hb.a:.2f} | H4 {'BAJ' if h4b.e20<h4b.e50 else 'ALC'} | D1(ema20) {d1t} | ATRm15={mb.a:.2f}")
  print(f"   at close: H1 close-e20={(hc.close-hc.e20)/hc.a:+.2f}ATR ATRh1={hc.a:.2f} 4ATR trail level={hc.close+4*hc.a:.2f}; after close hi/lo {after.high.max() if len(after) else None}/{after.low.min() if len(after) else None} last {m.close.iloc[-1]}")

