import sys,json
sys.path.insert(0,'/workspace/cierre_positivo');sys.path.insert(0,'/workspace/mesa_blocks')
import os;os.chdir('/workspace/cierre_positivo')
from lab2 import *
p=Lab2()
def lh(s): return p.H[s]['f']['local'].dt.hour.values
def feat(s):
  o=p.H[s];d=o['d'];f=o['f'];c=d.close;e20=ema(c,20);a=atr(d)
  return dict(ext=(f.side.values*(c-e20)/a).values, side=f.side.values, pat=f.pat.values, hc=f.h_c.values, he20=f.h_e20.values)
F={s:feat(s) for s in SYMS}
def hb(s,hours): return np.isin(lh(s),hours)
C={}
C['base']=None
C['A_gold_us100_lh4-5']={'GOLD':hb('GOLD',[4,5]),'US100Cash':hb('US100Cash',[4,5])}
C['A2_gold_lh4-5']={'GOLD':hb('GOLD',[4,5])}
C['A3_us100_lh3-5']={'US100Cash':hb('US100Cash',[3,4,5])}
C['B_eth_rup_buy_lh7-15']={'ETHUSD':hb('ETHUSD',range(7,16))&(F['ETHUSD']['pat']==2)&(F['ETHUSD']['side']==1)}
C['C_eth_lh12-13']={'ETHUSD':hb('ETHUSD',[12,13])}
C['asia_all_lh18-1']={s:hb(s,[18,19,20,21,22,23,0,1]) for s in SYMS}
C['prelondon_all_lh22-1']={s:hb(s,[22,23,0,1]) for s in SYMS}
C['prelondon_lh0-1']={s:hb(s,[0,1]) for s in SYMS}
C['postasia_lh2']={s:hb(s,[2]) for s in SYMS}
for x in [1.0,1.3,1.6]:
  C['D_ext>%.1f'%x]={s:F[s]['ext']>x for s in SYMS}
C['E_h1close_side']={s:(F[s]['side']*(F[s]['hc']-F[s]['he20'])<0) for s in SYMS}
C['E2_eth_h1close_side']={'ETHUSD':(F['ETHUSD']['side']*(F['ETHUSD']['hc']-F['ETHUSD']['he20'])<0)}
which=sys.argv[1:] or list(C)
res={}
for k in which:
  out=evalcfg(p,{},C[k],persym=True);res[k]=out
  print('==',k);
  for part in ['IS','OOS']: print(' ',part,fmtp(out[part]))
  for s in SYMS: print('   ',s,'IS',fmtp(out['IS '+s]) if out['IS '+s] else '-','| OOS',fmtp(out['OOS '+s]) if out['OOS '+s] else '-')
  sys.stdout.flush()
json.dump(res,open('/workspace/rentab_mesa/cand_%s.json'%('all' if not sys.argv[1:] else sys.argv[1]),'w'),default=str)
