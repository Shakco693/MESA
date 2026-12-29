import sys,json
exec(open('/workspace/rentab_mesa/cand.py').read().split("C={}")[0])
def th1(s):
  f=p.H[s]['f'];return np.where((f.h_c>f.h_e50)&(f.h_e50>f.h_e200),1,np.where((f.h_c<f.h_e50)&(f.h_e50<f.h_e200),-1,0))
T={s:th1(s) for s in SYMS}
def contra(s): return (T[s]==-F[s]['side'])&(F[s]['side']!=0)
# how many base trades are contra?
p.setcfg({})
for part in ['IS','OOS']:
  rows=p.portfolio(part);a=pd.DataFrame(rows)
  a['contra']=[contra(q['sym'])[q['i']] for q in rows]
  print(part,a.groupby(['sym','contra']).R.agg(['count','sum']).round(1).to_string())
C={'th1_contra_all':{s:contra(s) for s in SYMS},
   'th1_contra_crypto':{s:contra(s) for s in ['BTCUSD','ETHUSD']},
   'th1_contra_sells':{s:contra(s)&(F[s]['side']<0) for s in SYMS},
   'th1_contra_noGOLD':{s:contra(s) for s in ['BTCUSD','ETHUSD','US100Cash']}}
for s in SYMS: C['th1_contra_'+s]={s:contra(s)}
for k in C:
  out=evalcfg(p,{},C[k],persym=False)
  print('==',k,'| IS',fmtp(out['IS']),'| OOS',fmtp(out['OOS']));sys.stdout.flush()
