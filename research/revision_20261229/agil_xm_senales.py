"""AGIL con el M15 completo de XM. Reutiliza las señales de produccion."""
import sys,os,time; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import agil_senales as A; from agil_senales import *
SW["EURUSD"]=(7.28e-5/1.0827,-1.29e-5/1.0827,2)
def datos(s):
    x=pd.read_parquet(f"xm_{s}_M15.parquet").sort_index(); m=x[O4].copy(); m["sp"]=x.spread*(1e-5 if s=="EURUSD" else .01)
    m["utc"]=m.index.tz_localize("Europe/Athens",ambiguous="NaT",nonexistent="shift_forward").tz_convert("UTC")
    h=m.groupby(m.index.floor("1h")).agg(**AGG)
    v=pd.read_parquet(B+f"{s}_H1.parquet") if s not in("ETHUSD","EURUSD") else None
    if v is not None: v.index=pd.to_datetime(v.server_epoch,unit="s"); h=pd.concat([v[O4][v.index<h.index[1]],h.iloc[1:]]).sort_index()
    return m,h,h.groupby(h.index.floor("4h")).agg(**AGG),h.groupby(h.index.floor("1D")).agg(**AGG)
if __name__=="__main__":
    s=sys.argv[1]; t0=time.time(); A.D[s]=datos(s); m,h,h4,d1=A.D[s]
    tr=pd.concat([m.high-m.low,(m.high-m.close.shift()).abs(),(m.low-m.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean(); b=m.close-m.open; rg=(m.high-m.low).clip(lower=1e-9)
    pre=((b>=.18*tr)&((m.high-m.close)<=.351*rg))|((b<=-.18*tr)&((m.close-m.low)<=.351*rg)); ii=[i for i in np.flatnonzero(pre) if 400<i<len(m)-2]
    with mp.get_context("fork").Pool(4) as p: sig=sorted(sum(p.map(trozo,[(s,ii[k::48]) for k in range(48)]),[]))
    pd.DataFrame(sig,columns=["i","lado","patron","dsl","atrh1"]).to_parquet(f"sigxm_{s}.parquet"); print(s,m.index[0],m.index[-1],"señales",len(sig),round(time.time()-t0),"s",flush=True)
