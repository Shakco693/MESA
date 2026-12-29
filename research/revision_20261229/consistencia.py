import sys,os; sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..",".."))
from banco import *
from zoneinfo import ZoneInfo
from mesa import estrategia_orb_gold as og, estrategia_mom as mo, estrategia_squeeze as sq, estrategia_don as dn
TZ=ZoneInfo("Europe/Athens")
def comp(s,f):
    d=carga(s); L,S,*_=senales(d.assign(time_utc=d.srv) if f=="ORB" else d.assign(sp0=0.) if f=="DON" else d,s,f); x=d.set_index("srv")[["open","high","low","close"]]; n=len(d); a=n-int(os.environ.get("VELAS",4500)); bad=0; tot=0; us=set()
    h4=x.groupby(x.index.floor("4h")).agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last")); d1=x.groupby(x.index.floor("1D")).agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"))
    for i in range(a,n):
        w=x.iloc[i-899:i+1]; sp=float(d.sp0.iloc[i]); t=x.index[i]
        if f=="ORB":
            g,_=og.evaluar(w,sp,s,usadas=us)
            if g: us.add(f"{s}|{g.dia}")
        elif f=="MOM": g,_=mo.evaluar(w,sp,s,tz_velas=TZ)
        elif f=="SQZ":
            k=h4.index.searchsorted(t+pd.Timedelta(hours=1)-pd.Timedelta(hours=4),"right"); g,_=sq.evaluar(w,sp,s,h4=h4.iloc[max(0,k-260):k])
        else:
            k=d1.index.searchsorted(t.normalize()); g,_=dn.evaluar(w.assign(spread_px=sp),dn.params_desplegados(s),set(),d1.iloc[max(0,k-260):k])
        r=g.lado if g else 0; m=int(L.iloc[i])-int(S.iloc[i]); tot+=r!=0; bad+=r!=m
    print(s,f,"señales reales",tot,"desacuerdos",bad,"de",n-a,flush=True)
comp(*sys.argv[1:])
