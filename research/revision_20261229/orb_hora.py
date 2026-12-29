from banco import *
import banco as lab
d=carga("GOLD"); n=len(d); i0=int((d.srv<"2016-10-04").sum()); i1=int((d.srv<"2022-11-11").sum()); rng=np.random.default_rng(3)
def orb(d,desp):
    hh=d.srv+pd.Timedelta(hours=desp); hu=hh.dt.hour; dia=hh.dt.normalize(); c,h,a=d.close,d.high,d.atr; e=c.ewm(span=100,adjust=False).mean(); z=hu<=6
    ah=h.where(z).groupby(dia).transform("max"); na=z.groupby(dia).transform("sum"); f=hu.between(7,11)&(na>=4)&(1.5*a>=4*d.sp0)
    L=(c>ah)&(c>e)&((c-ah)/a<=2)&f; L&=~L.astype(int).groupby(dia).cumsum().gt(1); Z=pd.Series(False,d.index); return L,Z,(c>e)&f,Z,a,dict(m=1.5,tp=12.,tr=6.,be=1.5,bb=.1,mh=24)
print("desplazamiento respecto a la hora del servidor (0 = validada; -2/-3 = UTC)")
for k in range(-5,6):
    lab.senales=lambda d,s,f:orb(d,k); sl,ss,rl,rs,T=prepara(d,"GOLD","ORB"); r,e,_=corre(sl,ss,T,400,n); x=r[e>=i0]; a=azar(rl,rs,T,len(x),0,400,rng,i0,n)
    m1,m2,m0=met(r[(e>=i0)&(e<i1)]),met(r[e>=i1]),met(r[e<i0]); print(f"{k:+d}h 2016-22 PF {m1['PF']} R {m1['tot']} | 2022-26 PF {m2['PF']} R {m2['tot']} t {m2['t']} | pct {(a<x.mean()).mean()*100:.0f} | 2001-16 PF {m0['PF']}")
