from gold2 import *

df['spread_px']=np.maximum(df.spread.fillna(0)*.01,.50)
hc=df.h_close.values
hourly=((df.time+pd.Timedelta(minutes=15)).dt.minute==0).values
ah=df.h_atr.values
bull=(hc>df.h_sma800.values)&(df.h_e20.values>df.h_e50.values)
bear=(hc<df.h_sma800.values)&(df.h_e20.values<df.h_e50.values)
lo4=df.low.rolling(4).min().values;hi4=df.high.rolling(4).max().values
op4=df.open.shift(3).values

def h1sig(kind='both',anti=True):
 don=np.where(hourly&(hc>df.h_hi24.values)&bull,1,
      np.where(hourly&(hc<df.h_lo24.values)&bear,-1,0))
 pb=hourly&bull&(lo4<=df.h_e20.values+.3*ah)&(hc>df.h_e20.values)&(hc>op4)
 ps=hourly&bear&(hi4>=df.h_e20.values-.3*ah)&(hc<df.h_e20.values)&(hc<op4)
 pull=np.where(pb,1,np.where(ps,-1,0))
 if kind=='don':s=don.copy()
 elif kind=='pull':s=pull.copy()
 else:s=np.where(don!=0,don,pull)
 if anti:
  s=np.where(np.abs(hc-df.h_sma20.values)>2.5*ah,0,s)
 return s

def hs(s,mx=1,trail=4.,be=1.5,tp=0):
 return dict(sig=s,dist=1.5*ah,p=params(tp=tp,be=be,lock=.1,trailmode=2,trail_atr=trail,hold=96*5,maxopen=mx))

if __name__=='__main__':
 res={}
 saved={}
 def ev(name,st,**kw):
  params2=dict(risk=.0025,mode='risk');params2.update(kw)
  r,t=evaluate(name,df,st,'GOLD',start,split,**params2);res[name]=r;saved[name]=t
  return t

 for kind in ['don','pull','both']:
  for trail in [3,4,5]:
   ev(f'H1 {kind} trail{trail}',[hs(h1sig(kind),trail=trail)])

 b=streams(base)[0]
 late=streams(filt(base,late='both'))[0]
 # shared single slot
 ev('shared base + H1',[hs(h1sig()),b])
 # independent parallel slots: approximate by summing separate simulations
 for nm,base_st in [('base',b),('late',[late][0])]:
  h_=hs(h1sig())
  # Merged implementation below uses C per-strategy capacity only if equal streams.
 
 # Use dedicated second slot for H1: per-strategy max 1, preserves anti-hedge.
 for nm,bb in [
   ('base',streams(base,mx=1)[0]),
   ('late',streams(filt(base,late='both'),mx=1)[0]),
   ('zone1',streams(filt(base,zone=1),mx=1)[0]),
   ('zone1.5',streams(filt(base,zone=1.5),mx=1)[0]),
   ('late+zone1',streams(filt(base,late='both',zone=1),mx=1)[0])]:
   bb['p'][7]=1
   hh=hs(h1sig());hh['p'][7]=1
   ev(f'parallel {nm} + H1',[hh,bb])
   ev(f'parallel {nm} + H1 fixed', [hh,bb],mode='fixed')

 ev('base fixed',streams(base),mode='fixed')
 ev('base risk .20',streams(base),risk=.002)
 ev('late fixed',streams(filt(base,late='both')),mode='fixed')
 # relaxed H1 alignment: trades when H1 short-term EMA allows, to recover frequency
 relaxed=np.zeros(N)
 rb=(C>O)&(C>e20)&(df.low.values<=e20+.5*A)&(df.rsi.values<72)&(df.h42.values>0)
 rs=(C<O)&(C<e20)&(df.high.values>=e20-.5*A)&(df.rsi.values>28)&(df.h42.values<0)
 # H4 aligned pullbacks blocked by H1
 rb &= (df.h4.values>0)&(h1<0)
 rs &= (df.h4.values<0)&(h1>0)
 relaxed[rb]=1;relaxed[rs]=-1
 relaxed[(np.where(relaxed>0,impL,impS)>2)|(relaxed*ext>1.5)]=0
 ev('relaxed H4 pullback only',[dict(sig=relaxed,dist=dist,p=streams(base)[0]['p'])])
 combo=np.where(base!=0,base,relaxed)
 ev('base + relaxed H4 pullback',streams(combo),mode='fixed')
 combo2=filt(combo,late='both',zone=1.)
 ev('late+zone1 + relaxed',streams(combo2),mode='fixed')

 for nm,c in {
 'max2 fixed':dict(mx=2),
 'max2 BE1.5':dict(mx=2,be=1.5,protected=1),
 }.items():
  ev(nm,streams(base,**c),mode='fixed')

 json.dump(res,open('gold3_results.json','w'),indent=2)

 print('--- live gold history resized ---')
 tr=pd.read_csv('files/NEXUS_TRADES_FULL.csv')
 a=tr[tr.e_source=='AUTO'].copy()
 for lab,risk in [('actual',None),('0.20%',.002),('0.25%',.0025)]:
  if risk is None:u=a.net
  else:
   sl=a.e_sl_pts*.01
   lots=np.floor(EQ*risk/(sl*100)/.01)*.01
   u=np.where(a.e_lot>0,a.net/a.e_lot*lots,0)
  u=pd.Series(np.asarray(u))
  print(lab,'n',len(u),'net %.2f'%u.sum(),'golazos',int((u>100).sum()),'PF %.2f'%(u[u>0].sum()/-u[u<0].sum()),'avgW %.2f avgL %.2f'%(u[u>0].mean(),u[u<0].mean()))
