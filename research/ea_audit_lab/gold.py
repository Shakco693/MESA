from common import *

df,h=prep('GOLD')
N=len(df)
O,H,L,C=[df[c].values for c in ['open','high','low','close']]
A=df.atr.values

# Approximate GOLD_NEXUS M15 zones: base candle preceding an impulse >= 1 ATR.
# Remove zones once a close breaks through; retain only the latest 160 M15 bars.
dem=np.full(N,np.inf); sup=np.full(N,np.inf)
zones=[]
for i in range(1,N):
 if A[i]>0:
  keep=[]
  for z in zones:
   d,lo,hi,k=z
   if i-k>160:continue
   if (d>0 and C[i]<lo) or (d<0 and C[i]>hi):continue
   keep.append(z)
  zones=keep
  body=C[i]-O[i]
  if abs(body)>=A[i] and not np.isnan(A[i]):
   mid=(O[i-1]+C[i-1])/2
   height=min(max(abs(O[i-1]-C[i-1]),.22*A[i]),.8*A[i])
   zones.append((1 if body>0 else -1,mid-height/2,mid+height/2,i))
 for d,lo,hi,k in zones:
  if d>0 and hi<=C[i]+.0:
   dem[i]=min(dem[i],C[i]-hi)
  elif d<0 and lo>=C[i]:
   sup[i]=min(sup[i],lo-C[i])
  elif lo<=C[i]<=hi:
   if d>0:dem[i]=0
   else:sup[i]=0

df['dem']=dem/A;df['sup']=sup/A
e20=df.e20.values
h1=df.h1b.values
h4=df.h4.values;d1=df.d1.values
h1a=df.h1.values

# Trend/pullback proxy based on GOLD_NEXUS TENDENCIA and MOMENTO motors.
low10=df.low.rolling(4).min().values
high10=df.high.rolling(4).max().values
# M15 impulse over 3 bars, normalized; live detector uses 10 M1 candles.
impL=(C-df.low.rolling(3).min().values)/A
impS=(df.high.rolling(3).max().values-C)/A
ext=(C-e20)/A

trend=np.zeros(N)
buy=(C>O)&(C>e20)&(h1>0)&(df.low.values<=e20+.5*A)&(df.rsi.values<72)
sell=(C<O)&(C<e20)&(h1<0)&(df.high.values>=e20-.5*A)&(df.rsi.values>28)
trend[buy]=1;trend[sell]=-1

# Include directional continuation impulses, as observed in today's trades.
momL=(C>df.high.shift().rolling(8).max().values)&(C-O>.5*A)&(df.h_close.values>=df.h_e20.values)
momS=(C<df.low.shift().rolling(8).min().values)&(O-C>.5*A)&(df.h_close.values<=df.h_e20.values)
trend[momL]=1;trend[momS]=-1

ph=df.high.shift().rolling(20).max().values
pl=df.low.shift().rolling(20).min().values
sw=np.zeros(N)
hs=df.m15.values
htrend=np.sign(df.h_close.values-df.h_e20.values)
sellsw=(H>ph)&(C<ph)&(C<O)&(htrend<0)&(H-ph<=1.25*A)
buysw=(L<pl)&(C>pl)&(C>O)&(htrend>0)&(pl-L<=1.25*A)
sw[sellsw]=-1;sw[buysw]=1

# Existing anti-late rule: reject extended entries.
base=np.where(sw!=0,sw,trend).copy()
impulse=np.where(base>0,impL,impS)
extension=base*ext
base[(impulse>3.0)|(extension>3.0)]=0

def filt(sig,late=None,zone=0,reentry=False):
 s=sig.copy()
 im=np.where(s>0,impL,impS)
 lateflag=(im>2.0)|(s*ext>1.5)
 if late=='both':
  bad=((s>0)&(h4<0)&(d1<0))|((s<0)&(h4>0)&(d1>0))
  s[lateflag&bad]=0
 elif late=='either':
  bad=(h4==-s)|(d1==-s)
  s[lateflag&bad]=0
 elif late=='h4':
  s[lateflag&(h4==-s)]=0
 elif late=='both2':
  h42=df.h4_trend2.values if 'h4_trend2' in df else df['h42'].values
  d12=df['d12'].values
  s[lateflag&(h42==-s)&(d12==-s)]=0
 if zone:
  oppos=np.where(s<0,df.dem.values,df.sup.values)
  blocked=(s!=0)&(oppos<zone)
  # A rejection sweep at the far side is itself a location signal.
  s[blocked]=0
 # rollover
 hour=df.time.dt.hour.values
 return s

dist=np.clip(1.65*A,8.0,18.0)
# scale minimum stop with historical volatility; live plan uses structural stops around 10-15 pts
dist=np.maximum(1.6*A,4.0)
start=400
split=start+int((N-start)*.6)

def streams(s,mx=1,tp=1.7,be=0,trail=0,keep=0,protected=0,cooldown=0,dd=None,w=None):
 p=params(tp=tp,be=be,lock=.1,trail_start=trail,keep=keep,hold=96*2,maxopen=mx,daily=4,protected=protected,cooldown=cooldown)
 st=dict(sig=s,dist=dist if dd is None else dd,p=p)
 if w is not None:st['w']=w
 return [st]

if __name__=='__main__':
 results=[];saved={}
 cases={
 'baseline':dict(),
 'late H4':dict(late='h4'),
 'late H4+D1 both':dict(late='both'),
 'late H4 or D1':dict(late='either'),
 'late H4+D1 simple':dict(late='both2'),
 'zone 1.0':dict(zone=1.),
 'zone 1.5':dict(zone=1.5),
 'zone 2.0':dict(zone=2.),
 'late both + zone1.0':dict(late='both',zone=1.),
 'late both + zone1.5':dict(late='both',zone=1.5),
 'cooldown 4':dict(cooldown=4),
 'cooldown 8':dict(cooldown=8),
 'cooldown 16':dict(cooldown=16),
 'max2 copies/adds':dict(mx=2),
 'max2 protected':dict(mx=2,protected=1),
 'TP 2.5':dict(tp=2.5),
 'TP 3.0':dict(tp=3.),
 'runner BE1.5 trail2':dict(tp=0,be=1.5,trail=2,keep=.6),
 'TP3 BE1.5 trail2':dict(tp=3,be=1.5,trail=2,keep=.6),
 }
 for name,c in cases.items():
  c=c.copy()
  late=c.pop('late',None);zone=c.pop('zone',0)
  s=filt(base,late,zone)
  r,t=evaluate(name,df,streams(s,**c),'GOLD',start,split,fixed=.05,mode='fixed')
  results.append(r);saved[name]=t
 for name,s in [('trend only',np.where(sw==0,base,0)),('sweep only',np.where(sw!=0,base,0))]:
  r,t=evaluate(name,df,streams(s),'GOLD',start,split,fixed=.05,mode='fixed');results.append(r)
 json.dump(results,open(os.path.join(HERE,'gold_results.json'),'w'),indent=2)
 import pickle
 pickle.dump(saved,open(os.path.join(HERE,'gold_trades.pkl'),'wb'))
