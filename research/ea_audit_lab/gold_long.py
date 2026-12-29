from common import *

_,h=load('GOLD')
h=h.copy()
h['tr']=tr(h);atr=h.tr.rolling(14).mean()
e20=pd.Series(ema(h.close,20));e50=pd.Series(ema(h.close,50))
sma800=h.close.rolling(800).mean();sma20=h.close.rolling(20).mean()
c=h.close
bull=(c>sma800)&(e20>e50);bear=(c<sma800)&(e20<e50)
don=np.where((c>h.high.shift().rolling(24).max())&bull,1,np.where((c<h.low.shift().rolling(24).min())&bear,-1,0))
pull=np.where((h.low<=e20+.3*atr)&(c>e20)&(c>h.open)&bull,1,
 np.where((h.high>=e20-.3*atr)&(c<e20)&(c<h.open)&bear,-1,0))
h['h_atr']=atr
h['spread_px']=np.maximum(h.spread.fillna(0)*.01,.50)
res={}
for kind,s in [('don',don),('pull',pull),('both',np.where(don!=0,don,pull))]:
 for label,a,b in [('pre2024','2016-01-01','2024-01-01'),('2024-2026','2024-01-01','2027-01-01')]:
  for trail in [4,5]:
   sig=np.where((np.abs(c-sma20)>2.5*atr),0,s)
   d=h[(h.time>=a)&(h.time<b)].copy().reset_index(drop=True)
   ss=sig[((h.time>=a)&(h.time<b)).values]
   # keep warmup just starts at 0; indicators were computed on full data
   first=int(np.flatnonzero(d.h_atr.notna().values & np.isfinite(sma800[(h.time>=a)&(h.time<b)].values))[0])+1
   split=first+int((len(d)-first)*.6)
   p=params(tp=0,be=1.5,lock=.1,trailmode=2,trail_atr=trail,hold=120,maxopen=1)
   r,t=evaluate(f'{label} {kind} tr{trail}',d,[dict(sig=ss,dist=1.5*d.h_atr.values,p=p)],'GOLD',first,split,risk=.002,tfmin=60)
   res[f'{label}_{kind}_{trail}']=r
json.dump(res,open(os.path.join(HERE,'gold_long_results.json'),'w'),indent=2)
