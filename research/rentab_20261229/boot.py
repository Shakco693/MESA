import pandas as pd,numpy as np
live=[(-112.28,112),(-122.77,122.5),(-79,122.6),(8.08,119.2),(-111.32,110.6),(17.68,109.8),(19.18,109.8),(-112.04,123.4),(-108,203.4),(19.66,123.5),(-136.3,119.1),(-122.45,121.6),(-123.98,123),(-128.01,124.6),(-128.1,121.4),(65.74,124.5),(63.51,124.4),(61.35,121.1),(92.01,124.2),(-127.02,124),(188.88,206.1),(-2.98,207.1),(420.49,203.1),(-4.95,203.5),(136.87,207),(102.63,205),(102.84,205.2),(-199.15,200.7),(-206.98,206.8),(98.97,207)]
R=np.array([a/b for a,b in live]);print('live AGIL n',len(R),'R',R.sum().round(2),'wr',(R>0).mean().round(2),'avg win',R[R>0].mean().round(2),'avg loss',R[R<0].mean().round(2))
df=pd.read_pickle('/workspace/rentab_mesa/trades_base.pkl');x=df[df.part=='OOS'].R.values;xa=df.R.values
rng=np.random.default_rng(1)
for nm,arr in [('OOS',x),('ALL',xa)]:
  s=rng.choice(arr,(200000,len(R))).sum(1);print(nm,'mean',s.mean().round(2),'P(sum<=live)',(s<=R.sum()).mean().round(3),'backtest wr',(arr>0).mean().round(2),'avgwin',arr[arr>0].mean().round(2))
# rolling 30-trade windows in backtest: fraction negative
cs=pd.Series(xa).rolling(30).sum();print('rolling30 frac<=live',(cs<=R.sum()).mean().round(3),'frac<0',(cs<0).mean().round(3))
