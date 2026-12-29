from nexus import *

# Approximate advisor entries. Targets are structural extremes known at the signal close.
res=[]
for sym in ['BTCUSD','ETHUSD']:
 d=get(sym);N=len(d)
 hc=d.h_close.values;atr=d.h_atr.values
 O,H,L,C,SP=[d[c].values for c in ['open','high','low','close','spread_px']]
 hourly=((d.time+pd.Timedelta(minutes=15)).dt.minute==0).values
 sig=np.where((hc>d.h_e20.values)&(d.h_e20.values>d.h_e50.values),1,
      np.where((hc<d.h_e20.values)&(d.h_e20.values<d.h_e50.values),-1,0))
 cross=np.sign(d.h_close.values-d.h_e20.values)
 sig=np.where(hourly&(cross!=pd.Series(cross).shift(4).values),sig,0)
 hi=d.high.shift().rolling(48).max().values;lo=d.low.shift().rolling(48).min().values
 hi2=d.high.shift().rolling(120).max().values;lo2=d.low.shift().rolling(120).min().values
 start=300;split=start+int((N-start)*.6)
 for name in ['original TP1','TP1 beyond BE']:
  out={'sym':sym,'name':name}
  for lab,a,b,mult in [('IS',start,split,1.),('OOS',split,N,1.),('STRESS',split,N,1.5)]:
   rows=[];free=a
   for k in np.flatnonzero(sig):
    i=k+1
    if i<a or i<free or i>=b:continue
    s=int(sig[k]);R=1.5*atr[k]
    if not np.isfinite(R) or R<=0:continue
    sp=SP[i]*mult
    entry=O[i]+(sp if s>0 else 0)
    candidates=sorted(set(float(x*s- entry*s) for x in ([hi[k],hi2[k]] if s>0 else [lo[k],lo2[k]]) if np.isfinite(x)))
    candidates=[x for x in candidates if x>=.5*atr[k]]
    if name=='TP1 beyond BE':
     candidates=[x for x in candidates if x>=1.35*R]
     if not candidates:candidates=[max(1.5*R,1.5*R)]
    if not candidates:continue
    tp=entry+s*candidates[0];sl=entry-s*R
    for j in range(i,b):
     sj=SP[j]*mult
     op=O[j]+(sj if s<0 else 0);hi_=H[j]+(sj if s<0 else 0);lo_=L[j]+(sj if s<0 else 0);cl=C[j]+(sj if s<0 else 0)
     done=True
     if (s>0 and lo_<=sl) or (s<0 and hi_>=sl):
       px=op if s*(op-sl)<=0 else sl
     elif (s>0 and hi_>=tp) or (s<0 and lo_<=tp):
       px=op if s*(op-tp)>=0 else tp
     elif j-i+1>=96 or j==b-1:px=cl
     else:
       done=False
       fav=(hi_-entry)/R if s>0 else (entry-lo_)/R
       if fav>=1:
         ns=entry+s*.1*R
         if s*(ns-sl)>0 and s*(cl-ns)>0:sl=ns
     if done:break
    rows.append(dict(i=i,j=j,dir=s,r=s*(px-entry)/R,dist=R,s=3,w=.75,mfe=0,wr=s*(px-entry)/R*.75,time=d.time.iloc[i],exit=d.time.iloc[j]))
    free=j+1
   out[lab]=metrics(pd.DataFrame(rows),d,a,b,sym,risk=.002)
  res.append(out)
  print(sym,name,' | '.join("%s: n=%d %.1f/m PF%.2f R%+.1f DD%.1f G%d"%(k,out[k]['n'],out[k]['tpm'],out[k]['pf'],out[k]['R'],out[k]['dd'],out[k]['g']) for k in ['IS','OOS','STRESS']),flush=True)
json.dump(res,open(os.path.join(HERE,'advisor_results.json'),'w'),indent=2)
