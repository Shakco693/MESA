import sys,json,time
sys.path.insert(0,'/workspace/mesa_blocks/repo')
import pandas as pd,numpy as np
from mesa import estrategia_mom as mom, estrategia_squeeze as sqz
fam=sys.argv[1]; sym=sys.argv[2]
d=pd.read_csv('/workspace/mesa_blocks/midas/%s_H1.csv'%sym,parse_dates=['time']).drop_duplicates('time').set_index('time').sort_index()
d=d[d.index>='2022-06-01']
d['sp']=np.where(d.spread>0,d.spread*0.01,{'BTCUSD':30.,'ETHUSD':2.5,'GOLD':.45}[sym])
agg={'open':'first','high':'max','low':'min','close':'last'}
h4=d[['open','high','low','close']].resample('4h').agg(agg).dropna()
M=mom if fam=='MOM' else sqz
P=M.ParamsMOM() if fam=='MOM' else M.ParamsSQZ()
maxh=getattr(P,'max_hold_horas',168) or 168
W=420;tr=[];usadas=set();i=W;n=len(d)
O,H,L,C,SP=[d[k].values for k in ['open','high','low','close','sp']]
idx=d.index
start=np.searchsorted(idx,pd.Timestamp('2023-01-01'))
i=max(W,start)
while i<n-1:
  win=d.iloc[i-W+1:i+1][['open','high','low','close']]
  if fam=='MOM': s,_=mom.evaluar(win,float(SP[i]),sym,usadas,P,tz_velas='Europe/Athens')
  else:
    h4w=h4[h4.index+pd.Timedelta(hours=4)<=idx[i]+pd.Timedelta(hours=1)].iloc[-300:]
    s,_=sqz.evaluar(win,float(SP[i]),sym,usadas,P,h4=h4w)
  if s is None: i+=1;continue
  side=s.lado; e=C[i]+(SP[i] if side>0 else 0); dist=s.dist_sl; sl=e-side*dist; tp=e+side*P.tp_r*dist; best=e; a=s.atr
  j=i+1;res=None
  while j<n and j<=i+maxh:
    off=SP[j] if side<0 else 0
    hi,lo,op=H[j]+off,L[j]+off,O[j]+off
    adv=lo if side>0 else hi; fav=hi if side>0 else lo
    if (adv-sl)*side<=0: px=op if (op-sl)*side<0 else sl; res=(px-e)*side/dist;break
    if (fav-tp)*side>=0: res=P.tp_r;break
    if (fav-best)*side>0: best=fav
    ns,_=M.calcular_stop_gestion(e,side,a,dist,sl,best,P)
    if ns is not None: sl=ns
    j+=1
  if res is None: j=min(j,n-1); res=((C[j]+(SP[j] if side<0 else 0))-e)*side/dist
  tr.append(dict(t=str(idx[i]),exit=str(idx[min(j,n-1)]),side=int(side),R=float(res)))
  i=j+1 if True else i+1   # 1 position at a time per family/symbol
json.dump(tr,open('/workspace/rentab_mesa/h1_%s_%s.json'%(fam,sym),'w'))
print(fam,sym,len(tr))
