import pandas as pd,numpy as np
df=pd.read_pickle('/workspace/rentab_mesa/trades_base.pkl')
df['lh']=(df.entry-pd.Timedelta(hours=6)).dt.hour
df['buck']=pd.cut(df.lh,[-1,1,3,5,7,11,15,19,23],labels=['00-01','02-03','04-05','06-07','08-11','12-15','16-19','20-23'])
def pf(x):
  g=x[x>0].sum();l=-x[x<0].sum();return round(g/l,2) if l else 99
pd.set_option('display.width',250)
for key in [['buck'],['sym','buck'],['sym','pat']]:
  t=df.groupby(key+['part']).R.agg(n='count',R='sum',PF=pf).unstack('part')
  print(t.round(2).to_string());print()
