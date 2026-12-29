import io,zipfile,urllib.request,concurrent.futures as cf,pandas as pd
def g(m):
    try:
        z=zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(f"https://data.binance.vision/data/spot/monthly/klines/ETHUSDT/1h/ETHUSDT-1h-{m}.zip",timeout=30).read())); t=pd.read_csv(io.BytesIO(z.read(z.namelist()[0])),header=None).iloc[:,:5]
        t=t[pd.to_numeric(t[0],errors="coerce").notna()].astype(float); t[0]=t[0].where(t[0]<1e14,t[0]/1000); return t
    except Exception as e: return m+" "+str(e)[:60]
ms=[p.strftime("%Y-%m") for p in pd.period_range("2017-08","2026-11",freq="M")]
with cf.ThreadPoolExecutor(8) as ex: R=list(ex.map(g,ms))
print("fallos",[r for r in R if isinstance(r,str)]); d=pd.concat([r for r in R if not isinstance(r,str)]); d.columns=["ms","open","high","low","close"]
d["time_utc"]=pd.to_datetime(d.ms,unit="ms",utc=True); loc=d.time_utc.dt.tz_convert("Europe/Athens").dt.tz_localize(None); d["server_epoch"]=(loc-pd.Timestamp(0)).dt.total_seconds().astype("int64")
d["spread"]=(0.00207*d.close*100).round().astype(int)   # 3,0 USD a 1447 (specs dic-2026)
d.drop(columns="ms").to_parquet("ETHUSD_H1.parquet"); print(len(d),d.time_utc.min(),d.time_utc.max())
