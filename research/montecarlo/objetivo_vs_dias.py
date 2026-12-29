import sys
sys.path.insert(0, "."); sys.path.insert(0, "research/montecarlo")
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
import numpy as np, pandas as pd
from base import carga, senal
CAN = {"BTCUSD":200,"ETHUSD":150,"XAUUSD":200,"NAS100":150}
NOM = {"XAUUSD":"GOLD","NAS100":"US100Cash"}

def correr(d, lados, tp_r=None, sl_atr=1.5, trail=6.0, max_hold=120):
    """tp_r: si se da, cierra al tocar ese multiplo de R. Si no, trailing como siempre."""
    o,h,l,c = d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy()
    atr, sp, idx = d.atr.to_numpy(), d.spread.to_numpy(), d.index
    n=len(d); out=[]; i=1
    while i<n-1:
        if lados[i-1]<=0 or atr[i-1]<=0: i+=1; continue
        ent=o[i]; a0=atr[i-1]; rpx=sl_atr*a0
        if rpx<=0: i+=1; continue
        stop=ent-rpx; pico=ent; res=None; j=i
        objetivo = ent + tp_r*rpx if tp_r else None
        for j in range(i, min(i+max_hold,n)):
            if l[j] <= stop: res=(stop-ent)/rpx; break
            if objetivo is not None and h[j] >= objetivo: res=tp_r; break
            pico=max(pico,h[j]); stop=max(stop,pico-trail*a0)
        if res is None: res=(c[j]-ent)/rpx
        out.append(dict(t_sal=idx[j], r=res-sp[i]/rpx)); i=j+1
    return pd.DataFrame(out)

print("EL INTERCAMBIO: más días en verde contra menos dinero\n")
print("Se cierra la operación al tocar el objetivo, en vez de dejar correr el trailing.\n")
print(f"{'regla':24} {'ops':>6} {'total':>10} {'días verdes':>13} {'día verde':>10} {'día rojo':>10} {'mejor día':>10}")
for tp in (None, 0.5, 1.0, 1.5, 2.0, 3.0):
    partes=[]
    for s_,cn in CAN.items():
        d=carga(s_); t=correr(d, senal(d,cn), tp); t["sym"]=NOM.get(s_,s_); partes.append(t)
    t=pd.concat(partes); t=t[t.t_sal>="2016-11-20"]
    t["dia"]=t.t_sal.dt.normalize()
    dia=t.groupby("dia").r.sum()
    et = "sin objetivo (hoy)" if tp is None else f"cerrar en +{tp:.1f} R"
    print(f"{et:24} {len(t):>6} {t.r.sum():>+9.1f}R {(dia>0).mean()*100:>12.0f}% "
          f"{dia[dia>0].mean():>+9.2f}R {dia[dia<0].mean():>+9.2f}R {dia.max():>+9.1f}R")
