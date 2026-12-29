import sys
sys.path.insert(0, "."); sys.path.insert(0, "research/montecarlo")
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
import numpy as np, pandas as pd
from base import carga, senal
CAN = {"BTCUSD":200,"ETHUSD":150,"XAUUSD":200,"NAS100":150}
NOM = {"XAUUSD":"GOLD","NAS100":"US100Cash"}

def correr(d, lados, sl_atr=1.5, trail=6.0, tp_atr=12.0, max_hold=120):
    o,h,l,c = d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy()
    atr, sp, idx = d.atr.to_numpy(), d.spread.to_numpy(), d.index
    ema = d.ema200.to_numpy()
    n=len(d); out=[]; i=1
    while i<n-1:
        if lados[i-1]<=0 or atr[i-1]<=0: i+=1; continue
        ent=o[i]; a0=atr[i-1]; rpx=sl_atr*a0
        if rpx<=0: i+=1; continue
        tp = ent + tp_atr*a0
        stop=ent-rpx; pico=ent; res=None; fin=None; j=i
        for j in range(i, min(i+max_hold,n)):
            if l[j]<=stop: res=(stop-ent)/rpx; fin="stop o trailing"; break
            if h[j]>=tp: res=tp_atr/sl_atr; fin="OBJETIVO"; break
            pico=max(pico,h[j]); stop=max(stop,pico-trail*a0)
        if res is None: res=(c[j]-ent)/rpx; fin="tiempo (120 velas)"
        # contexto de la ENTRADA, para buscar patrón
        ext = (c[i-1]-ema[i-1])/a0                       # cuán lejos de la EMA200 al romper
        out.append(dict(t_sal=idx[j], r=res-sp[i]/rpx, fin=fin, ext=ext,
                        horas=j-i+1, atr_rel=a0/ent))
        i=j+1
    return pd.DataFrame(out)

partes=[]
for s_,cn in CAN.items():
    d=carga(s_); t=correr(d, senal(d,cn)); t["sym"]=NOM.get(s_,s_); partes.append(t)
t=pd.concat(partes)

print("1 · ¿SE ALCANZA EL OBJETIVO?  (TP = 12 ATR = +8,00 R)\n")
for fin,g in t.groupby("fin"):
    print(f"   {fin:22} {len(g):>5} ops ({len(g)/len(t)*100:>4.1f} %)  R medio {g.r.mean():>+6.2f}  "
          f"aporta {g.r.sum():>+8.1f} R")
print(f"\n   El objetivo está a +8 R y lo alcanza el {(t.fin=='OBJETIVO').mean()*100:.1f} % de las operaciones.")
print(f"   La salida REAL es el trailing: cierra el {(t.fin=='stop o trailing').mean()*100:.0f} % de ellas.")

print("\n\n2 · QUÉ TIENEN EN COMÚN LAS GANADORAS\n")
gan = t[t.r>0]; per = t[t.r<=0]
print(f"   {'':26} {'ganadoras':>12} {'perdedoras':>12}")
print(f"   {'cuántas':26} {len(gan):>12} {len(per):>12}")
print(f"   {'R medio':26} {gan.r.mean():>+12.2f} {per.r.mean():>+12.2f}")
print(f"   {'horas en posición':26} {gan.horas.mean():>12.0f} {per.horas.mean():>12.0f}")
print(f"   {'distancia a EMA200 (ATR)':26} {gan.ext.mean():>+12.2f} {per.ext.mean():>+12.2f}")
print(f"   {'ATR / precio (volatilidad)':26} {gan.atr_rel.mean()*100:>11.2f}% {per.atr_rel.mean()*100:>11.2f}%")

print("\n   Por tramos de distancia a la EMA200 al entrar:")
t["tramo"]=pd.cut(t.ext, [-99,0,1,2,3,99], labels=["bajo la EMA","0-1 ATR","1-2 ATR","2-3 ATR","+3 ATR"])
for tr,g in t.groupby("tramo", observed=True):
    print(f"     {str(tr):14} {len(g):>5} ops · acierto {np.mean(g.r>0)*100:>4.1f} % · "
          f"R medio {g.r.mean():>+6.3f} · total {g.r.sum():>+7.1f} R")
