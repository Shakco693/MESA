
import sys;sys.argv=['x','0']
exec(open('trades_ctx.py').read().split('TR=[')[0])
for tk,s,side,e,ot in [('659195016','GOLD',1,3619.50,'01:26:47'),('659234932','US100Cash',1,27961.08,'02:15:31'),('659188575','ETHUSD',-1,1569.63,'01:18:44')]:
  m,_=load(s,'M15');h,_=load(s,'H1');h4,_=load(s,'H4')
  to=pd.Timestamp('2026-12-29 '+ot)+pd.Timedelta(hours=6)
  h['e20']=ema(h.close,20);h['e50']=ema(h.close,50);h['a']=atr(h);h4['e20']=ema(h4.close,20);h4['e50']=ema(h4.close,50)
  hb=h[h.t<to.floor('h')].iloc[-1];h4b=h4[h4.t<to.floor('4h')].iloc[-1]
  dd=h4.set_index('t').close.resample('1D').last().dropna();d1=ema(dd,20);d1t='BAJ' if dd[dd.index<to.floor('D')].iloc[-1]<d1[d1.index<to.floor('D')].iloc[-1] else 'ALC'
  print(tk,s,'BUY' if side>0 else 'SELL',f"H1 {'BAJ' if hb.e20<hb.e50 else 'ALC'} close-e20={(hb.close-hb.e20)/hb.a:+.2f}ATR | H4 {'BAJ' if h4b.e20<h4b.e50 else 'ALC'} | D1 {d1t}")

