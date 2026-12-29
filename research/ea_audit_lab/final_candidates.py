from nexus import *
import copy

def momentum(sym,don=32,strict=True,**kw):
 d,st=build(sym,don=don,**kw)
 C,H,L,O=[d[c].values for c in ['close','high','low','open']]
 hi=d.high.shift().rolling(8).max().values
 lo=d.low.shift().rolling(8).min().values
 pb=(C-O>.6*d.atr.values)&(C>hi)&(d.h1.values>0)
 ps=(O-C>.6*d.atr.values)&(C<lo)&(d.h1.values<0)
 sig=np.where(pb,1,np.where(ps,-1,0))
 entry=np.r_[O[1:],C[-1]]
 px=np.where(sig>0,entry+d.spread_px.values,entry)
 lvl=np.where(sig>0,hi,lo) if strict else C
 atr=d.h_atr.values
 hours=(d.time+pd.Timedelta(minutes=15)).dt.hour.values
 keep=np.ones(len(d),bool)
 if sym=='US100Cash':keep &= ~((hours>=1)&(hours<=7))
 keep &= ((H-L)/np.maximum(d.atr.values,1e-9))<=(2.2 if sym=='ETHUSD' else 2.5)
 keep &= ~(sig*(px-lvl)/atr>.65)
 keep &= ~(sig*(px-d.h_sma20.values)/atr>2.5)
 sig=np.where(keep,sig,0)
 orig=build(sym,don=don,**kw)[1][3]['sig']
 # A primary breakout blocked by a filter must not be replaced by a secondary signal.
 dh=d.high.shift().rolling(don).max().values
 dl=d.low.shift().rolling(don).min().values
 primary=(C>dh)|(C<dl)
 st[3]=dict(st[3]);st[3]['sig']=np.where(primary,orig,sig)
 return d,st

def ev(sym,name,st,res):
 d=get(sym);start=300;split=start+int((len(d)-start)*.6)
 r,_=evaluate(name,d,st,sym,start,split,risk=.002,mode='risk')
 res.append(r)

if __name__=='__main__':
 res={}
 res['US100Cash']=[]
 ev('US100Cash','momentum original level',momentum('US100Cash',strict=False)[1],res['US100Cash'])
 ev('US100Cash','momentum strict',momentum('US100Cash',strict=True)[1],res['US100Cash'])
 ev('US100Cash','don16 + momentum strict',momentum('US100Cash',don=16,strict=True)[1],res['US100Cash'])
 res['ETHUSD']=[]
 runner=dict(tp=0,be=1,lock=.1,ts=1.5,ta=2.5)
 for name,kw in [('runner24',runner),('runner72',runner)]:
  d,st=build('ETHUSD',**kw)
  if name=='runner72':st[3]['p'][5]=72*4
  ev('ETHUSD',name,st,res['ETHUSD'])
 d,st=build('ETHUSD',align=True,don=16,**runner);st[3]['p'][5]=72*4
 ev('ETHUSD','align runner72 don16',st,res['ETHUSD'])
 d,st=build('ETHUSD',align=True,pullback=1,**runner);st[3]['p'][5]=72*4
 ev('ETHUSD','align runner72 + pullback',st,res['ETHUSD'])
 d,st=momentum('ETHUSD',align=True,**runner);st[3]['p'][5]=72*4
 ev('ETHUSD','align runner72 + momentum',st,res['ETHUSD'])
 d,st=build('ETHUSD',**runner);st[3]['p'][5]=72*4
 ev('ETHUSD','runner72 repeat',st,res['ETHUSD'])

 # ETH: counter-trend trades at half size instead of blocking, plus runner exits
 d,st=build('ETHUSD',**runner);st[3]['p'][5]=72*4
 s=st[3]['sig']
 contre=((s>0)&(d.h_e20.values<=d.h_e50.values))|((s<0)&(d.h_e20.values>=d.h_e50.values))
 st[3]=dict(st[3]);st[3]['w']=np.where(contre,.375,.75)
 ev('ETHUSD','runner72 half countertrend',st,res['ETHUSD'])

 # ETH wider stops to reduce spread impact
 for mult in [3.0,4.0]:
  d,st=build('ETHUSD',**runner);st[3]=dict(st[3]);st[3]['dist']=mult*d.h_atr.values;st[3]['p'][5]=72*4
  ev('ETHUSD',f'runner72 SL{mult}',st,res['ETHUSD'])

 res['BTCUSD']=[]
 d,st=momentum('BTCUSD',**{})
 ev('BTCUSD','momentum strict',st,res['BTCUSD'])
 json.dump(res,open(os.path.join(HERE,'final_candidates.json'),'w'),indent=2)
