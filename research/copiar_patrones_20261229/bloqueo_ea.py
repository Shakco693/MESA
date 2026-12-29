
import pickle,pandas as pd,numpy as np
RISK_USD=81495.50*0.0025; SPLIT=pd.Timestamp('2025-05-26')
E=pickle.load(open('/workspace/aprender_ganadoras/ea_trades.pkl','rb')); M=pickle.load(open('/workspace/aprender_ganadoras/mesa_trades.pkl','rb'))
for sym in ['GOLD','BTCUSD']:
    e=E[sym]; m=M[sym]
    lo=e.entry_utc.min(); hi=e.entry_utc.max(); m=m[(m.entry>=lo)&(m.entry<=hi)]
    same=[];opp=[]
    for r in m.itertuples():
        op=e[(e.entry_utc<=r.entry)&(e.exit_utc>r.entry)]
        same.append((op.dir==r.side).any()); opp.append((op.dir==-r.side).any())
    m=m.assign(same=same,opp=opp)
    for per,(a,b) in {'IS':(lo,SPLIT),'OOS':(SPLIT,hi)}.items():
        x=m[(m.entry>=a)&(m.entry<b)]
        print(sym,per,'MESA n',len(x),'bloq misma dir por EA',int(x.same.sum()),'R %.1f'%x[x.same].R.sum(),'usd %.0f'%(x[x.same].R.sum()*RISK_USD),
              '| bloq anti-hedge',int(x.opp.sum()),'usd %.0f'%(x[x.opp].R.sum()*RISK_USD),'| golazos bloq',int((x[x.same|x.opp].R*RISK_USD>100).sum()))
