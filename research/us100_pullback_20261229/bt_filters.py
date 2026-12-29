import sys,io,contextlib,json
sys.path.insert(0,'/workspace/cierre_positivo'); sys.path.insert(0,'/workspace/mesa_blocks')
with contextlib.redirect_stdout(io.StringIO()):
  from lab2 import *
from mesa.indicators import ema as EMA
p=Lab2()
def feats(s):
  o=p.H[s];d=o['d'];f=o['f']
  utc=pd.DatetimeIndex(d.index).tz_localize('Europe/Athens',ambiguous=np.zeros(len(d),bool),nonexistent='shift_forward').tz_convert('UTC')
  hr=np.asarray(utc.hour); mn=np.asarray(utc.minute)
  c=d.close; e20=EMA(c,20); a=atr(d)
  ext=((c-e20)/a).values*f.side.values
  diff=(f.h_e20-f.h_e50).abs(); sep=(diff/f.h_a).values
  adxv=f.h_adx.values; ar=f.atr_ratio.values
  trend=(adxv>=25)&(sep>=.35)&(ar>=.9); rng=((adxv<18)&(sep<.25))|((ar<.7)&(adxv<20))
  trans=~trend&~rng
  # D1 tendencia con vela diaria en formacion (como strategy._tendencia), dia servidor
  day=pd.DatetimeIndex(d.index).floor('D')
  dc=c.groupby(day).last(); a20=2/21; a50=2/51
  e20d=EMA(dc,20).shift(1).reindex(day).values; e50d=EMA(dc,50).shift(1).reindex(day).values
  f20=a20*c.values+(1-a20)*e20d; f50=a50*c.values+(1-a50)*e50d
  d1=np.where((c.values>f20)&(f20>f50),1,np.where((c.values<f20)&(f20<f50),-1,0))
  side=f.side.values
  adx4=pd.Series(adxv).shift(16).values  # ADX H1 ~4h antes (16 velas M15)
  return dict(hr=hr,mn=mn,ext=ext,trans=trans,rng=rng,trend=trend,d1against=(d1==-side),adx=adxv,adxfall=(adxv<adx4),ar=ar,pb=(f.pat.values==1)&(side!=0),side=side)
F={s:feats(s) for s in SYMS}
def mk(fn,syms=('US100Cash',),sides=(1,-1)):
  out={}
  for s in syms:
    g=F[s]; out[s]=np.asarray(fn(g))&g['pb']&np.isin(g['side'],sides)
  return out
CANDS={
 'F1a_bloq_08UTC_0-15min': lambda g:(g['hr']==8)&(g['mn']==0),
 'F1b_bloq_08UTC_hora':    lambda g:g['hr']==8,
 'F1c_bloq_PB_asia_03-07': lambda g:np.isin(g['hr'],[3,4,5,6,7]),
 'F1d_bloq_PB_03-08':      lambda g:np.isin(g['hr'],[3,4,5,6,7,8]),
 'F2_D1_en_contra':        lambda g:g['d1against'],
 'F3a_sin_TRANSICION':     lambda g:g['trans'],
 'F3b_ADX_H1<18':          lambda g:g['adx']<18,
 'F3c_ADX<20_y_cayendo':   lambda g:(g['adx']<20)&g['adxfall'],
 'F3d_TRANS_y_ADX<18':     lambda g:g['trans']&(g['adx']<18),
 'F4a_ext>1.0ATR':         lambda g:g['ext']>1.0,
 'F4b_ext>0.6ATR':         lambda g:g['ext']>0.6,
 'F4c_ext<0.3ATR':         lambda g:g['ext']<0.3,
 'F5_ATRratio<0.85':       lambda g:g['ar']<0.85,
 'F6_08UTC_y_TRANS':       lambda g:(g['hr']==8)&g['trans'],
}
def run(block,half=None):
  p.setcfg({},block); res={}
  for part in ['IS','OOS']:
    rows=p.portfolio(part)
    if half:
      for q in rows:
        if half.get(q['sym']) is not None and half[q['sym']][q['i']]:
          q['usd']*=0.5; q['R']*=0.5
          if 'p_usd' in q: q['p_usd']*=0.5
    res[part]=rows
  return res
def st(rows,part,sym=None,pbonly=False):
  r=[q for q in rows if (sym is None or q['sym']==sym) and (not pbonly or q['pat']==1)]
  s=pstats(r,ndays(p,part)) if r else dict(n=0,pf=0,R=0,usd=0,green=0,gol=0,wr=0)
  return s
base=run(None)
key=lambda q:(q['sym'],q['i'])
def removed(rows,part,sym=None):
  b={key(q):q for q in base[part] if sym is None or q['sym']==sym}; k={key(q) for q in rows}
  rem=[q for kk,q in b.items() if kk not in k]
  return sum(q['R']>0 for q in rem), sum(q['usd']>100 for q in rem), len(rem)
def line(name,res,sym):
  out=[name]
  for part in ['IS','OOS']:
    s=st(res[part],part,sym); w,gl,n=removed(res[part],part,sym)
    out.append(f"{part}: n={s['n']} wr={s['wr']}% PF={s['pf']} R={s['R']:+} ${s['usd']:+} verdes={s['green']}% gol={s['gol']} (quita {n}: {w} ganadoras, {gl} golazos)")
  return ' | '.join(out)
RES={}
def report(sym, syms_mask, sides=(1,-1)):
  print('\n=== nivel',sym or 'PORTAFOLIO','| mascara aplicada a',syms_mask)
  print(line('BASE',base,sym))
  for nm,fn in CANDS.items():
    r=run(mk(fn,syms_mask,sides)); print(line(nm,r,sym))
    RES[(nm,str(sym),str(syms_mask))]={pt:st(r[pt],pt,sym) for pt in r}
  r=run(None,half=mk(CANDS['F2_D1_en_contra'],syms_mask,sides)); print(line('F2h_D1_en_contra_riesgo_mitad',r,sym))
  r=run(None,half=mk(CANDS['F1b_bloq_08UTC_hora'],syms_mask,sides)); print(line('F1h_08UTC_riesgo_mitad',r,sym))
# US100 only
report('US100Cash',('US100Cash',))
report(None,('US100Cash',))
for s in ['GOLD','BTCUSD','ETHUSD']: report(s,(s,))
report(None,tuple(SYMS))
# la operacion del 29-dic: caracteristicas
