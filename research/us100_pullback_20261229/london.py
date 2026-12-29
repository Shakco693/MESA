exec(open('/workspace/us100_pullback_20261229/bt_filters.py').read().split('base=run(None)')[0])
base=run(None)
key=lambda q:(q['sym'],q['i'])
def removed(rows,part,sym=None):
  b={key(q):q for q in base[part] if sym is None or q['sym']==sym}; k={key(q) for q in rows}
  rem=[q for kk,q in b.items() if kk not in k]
  return sum(q['R']>0 for q in rem), sum(q['usd']>100 for q in rem), len(rem)
def adxfall(g,w): return g['adx']<pd.Series(g['adx']).shift(w).values
V={'BASE':None}
lon=lambda g:None
o=p.H['US100Cash']; d=o['d']
utc=pd.DatetimeIndex(d.index).tz_localize('Europe/Athens',ambiguous=np.zeros(len(d),bool),nonexistent='shift_forward').tz_convert('UTC')
L=utc.tz_convert('Europe/London'); lm=np.asarray(L.hour*60+L.minute); uh=np.asarray(utc.hour)
F['US100Cash']['lm']=lm
V['bloq_hasta_08UTC(=actual+0)']=None
V['bloq_PB_08:00-08:59UTC']=lambda g:g['hr']==8
V['bloq_PB_03-08UTC(hasta 03:00 UTC-6)']=lambda g:np.isin(g['hr'],[3,4,5,6,7,8])
V['bloq_PB_hasta_apertura_Londres_local(08:00 LON)']=lambda g:np.isin(g['hr'],[3,4,5,6,7,8,9])&(g['lm']<8*60)&(g['lm']>=3*60)
V['bloq_PB_hasta_09:00_LON']=lambda g:(g['lm']>=3*60)&(g['lm']<9*60)
V['solo_primeros_30min_tras_Londres']=lambda g:(g['lm']>=8*60)&(g['lm']<8*60+30)
V['ADX<20_cae4h (recomendado)']=lambda g:(g['adx']<20)&adxfall(g,16)
V['bloq_03-08UTC + ADX']=lambda g:np.isin(g['hr'],[3,4,5,6,7,8])|((g['adx']<20)&adxfall(g,16))
del V['bloq_hasta_08UTC(=actual+0)']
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
