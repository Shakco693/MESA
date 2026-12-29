import io,zipfile,urllib.request,concurrent.futures as cf,pandas as pd,sys
def g(a):
    s,m=a; z=zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(f"https://data.binance.vision/data/spot/monthly/klines/{s}/15m/{s}-15m-{m}.zip",timeout=40).read())); t=pd.read_csv(io.BytesIO(z.read(z.namelist()[0])),header=None).iloc[:,:5]
    t=t[pd.to_numeric(t[0],errors="coerce").notna()].astype(float); t[0]=t[0].where(t[0]<1e14,t[0]/1000); return t
ms=[p.strftime("%Y-%m") for p in pd.period_range("2021-10","2026-11",freq="M")]
for s,sp in(("BTCUSDT",40/46474.45),("ETHUSDT",3/1447.25)):
    with cf.ThreadPoolExecutor(8) as ex: d=pd.concat(ex.map(g,[(s,m) for m in ms]))
    d.columns=["ms","open","high","low","close"]; u=pd.to_datetime(d.ms,unit="ms",utc=True); d.index=u.dt.tz_convert("Europe/Athens").dt.tz_localize(None).values; d["utc"]=u.values; d["sp"]=sp*d.close
    d.drop(columns="ms").sort_values("utc").to_parquet(s[:3]+"USD_M15.parquet"); print(s,len(d))
