"""Ampliar el UNIVERSO, no la estrategia.

Ya esta medido que la diversificacion convierte 108,8 R de caidas individuales en 39,7 R de cartera.
Con mas instrumentos bajo LA MISMA regla ya validada, esa matematica mejora sin descubrir nada nuevo.
Este script baja la historia que tenga el broker y prueba DON tal cual en cada candidato.
"""
import MetaTrader5 as mt5, datetime as dt, sys, re
import numpy as np, pandas as pd
sys.path.insert(0, "research/montecarlo")
sys.stdout.reconfigure(encoding="utf-8")
from base import met

CAND = ["GER40Cash","UK100Cash","JP225Cash","FRA40Cash","EU50Cash","AUS200Cash","US30Cash","US500Cash",
        "XRPUSD","LTCUSD","SOLUSD","BCHUSD","SILVER","OILCash","BRENTCash","COPPER-MAR27","NATGASCash"]
mt5.initialize()

def velas(n):
    mt5.symbol_select(n, True)
    for intento in range(3):
        r = mt5.copy_rates_from_pos(n, mt5.TIMEFRAME_H1, 0, 150000)
        if r is not None and len(r) > 5000: break
        import time; time.sleep(3)          # el terminal esta descargando
    if r is None or len(r) < 5000: return None
    d = pd.DataFrame(r)
    d["time"] = pd.to_datetime(d.time, unit="s"); d = d.set_index("time")
    i = mt5.symbol_info(n)
    d["spread"] = d["spread"] * i.point
    h,l,c = d.high,d.low,d.close
    d["atr"] = pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    d["ema200"] = c.ewm(span=200, adjust=False).mean()
    return d.dropna()

def ops(d, sl_atr=1.5, trail=6.0, max_hold=120):
    lad = ((d.close > d.high.rolling(200).max().shift()) & (d.close > d.ema200)).to_numpy().astype(int)
    o,h,l,c = d.open.to_numpy(),d.high.to_numpy(),d.low.to_numpy(),d.close.to_numpy()
    atr,sp = d.atr.to_numpy(), d.spread.to_numpy()
    n=len(d); out=[]; i=1
    while i < n-1:
        if lad[i-1]<=0 or atr[i-1]<=0: i+=1; continue
        ent,a0 = o[i],atr[i-1]; rpx = sl_atr*a0
        if rpx<=0: i+=1; continue
        stop=ent-rpx; pico=ent; res=None; j=i
        for j in range(i, min(i+max_hold, n)):
            if l[j]<=stop: res=(stop-ent)/rpx; break
            pico=max(pico,h[j]); stop=max(stop,pico-trail*a0)
        if res is None: res=(c[j]-ent)/rpx
        out.append(dict(t_ent=d.index[i], t_sal=d.index[j], r=res-sp[i]/rpx)); i=j+1
    return pd.DataFrame(out)

rng = np.random.default_rng(41)
print(f"{'simbolo':14} {'años':>5} {'n':>5} {'PF':>6} {'R medio':>9} {'caída':>8} {'t':>7} "
      f"{'azar':>9} {'pct':>5}  veredicto")
buenos=[]
for s in CAND:
    d = velas(s)
    if d is None: print(f"{s:14}   sin historia suficiente"); continue
    an = (d.index[-1]-d.index[0]).days/365
    if an < 7: print(f"{s:14} {an:>5.1f}   historia corta, se descarta"); continue
    o = ops(d)
    if len(o) < 80: print(f"{s:14} {an:>5.1f} {len(o):>5}   pocas operaciones"); continue
    m = met(list(o.r))
    pool = np.flatnonzero((d.close>d.ema200).to_numpy()); nsen=len(o)
    az=np.empty(200)
    for k in range(200):
        x=np.zeros(len(d),dtype=int); x[rng.choice(pool,size=min(nsen,len(pool)),replace=False)]=1
        # reutiliza ops() con señales impuestas
        oo=[]; i=1
        o_,h_,l_,c_=d.open.to_numpy(),d.high.to_numpy(),d.low.to_numpy(),d.close.to_numpy()
        atr_,sp_=d.atr.to_numpy(),d.spread.to_numpy(); nn=len(d)
        while i<nn-1:
            if x[i-1]<=0 or atr_[i-1]<=0: i+=1; continue
            ent,a0=o_[i],atr_[i-1]; rpx=1.5*a0
            if rpx<=0: i+=1; continue
            stop=ent-rpx; pico=ent; res=None; j=i
            for j in range(i,min(i+120,nn)):
                if l_[j]<=stop: res=(stop-ent)/rpx; break
                pico=max(pico,h_[j]); stop=max(stop,pico-6.0*a0)
            if res is None: res=(c_[j]-ent)/rpx
            oo.append(res-sp_[i]/rpx); i=j+1
        az[k]=np.mean(oo) if oo else 0.0
    pct = 100*(m["r"]>az).mean()
    ok = m["r"]>0 and m["t"]>=2.0 and pct>=95 and m["n"]>=100
    if ok: buenos.append(s)
    print(f"{s:14} {an:>5.1f} {m['n']:>5} {m['pf']:>6.2f} {m['r']:>+8.3f}R {m['dd']:>7.1f}R {m['t']:>+7.2f} "
          f"{az.mean():>+8.3f}R {pct:>4.0f}%  {'ENTRA' if ok else 'no'}")
print(f"\nnuevos instrumentos que pasan el filtro completo: {buenos or 'ninguno'}")
mt5.shutdown()
