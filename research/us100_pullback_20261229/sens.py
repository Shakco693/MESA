exec(open('/workspace/us100_pullback_20261229/bt_filters.py').read().split('base=run(None)')[0])
base=run(None)
key=lambda q:(q['sym'],q['i'])
def removed(rows,part,sym=None):
  b={key(q):q for q in base[part] if sym is None or q['sym']==sym}; k={key(q) for q in rows}
  rem=[q for kk,q in b.items() if kk not in k]
  return sum(q['R']>0 for q in rem), sum(q['usd']>100 for q in rem), len(rem)
def adxfall(g,w): return g['adx']<pd.Series(g['adx']).shift(w).values
V={'BASE':None}
for thr in [18,20,22]:
  for w in [8,16,24]:
    V[f'ADX<{thr}_cae{w//4}h']=(lambda thr,w:(lambda g:(g['adx']<thr)&adxfall(g,w)))(thr,w)
V['ext>0.6']=lambda g:g['ext']>0.6
V['ext>0.8']=lambda g:g['ext']>0.8
V['ADX<20cae4h_o_ext>0.6']=lambda g:((g['adx']<20)&adxfall(g,16))|(g['ext']>0.6)
def per(rows,sym):
  r=[q for q in rows if q['sym']==sym]
  a=pd.DataFrame(r); 
  if not len(a): return ''
  a['y']=pd.DatetimeIndex(a.entry).year.astype(str)+np.where(pd.DatetimeIndex(a.entry).month<=6,'a','b')
  return ' '.join(f"{y}:{v:+.1f}" for y,v in a.groupby('y').R.sum().items())
for nm,fn in V.items():
  r=base if fn is None else run(mk(fn,('US100Cash',),(1,)))
  out=[nm.ljust(24)]
  for pt in ['IS','OOS']:
    s=st(r[pt],pt,'US100Cash'); w,gl,n=removed(r[pt],pt,'US100Cash'); P=st(r[pt],pt)
    out.append(f"{pt} US100 n={s['n']} wr={s['wr']} PF={s['pf']} R={s['R']:+} verdes={s['green']} gol={s['gol']} quita={n}/{w}g/{gl}gol | cartera R={P['R']:+} verdes={P['green']} gol/d={P['golpd']}")
  print(' || '.join(out)); print('   semestres US100:',per(r['IS']+r['OOS'],'US100Cash'))
