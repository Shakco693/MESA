from nexus import *
cases={
'baseline':dict(),
'BE1 lock.1':dict(be=1,lock=.1),
'align H1':dict(align=True),
'align + BE1':dict(align=True,be=1,lock=.1),
'runner':dict(tp=0,be=1,lock=.1,ts=1.5,ta=2.5),
'align runner':dict(align=True,tp=0,be=1,lock=.1,ts=1.5,ta=2.5),
'align runner3':dict(align=True,tp=0,be=1,lock=.1,ts=1.5,ta=3),
'align TP3':dict(align=True,tp=3,be=1,lock=.1),
'align BE1.5':dict(align=True,be=1.5,lock=.25),
}
res=[]
for n,c in cases.items():
 r,t=run('ETHUSD',n,**c);res.append(r)
json.dump(res,open('eth_corrected.json','w'),indent=2)
