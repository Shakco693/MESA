from gold3 import *
import copy

def sizing(t,legacy='fixed',h1='fixed',runner_stream=None):
 lots=np.zeros(len(t))
 for k,row in enumerate(t.itertuples()):
  mode=h1 if runner_stream is not None and int(row.s)==runner_stream else legacy
  ix=int(row.i)-1
  if mode=='mixed':
   aligned=(h4[ix]==row.dir and d1[ix]==row.dir)
   mode='.20' if aligned else 'fixed'
  if mode=='fixed':lots[k]=.05
  else:
   risk=float(mode)
   lots[k]=np.floor(EQ*risk/100/(row.dist*100)/.01+1e-9)*.01
 return t.r.values*t.dist.values*100*lots

def dollar(t,u):
 if len(t)==0:return {}
 order=np.argsort(t.j.values,kind='stable')
 eq=np.r_[0,np.cumsum(u[order])]
 daily=pd.Series(u,index=(pd.to_datetime(t.exit)-pd.Timedelta(hours=8)).dt.date).groupby(level=0).sum()
 return dict(usd=round(float(u.sum()),2),g=int((u>100).sum()),ddusd=round(float(np.max(np.maximum.accumulate(eq)-eq)),2),
 avgW=round(float(u[u>0].mean()),2) if np.any(u>0) else 0,avgL=round(float(u[u<0].mean()),2) if np.any(u<0) else 0,
 posdays=round(float((daily>0).mean()*100),1))

def portfolio(late=True,zone=1.,runner=True):
 s=filt(base,late='both' if late else None,zone=zone)
 # Preserve confirmed liquidity-sweep rejections near zones.
 if zone:
  base2=filt(base,late='both' if late else None)
  s=np.where((sw!=0)&(base!=0),base2,s)
 b=streams(s)[0]
 if not runner:return [b]
 h_=hs(h1sig(),trail=4,tp=10)
 b['p'][7]=1;h_['p'][7]=1
 return [h_,b]

if __name__=='__main__':
 res={}
 cases=[
 ('baseline',streams(base),None,[('fixed','fixed')]),
 ('baseline sizing',streams(base),None,[('.20','fixed'),('.25','fixed'),('mixed','fixed')]),
 ('final',portfolio(),0,[('fixed','.20'),('mixed','.20'),('.20','.20'),('.25','.25'),('fixed','.25')]),
 ('final zone1.5',portfolio(zone=1.5),0,[('mixed','.20')]),
 ('final runner only filter late',portfolio(zone=0),0,[('mixed','.20')]),
 ]
 for name,st,rs,sizes in cases:
  for lab,a,z,sp in [('IS',start,split,1),('OOS',split,N,1),('STRESS',split,N,1.5)]:
   t=simulate(df,st,a,z,sp)
   m=metrics(t,df,a,z,'GOLD',mode='fixed')
   for lg,hh in sizes:
    u=sizing(t,lg,hh,rs)
    dd=dollar(t,u)
    key=f'{name} | legacy {lg} | H1 {hh}'
    res.setdefault(key,{})[lab]={**m,**dd}
    print(key,lab,"n=%d %.1f/m PF%.2f R%+.1f DD%.1f"%(m['n'],m['tpm'],m['pf'],m['R'],m['dd']),dd)
 # daily positive: include baseline
 json.dump(res,open(os.path.join(HERE,'gold_final_results.json'),'w'),indent=2)
 print('split',df.time.iloc[start],df.time.iloc[split],df.time.iloc[-1])
