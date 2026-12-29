import os, ctypes, json
import numpy as np
import pandas as pd

HERE=os.path.dirname(os.path.abspath(__file__))
LOCAL=os.path.exists(os.path.join(HERE,'mesa','data'))
if LOCAL:
 REPO=os.path.join(HERE,'mesa')
else:
 REPO=os.path.dirname(os.path.dirname(HERE))
FILES={
 'GOLD':('data/gold_m15.csv','data/gold_h1_multi.csv',.50,100.),
 'US100Cash':('data/us100cash_m15.csv','data/us100cash_h1_multi.csv',2.6,1.),
 'BTCUSD':('data/btcusd_m15_largo.csv','data/btcusd_h1_multi.csv',60.,1.),
 'ETHUSD':('research/cripto_lab/ethusd_m15_binance_xmspread.csv','data/ethusd_h1_multi.csv',4.9,1.)
}
EQ=81700.

def csv(rel):
 # On the laptop, use the exported data shipped beside this research if present.
 p=os.path.join(HERE,'data',os.path.basename(rel))
 if not os.path.exists(p):p=os.path.join(REPO,*rel.split('/'))
 d=pd.read_csv(p)
 d['time']=pd.to_datetime(d['time'])
 return d.sort_values('time').drop_duplicates('time').reset_index(drop=True)

def ema(x,n):return pd.Series(x).ewm(span=n,adjust=False).mean().values
def tr(d):
 pc=d.close.shift().fillna(d.close.iloc[0])
 return pd.concat([d.high-d.low,(d.high-pc).abs(),(d.low-pc).abs()],axis=1).max(axis=1)
def load(sym,extended=True):
 m,h,floor,contract=FILES[sym]
 a=csv(m); b=csv(h)
 if extended:
  for kind,df in [('M15',a),('H1',b)]:
   p=os.path.join('/workspace/mesa_blocks/midas',f'{sym}_{kind}.csv')
   q=os.path.join(HERE,'data',f'{sym}_{kind}.csv')
   p=p if os.path.exists(p) else q
   if os.path.exists(p):
    e=pd.read_csv(p);e['time']=pd.to_datetime(e.time)
    merged=pd.concat([df[['time','open','high','low','close','spread']],e[['time','open','high','low','close','spread']]]).drop_duplicates('time',keep='first').sort_values('time').reset_index(drop=True)
    if kind=='M15':a=merged
    else:b=merged
 a=a[a.time>='2024-01-01'].reset_index(drop=True)
 a['spread_px']=np.maximum(a.spread.fillna(0)*.01,floor)
 return a,b

def align(base_close,ht,cols,duration):
 z=ht[['time']+cols].copy()
 z['avail']=z.time+pd.Timedelta(duration)
 z=z.drop(columns='time').sort_values('avail')
 return pd.merge_asof(pd.DataFrame({'avail':pd.to_datetime(base_close)}),z,on='avail',direction='backward')

def prep(sym):
 m,h=load(sym)
 m['e20']=ema(m.close,20);m['e50']=ema(m.close,50)
 m['tr']=tr(m);m['atr']=m.tr.ewm(alpha=1/14,adjust=False).mean()
 m['atr_s']=m.tr.rolling(14).mean()
 dl=m.close.diff()
 up=dl.clip(lower=0).ewm(alpha=1/14,adjust=False).mean()
 dn=(-dl.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean()
 m['rsi']=100-100/(1+up/dn.replace(0,np.nan))
 h['tr']=tr(h);h['atr']=h.tr.rolling(14).mean();h['atr100']=h.tr.rolling(100).mean()
 for n in [20,50,800]:h[f'sma{n}']=h.close.rolling(n).mean()
 h['sma800p']=h.sma800.shift(24)
 h['e20']=ema(h.close,20);h['e50']=ema(h.close,50)
 for n in [24,36,48,72,120,200]:
  h[f'hi{n}']=h.high.shift().rolling(n).max()
  h[f'lo{n}']=h.low.shift().rolling(n).min()
 hc=['close','atr','atr100','sma20','sma50','sma800','sma800p','e20','e50']+[f'{x}{n}' for n in [24,36,48,72,120,200] for x in ['hi','lo']]
 close=m.time+pd.Timedelta(minutes=15)
 al=align(close,h,hc,'1h')
 for c in hc:m['h_'+c]=al[c].values
 # Use only complete higher-timeframe bars.
 for tf,rule,dur in [('h4','4h','4h'),('d1','1D','1D')]:
  z=h.set_index('time').resample(rule,label='left',closed='left').agg({'open':'first','high':'max','low':'min','close':'last'}).dropna().reset_index()
  z['e20']=ema(z.close,20);z['e50']=ema(z.close,50)
  z['trend']=np.where((z.close>z.e20)&(z.e20>z.e50),1,np.where((z.close<z.e20)&(z.e20<z.e50),-1,0))
  z['trend2']=np.sign(z.close-z.e20)
  q=align(close,z,['trend','trend2'],dur)
  m[tf]=q.trend.fillna(0).values
  m[tf+'2']=q.trend2.fillna(0).values
 m['h1']=np.where((m.h_close>m.h_e20)&(m.h_e20>m.h_e50),1,np.where((m.h_close<m.h_e20)&(m.h_e20<m.h_e50),-1,0))
 m['h1b']=np.where((m.h_e20>m.h_e50),1,-1)
 m['m15']=np.sign(m.close-m.e20)
 return m,h

LIB=ctypes.CDLL(os.path.join(HERE,'sim.so' if os.path.exists(os.path.join(HERE,'sim.so')) else 'sim.dll')) if (os.path.exists(os.path.join(HERE,'sim.so')) or os.path.exists(os.path.join(HERE,'sim.dll'))) else None
DP=ctypes.POINTER(ctypes.c_double)

def arr(x):return np.ascontiguousarray(x,dtype=np.float64)
def ptr(x):return x.ctypes.data_as(DP)

def params(**kw):
 names=['tp','be','lock','trail_start','trail_atr','hold','maxopen','perstrat','daily','unused9','trailmode','stag','protected','bemode','keep','cooldown','stagmin','independent','barsec']
 p=np.zeros(20)
 for k,v in kw.items():p[names.index(k)]=v
 if p[6]==0:p[6]=1
 return p

CACHE={}
def simulate(df,streams,start,end,spread=1.,tfmin=15,maxopen=None,protected=None):
 """streams: list of dict signal/distance indexed by CLOSED signal bar; shifted here to next open."""
 N=len(df);S=len(streams)
 ts=arr(df.time.values.astype('datetime64[s]').astype(np.int64))
 O,H,L,C=[arr(df[c]) for c in ['open','high','low','close']]
 SP=arr(df.spread_px.values*spread)
 ATR=arr(df['h_atr'].fillna(0).values if 'h_atr' in df else df['atr'].fillna(0).values)
 SIG=np.zeros((S,N));DIST=np.zeros((S,N));W=np.ones((S,N));P=np.zeros((S,20))
 for s,st in enumerate(streams):
  SIG[s,1:]=np.asarray(st['sig'])[:-1]
  DIST[s,1:]=np.asarray(st['dist'])[:-1]
  if 'w' in st:W[s,1:]=np.asarray(st['w'])[:-1]
  P[s]=st['p'].copy();P[s,18]=tfmin*60
 cap=N*S+10
 out=np.zeros((cap,8))
 LIB.run.restype=ctypes.c_int
 n=LIB.run(ctypes.c_int(N),ctypes.c_int(start),ctypes.c_int(end),*[ptr(x) for x in [ts,O,H,L,C,SP,ATR]],ctypes.c_int(S),*[ptr(x) for x in [SIG,DIST,W,P,out]],ctypes.c_int(cap))
 t=pd.DataFrame(out[:n],columns=['i','j','dir','r','dist','s','w','mfe'])
 t['i']=t.i.astype(int);t['j']=t.j.astype(int)
 t['time']=df.time.values[t.i] if n else pd.Series(dtype='datetime64[ns]')
 t['exit']=df.time.values[t.j] if n else pd.Series(dtype='datetime64[ns]')
 t['wr']=t.r*t.w
 return t

def money(t,sym,risk=.0025,fixed=None,h1risk=.002,s8risk=.0015,mode='risk'):
 if len(t)==0:return np.array([])
 contract=FILES[sym][3]
 if mode=='fixed':
  lots=np.full(len(t),fixed or .05)
 elif mode=='nx':
  pct=np.where(t.s.values<0,0,0)
  # caller supplies weights relative to base risk
  pct=np.where(t.s.values==3,s8risk,h1risk)
  if 'pct' in t:pct=t.pct.values
  # derived below from weights: streams store weight = risk multiplier
  lots=np.floor((EQ*risk*t.w.values)/(t.dist.values*contract)/.01+1e-9)*.01
 else:
  lots=np.floor((EQ*risk*t.w.values)/(t.dist.values*contract)/.01+1e-9)*.01
 return t.r.values*t.dist.values*contract*lots

def metrics(t,df,start,end,sym,risk=.0025,fixed=None,mode='risk'):
 months=max((df.time.iloc[end-1]-df.time.iloc[start]).total_seconds()/86400/30.4375,.01)
 if len(t)==0:return dict(n=0,tpm=0,pf=0,R=0,dd=0,g=0,avgW=0,avgL=0,usd=0,ddusd=0,posdays=0)
 t=t.sort_values('j',kind='stable')
 r=t.wr.values
 gp=r[r>0].sum();gl=-r[r<0].sum()
 eq=np.r_[0,np.cumsum(r)];dd=float(np.max(np.maximum.accumulate(eq)-eq))
 u=money(t,sym,risk,fixed,mode=mode)
 eu=np.r_[0,np.cumsum(u)]
 daily=pd.Series(u,index=(pd.to_datetime(t.exit)-pd.Timedelta(hours=8)).dt.date).groupby(level=0).sum()
 return dict(n=int(len(t)),tpm=round(len(t)/months,1),pf=round(float(gp/gl),3) if gl>0 else 99.,
  R=round(float(r.sum()),2),dd=round(dd,2),g=int((u>100).sum()),
  avgW=round(float(u[u>0].mean()),2) if (u>0).any() else 0,
  avgL=round(float(u[u<0].mean()),2) if (u<0).any() else 0,
  usd=round(float(u.sum()),2),ddusd=round(float(np.max(np.maximum.accumulate(eu)-eu)),2),
  posdays=round(float((daily>0).mean()*100),1))

def evaluate(name,df,streams,sym,start,split,**kw):
 res={'name':name,'split':str(df.time.iloc[split]),'from':str(df.time.iloc[start]),'to':str(df.time.iloc[-1])}
 trades={}
 for label,a,b,sp in [('IS',start,split,1),('OOS',split,len(df),1),('STRESS',split,len(df),1.5)]:
  t=simulate(df,streams,a,b,sp,**{k:v for k,v in kw.items() if k=='tfmin'})
  res[label]=metrics(t,df,a,b,sym,**{k:v for k,v in kw.items() if k in ['risk','fixed','mode']})
  trades[label]=t
 s=' | '.join(f"{k}: n={v['n']} {v['tpm']}/m PF={v['pf']:.2f} R={v['R']:+.1f} DD={v['dd']:.1f} G={v['g']}" for k,v in res.items() if k in ['IS','OOS','STRESS'])
 print(f'{sym} {name:32s} {s}',flush=True)
 return res,trades
