from common import *

DATA={}
def get(sym):
 if sym not in DATA:DATA[sym]=prep(sym)[0]
 return DATA[sym]

def build(sym,don=32,align=None,session=True,s4=120,s6=72,buyonly=None,ext=.65,climax=None,
          pullback=0,eth=None,tp=None,be=None,lock=None,ts=None,ta=None,h1be=1.,h1mode='base',maxopen=1):
 d=get(sym);N=len(d)
 if eth is None:eth=sym=='ETHUSD'
 if align is None:align=not eth
 if buyonly is None:buyonly=sym=='US100Cash'
 C=d.close.values;H=d.high.values;L=d.low.values;O=d.open.values
 atr=d.h_atr.values
 close=d.time+pd.Timedelta(minutes=15)
 hourclose=(close.dt.minute==0).values
 hc=d.h_close.values
 bull=(d.h_sma800.values>d.h_sma800p.values)|(hc>d.h_sma800.values+atr)
 bear=(d.h_sma800.values<d.h_sma800p.values)|(hc<d.h_sma800.values-atr)
 out=[]
 trs={1:6.,4:5. if sym=='US100Cash' else 4.,6:4.}
 for s,n in [(1,200),(4,s4),(6,s6)]:
  hi=d[f'h_hi{n}'].values;lo=d[f'h_lo{n}'].values
  b=(hc>hi)&bull; v=(hc<lo)&bear
  if buyonly:v[:]=False
  if s==1:
   ve=(atr/d.h_atr100.values)>1.2;b&=ve;v&=ve
  sig=np.where(hourclose,np.where(b,1,np.where(v,-1,0)),0)
  # H1 manage: shifts to next entry bar; trailing applies at hourly closes
  p=params(be=h1be,lock=0,trailmode=2,trail_atr=trs[s],hold=120*4 if s==1 else 0,
           maxopen=maxopen,bemode=1)
  out.append(dict(sig=sig,dist=1.5*atr,p=p,w=np.full(N,.5 if s==6 else 1.)))
 hi=d.high.shift().rolling(don).max().values
 lo=d.low.shift().rolling(don).min().values
 sig=np.where(C>hi,1,np.where(C<lo,-1,0))
 lvl=np.where(sig>0,hi,lo)
 if pullback:
  # Additional continuation entries on M15 pullback, only when no breakout.
  e20=d.e20.values
  pb=(C>O)&(L<=e20)&(C>e20)&(d.e20.values>d.e50.values)
  ps=(C<O)&(H>=e20)&(C<e20)&(d.e20.values<d.e50.values)
  if pullback==1:
   pb &= (d.h_e20.values>d.h_e50.values)&(hc>d.h_e20.values)
   ps &= (d.h_e20.values<d.h_e50.values)&(hc<d.h_e20.values)
  elif pullback==2:
   pb &= (d.h_e20.values>d.h_e50.values)&(d.h4.values>0)
   ps &= (d.h_e20.values<d.h_e50.values)&(d.h4.values<0)
  elif pullback==3:
   # momentum candle in H1 direction
   pb=(C-O>.6*d.atr.values)&(C>dfshift(d.high,8))&(d.h1.values>0)
   ps=(O-C>.6*d.atr.values)&(C<dfshift(d.low,8,False))&(d.h1.values<0)
  psig=np.where(pb,1,np.where(ps,-1,0))
  add=(sig==0)&(psig!=0)
  sig=np.where(add,psig,sig)
  lvl=np.where(add,C,lvl)
 entry=np.r_[O[1:],C[-1]]
 sp=d.spread_px.values
 px=np.where(sig>0,entry+sp,entry)
 keep=np.ones(N,dtype=bool)
 hours=close.dt.hour.values
 if sym=='US100Cash' and session:keep &= ~((hours>=1)&(hours<=7))
 if climax is None:climax=2.2 if eth else 2.5
 keep &= ((H-L)/np.maximum(d.atr.values,1e-9))<=climax
 if align:
  keep &= ~((sig>0)&(d.h_e20.values<=d.h_e50.values))
  keep &= ~((sig<0)&(d.h_e20.values>=d.h_e50.values))
 e=(sig*(px-lvl))/atr
 ds=sig*(px-d.h_sma20.values)/atr
 if ext:keep &= ~(e>ext)
 keep &= ~(ds>2.5)
 sig=np.where(keep,sig,0)
 if eth:
  p=params(tp=2 if tp is None else tp,be=.75 if be is None else be,lock=0 if lock is None else lock,
           hold=24*4,maxopen=maxopen,daily=4,trail_start=0 if ts is None else ts,trail_atr=0 if ta is None else ta)
 else:
  p=params(tp=0 if tp is None else tp,be=1 if be is None else be,lock=.1 if lock is None else lock,
           hold=72*4,maxopen=maxopen,daily=4,trail_start=1.5 if ts is None else ts,
           trail_atr=(2. if sym=='US100Cash' else 2.5) if ta is None else ta)
 out.append(dict(sig=sig,dist=2*atr,p=p,w=np.full(N,.75)))
 return d,out

def dfshift(x,n,high=True):
 return (x.shift().rolling(n).max() if high else x.shift().rolling(n).min()).values

def run(sym,name,subset=None,**kw):
 d,st=build(sym,**kw)
 start=300;split=start+int((len(d)-start)*.6)
 if subset=='s8':
  st=[st[3]]
 elif subset=='h1':st=st[:3]
 # S6 weight already included; convert S8 weight to live S8 risk.
 mode=kw.pop('_none',None)
 return evaluate(name,d,st,sym,start,split,risk=.002,mode='risk')

if __name__=='__main__':
 import sys
 allres={}
 syms=sys.argv[1:] or ['US100Cash','BTCUSD','ETHUSD']
 for sym in syms:
  if sym=='US100Cash':
   cases={
    'baseline':{},
    'S8 don24':dict(don=24),
    'S8 don16':dict(don=16),
    'S8 don12':dict(don=12),
    'S8 don48':dict(don=48),
    'S8 no EMA align':dict(align=False),
    'S8 24h session':dict(session=False),
    'H1 shorter 48/36':dict(s4=48,s6=36),
    'H1 shorter 72/48':dict(s4=72,s6=48),
    'H1 both directions':dict(buyonly=False),
    'add pullback H1':dict(pullback=1),
    'add pullback H1H4':dict(pullback=2),
    'add momentum':dict(pullback=3),
    'S8 don16 + H1 72/48':dict(don=16,s4=72,s6=48),
    'S8 don24 24h':dict(don=24,session=False),
   }
  else:
   cases={
    'baseline':{},
    'BE 1.0 lock .10':dict(be=1.,lock=.1),
    'BE 1.0 lock 0':dict(be=1.,lock=0),
    'BE .75 lock 0':dict(be=.75,lock=0),
    'BE 1.5 lock .25':dict(be=1.5,lock=.25),
    'no BE':dict(be=0,lock=0),
    'TP 3':dict(tp=3),
    'TP 1.5':dict(tp=1.5),
    'runner':dict(tp=0,be=1,lock=.1,ts=1.5,ta=2.5),
    'TP3 BE1 lock.1 trail':dict(tp=3,be=1,lock=.1,ts=1.5,ta=2.5),
    'H1 BE 1.5':dict(h1be=1.5),
    'H1 no BE':dict(h1be=0),
    'S8 don16':dict(don=16),
    'S8 don24':dict(don=24),
    'add pullback H1':dict(pullback=1),
    'max2':dict(maxopen=2),
   }
  allres[sym]=[]
  for name,c in cases.items():
   r,t=run(sym,name,**c);allres[sym].append(r)
  json.dump(allres,open(os.path.join(HERE,'nexus_results_'+ '_'.join(syms)+'.json'),'w'),indent=2)
