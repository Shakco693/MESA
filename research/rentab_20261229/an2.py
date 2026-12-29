import pandas as pd,numpy as np
df=pd.read_pickle('/workspace/rentab_mesa/trades_base.pkl')
df['lh']=(df.entry-pd.Timedelta(hours=6)).dt.hour
def pf(x):
  g=x[x>0].sum();l=-x[x<0].sum();return round(g/l,2) if l else 99
pd.set_option('display.width',250)
for s in ['ETHUSD','BTCUSD','GOLD','US100Cash']:
  t=df[df.sym==s].groupby(['lh','part']).R.agg(n='count',R='sum').unstack('part').fillna(0)
  print(s);print(t.round(1).T.to_string());print()
e=df[df.sym=='ETHUSD'].copy();e['b']=pd.cut(e.lh,[-1,7,13,15,23])
print(e.groupby(['pat','side','b','part']).R.agg(n='count',R='sum',PF=pf).unstack('part').round(2).to_string())
print(df.groupby(['sym','side','part']).R.agg(n='count',R='sum',PF=pf).unstack('part').round(2).to_string())
print(df.groupby(['sym','qual','part']).R.agg(n='count',R='sum',PF=pf).unstack('part').round(2).to_string())
