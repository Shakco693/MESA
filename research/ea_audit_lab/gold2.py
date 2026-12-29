from gold import *

# Use historical recorded spread, with the same floor as the previous gold study.
df['spread_px']=np.clip(np.maximum(df.spread.fillna(0)*.01,.35),.35,2.4)

def make_sweep(n=20):
 hi=df.high.shift().rolling(n).max().values
 lo=df.low.shift().rolling(n).min().values
 diff=df.h_e20.values-df.h_e50.values
 ah=df.h_atr.values
 rng=np.maximum(H-L,1e-9)
 upper=H-np.maximum(O,C);lower=np.minimum(O,C)-L
 s=np.zeros(N)
 sell=(diff<=-.15*ah)&(H-hi>=.05*A)&(H-hi<=1.25*A)&(C<hi)&((C<O)|(upper>=.35*rng))
 buy=(diff>=.15*ah)&(lo-L>=.05*A)&(lo-L<=1.25*A)&(C>lo)&((C>O)|(lower>=.35*rng))
 s[buy]=1;s[sell]=-1
 dd=np.where(s<0,np.maximum(H+.2*A-C,.5*A),np.maximum(C-(L-.2*A),.5*A))
 return s,dd

if __name__=='__main__':
 res=[]
 def ev(name,st,**kw):
  r,t=evaluate(name,df,st,'GOLD',start,split,**kw);res.append(r);return t
 df0=df
 print('historical spread')
 ev('base hist spread',streams(base),mode='fixed')
 ev('late both hist spread',streams(filt(base,late='both')),mode='fixed')
 ev('zone1.5 hist spread',streams(filt(base,zone=1.5)),mode='fixed')

 # H1 trend breakouts and pullbacks, operable by GOLD_NEXUS.
 hc=df.h_close.values
 cl=df.time+pd.Timedelta(minutes=15)
 hourly=(cl.dt.minute==0).values
 ah=df.h_atr.values
 bull=(hc>df.h_sma800.values)&(df.h_e20.values>df.h_e50.values)
 bear=(hc<df.h_sma800.values)&(df.h_e20.values<df.h_e50.values)
 for n in [24,48,72,120]:
  b=hourly&(hc>df[f'h_hi{n}'].values)&bull
  v=hourly&(hc<df[f'h_lo{n}'].values)&bear
  for mode in ['long','both']:
   s=np.where(b,1,np.where(v if mode=='both' else False,-1,0))
   p=params(tp=0,be=1.5,lock=.1,trailmode=2,trail_atr=5,hold=96*5,maxopen=1)
   ev(f'H1 DON{n} {mode}',[dict(sig=s,dist=1.5*ah,p=p)],risk=.002)

 # H1 pullback
 s=np.zeros(N)
 # Derive H1 low/high from M15 current and previous 3 bars only at hourly close.
 lo4=df.low.rolling(4).min().values;hi4=df.high.rolling(4).max().values
 op4=df.open.shift(3).values
 pb=hourly&bull&(lo4<=df.h_e20.values+.3*ah)&(hc>df.h_e20.values)&(hc>op4)
 ps=hourly&bear&(hi4>=df.h_e20.values-.3*ah)&(hc<df.h_e20.values)&(hc<op4)
 for mode in ['long','both']:
  s=np.where(pb,1,np.where(ps if mode=='both' else False,-1,0))
  for ex in ['tp2','run']:
   p=params(tp=2 if ex=='tp2' else 0,be=1,lock=.1,trailmode=2 if ex=='run' else 0,trail_atr=3 if ex=='run' else 0,hold=96*2)
   ev(f'H1 pullback {mode} {ex}',[dict(sig=s,dist=1.5*ah,p=p)],risk=.002)

 for n in [12,20]:
  s,dd=make_sweep(n)
  for tp in [1.7,3,4]:
   p=params(tp=tp,be=1.5 if tp>=3 else 0,lock=.05,hold=192)
   ev(f'sweep{n} TP{tp}',[dict(sig=s,dist=dd,p=p)],risk=.0025)

 # momentum continuation H1
 dc=df.h_close.diff(4)
 for mode in ['long','both']:
  b=hourly&bull&(hc>df.high.shift().rolling(16).max().values)&(C>O)
  v=hourly&bear&(hc<df.low.shift().rolling(16).min().values)&(C<O)
  s=np.where(b,1,np.where(v if mode=='both' else False,-1,0))
  p=params(tp=3,be=1.5,lock=.1,hold=96*3)
  ev(f'H1 mom16 {mode}',[dict(sig=s,dist=1.5*ah,p=p)],risk=.002)

 json.dump(res,open('gold2_results.json','w'),indent=2)
