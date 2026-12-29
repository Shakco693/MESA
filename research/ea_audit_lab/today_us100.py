import json,pandas as pd,numpy as np
d=json.load(open('/workspace/ea_audit_lab/mesa/data/grafico_US100Cash.json'))
fs={}
for k in ['H4','H1','M15']:
 a=pd.DataFrame(d[k]['velas']).iloc[:,:5]
 a.columns=['t','o','h','l','c']
 a['time']=pd.to_datetime(a.t,unit='ms')
 fs[k]=a
for k,f in fs.items():
 print(k,f.time.iloc[0],f.time.iloc[-1])
h=fs['H1'];m=fs['M15']
pc=h.c.shift()
tr=pd.concat([h.h-h.l,(h.h-pc).abs(),(h.l-pc).abs()],axis=1).max(axis=1)
h['atr']=tr.rolling(14).mean()
h['e20']=h.c.ewm(span=20,adjust=False).mean()
h['e50']=h.c.ewm(span=50,adjust=False).mean()
h['sma20']=h.c.rolling(20).mean()
for n in [24,48,72,120]:
 h[f'hi{n}']=h.h.shift().rolling(n).max()
 pc2=h.c
m['hi32']=m.h.shift().rolling(32).max();m['lo32']=m.l.shift().rolling(32).max()*0+m.l.shift().rolling(32).min()
m['hi16']=m.h.shift().rolling(16).max();m['lo16']=m.l.shift().rolling(16).min()
mp=m.c.shift()
m['atr']=pd.concat([m.h-m.l,(m.h-mp).abs(),(m.l-mp).abs()],axis=1).max(axis=1).rolling(14).mean()
print('M15 breakouts')
for i,r in m.iterrows():
 ct=r.time+pd.Timedelta(minutes=15); loc=ct-pd.Timedelta(hours=8)
 if loc<pd.Timestamp('2026-12-28 10:27'):continue
 hh=h[h.time+pd.Timedelta(hours=1)<=ct]
 if len(hh)==0:continue
 x=hh.iloc[-1]
 tags=[]
 for n in [16,32]:
  if r.c>r[f'hi{n}']:tags.append(f'B{n}')
  if r.c<r[f'lo{n}']:tags.append(f'S{n}')
 if not tags:continue
 sig=1 if tags[0].startswith('B') else -1
 lvl=r.hi32 if sig>0 else r.lo32
 print(loc,ct,'srv',','.join(tags),'c',round(r.c,2),'ext32 %.2f'%(sig*(r.c-lvl)/x.atr),'dist %.2f'%(sig*(r.c-x.sma20)/x.atr),'climax %.2f'%((r.h-r.l)/r.atr),'H1 %.2f EMA %.2f/%.2f'%(x.c,x.e20,x.e50))
print('H1 today')
for i,r in h.iterrows():
 ct=r.time+pd.Timedelta(hours=1);loc=ct-pd.Timedelta(hours=8)
 if loc>=pd.Timestamp('2026-12-28 10:00'):
  print(loc,'close srv',ct,round(r.c,2),'hi24/48/72/120',[round(r[f'hi{n}'],1) for n in [24,48,72,120]],'atr',round(r.atr,1),'ema',round(r.e20,1),round(r.e50,1))
