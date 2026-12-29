import sys,os; sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..",".."))
import types
from banco import *
import multiprocessing as mp
from zoneinfo import ZoneInfo
from mesa import estrategia_agil as ag, estrategia_sweep as sw
from mesa.strategy import _tendencia,_regimen
sw.SIMBOLOS=()          # SWEEP tiene otra salida: aqui se mide solo AGIL
TZ=ZoneInfo("Europe/Athens"); SW["ETHUSD"]=(.5295/1447.25,.353/1447.25,-1); O4=["open","high","low","close"]
AGG=dict(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"))
def datos(s):
    if s in("BTCUSD","ETHUSD"): m=pd.read_parquet(s+"_M15.parquet")
    else:
        x=pd.read_parquet(B+f"{s}_M5.parquet"); x.index=pd.to_datetime(x.server_epoch,unit="s"); x["sp"]=x.spread*.01; x["utc"]=x.time_utc
        m=x.groupby(x.index.floor("15min")).agg(**AGG,sp=("sp","first"),utc=("utc","first"))
    m=m[~m.index.duplicated()].sort_index()
    if s in("BTCUSD","ETHUSD"): h=m.groupby(m.index.floor("1h")).agg(**AGG)
    else:
        h=pd.read_parquet(B+f"{s}_H1.parquet"); h.index=pd.to_datetime(h.server_epoch,unit="s"); h=h[O4].sort_index()
    return m,h,h.groupby(h.index.floor("4h")).agg(**AGG),h.groupby(h.index.floor("1D")).agg(**AGG)
def trozo(a):
    s,ii=a; m,h,h4,d1=D[s]; out=[]; M=m[O4]; cache={}
    for i in ii:
        T=m.index[i]+pd.Timedelta(minutes=15); kh=h.index.searchsorted(T-pd.Timedelta(hours=1),"right"); k4=h4.index.searchsorted(T-pd.Timedelta(hours=4),"right"); kd=d1.index.searchsorted(T-pd.Timedelta(days=1),"right")
        if kh<900 or k4<250 or kd<60: continue
        if k4 not in cache: cache[k4]=(_regimen(h4.iloc[max(0,k4-260):k4],50,200),_tendencia(h4.iloc[max(0,k4-260):k4],50,200))
        r4,t4=cache[k4]; td=cache.setdefault(("d",kd),_tendencia(d1.iloc[max(0,kd-120):kd],20,50))
        H=h.iloc[kh-900:kh]; px=float(m.open.iloc[i+1])
        g,_=ag.evaluar(M.iloc[i-79:i+1],H,px,float(m.sp.iloc[i+1]),s,set(),tz_velas=TZ,tend_h1=_tendencia(H,50,200),tend_h4=r4 or t4)
        if g is None or t4==-g.lado or td==-g.lado: continue
        out.append((i+1,g.lado,g.patron,abs(g.entrada-g.stop),g.atr_h1))
    return out
D={}
if __name__=="__main__":
    S=sys.argv[1:]; [D.__setitem__(s,datos(s)) for s in S]
    for s in S:
        m,h,h4,d1=D[s]; tr=pd.concat([m.high-m.low,(m.high-m.close.shift()).abs(),(m.low-m.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean(); b=m.close-m.open; rg=(m.high-m.low).clip(lower=1e-9)
        pre=((b>=.18*tr)&((m.high-m.close)<=.351*rg))|((b<=-.18*tr)&((m.close-m.low)<=.351*rg)); ii=[i for i in np.flatnonzero(pre) if 400<i<len(m)-2]
        with mp.get_context("fork").Pool(9) as p: sig=sorted(sum(p.map(trozo,[(s,ii[k::72]) for k in range(72)]),[]))
        pd.DataFrame(sig,columns=["i","lado","patron","dsl","atrh1"]).to_parquet(f"sig_{s}.parquet"); print(s,len(m),m.index[0],m.index[-1],"señales",len(sig),flush=True)
