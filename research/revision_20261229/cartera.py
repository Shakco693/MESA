"""Cartera desde 2021, neta de spread y swap. Riesgo del 0,10 % por operacion. El swap de hoy se aplica a toda la historia."""
from banco import *
import banco as lab
G=lab.B; SW["ETHUSD"]=(.5295/1447.25,.353/1447.25,-1); base=lab.senales
def sen(d,s,f):
    if f=="ORBS": return base(d.assign(time_utc=d.srv),s,"ORB")
    if f=="DON":
        x=d.assign(sp0=0.)
        if s!="ETHUSD": return base(x,s,"DON")
        c=d.close; reg=c>c.ewm(span=200,adjust=False).mean(); Z=pd.Series(False,d.index); return (c>d.high.rolling(150).max().shift())&reg,Z,reg,Z,d.atr,dict(m=1.5,tp=8.,tr=6.,be=0.,bb=0.,mh=120)
    return base(d,"BTCUSD" if s=="ETHUSD" else s,f)
lab.senales=sen; ops={}
for s,F in {"BTCUSD":["DON","MOM","SQZ"],"ETHUSD":["DON","MOM","SQZ"],"GOLD":["DON","MOM","ORB","ORBS"],"US100Cash":["DON"]}.items():
    lab.B="./" if s=="ETHUSD" else G; d=carga(s); n=len(d)
    for f in F:
        sl,ss,rl,rs,T=prepara(d,s,f); r,e,la=corre(sl,ss,T,400,n); x=np.where(la>0,T[1][e],T[3][e]); ops[f,s]=pd.Series(r,index=pd.DatetimeIndex(d.srv.to_numpy()[x]).normalize())
D=[("DON",s) for s in("BTCUSD","ETHUSD","GOLD","US100Cash")]; REST=[("MOM","BTCUSD"),("MOM","ETHUSD"),("MOM","GOLD"),("SQZ","BTCUSD"),("SQZ","ETHUSD")]
dias=pd.date_range("2021-01-01","2026-10-26")
def fila(et,ks):
    x=pd.concat([ops[k] for k in ks]); x=x[(x.index>=dias[0])&(x.index<=dias[-1])]; q=x.groupby(level=0).sum().reindex(dias,fill_value=0.); e=q.cumsum(); dd=(e.cummax().clip(lower=0)-e).max(); a=len(dias)/365.25; y=q.groupby(q.index.year).sum()
    print(f"{et:36} ops/año {len(x)/a:5.0f} | {q.sum()/a:+6.1f} R/año = {q.sum()/a*.1:+5.1f} % | caída {dd:5.1f} R = {dd*.1:4.1f} % | Sharpe {q.mean()/q.std()*365.25**.5:4.2f} | R/caída {q.sum()/dd:4.1f} | años",[round(v) for v in y])
fila("DON sola (4 activos)",D); fila("DON + ORB hora validada",D+[("ORBS","GOLD")]); fila("DON + ORB como opera hoy (UTC)",D+[("ORB","GOLD")])
fila("Solo MOM + SQUEEZE",REST); fila("DON + MOM BTC",D+[("MOM","BTCUSD")]); fila("Todo H1 como opera hoy",D+REST+[("ORB","GOLD")]); fila("Todo H1 con ORB corregida",D+REST+[("ORBS","GOLD")])
fila("Tras ADR-0028: DON + ORB + MOM BTC",D+[("ORBS","GOLD"),("MOM","BTCUSD")])
