"""Anatomia de las operaciones de la ruptura Donchian en Oro y Nasdaq.
Pasos 5, 6 y 7 del protocolo: por lado, por sesion, por ano, y como mueren las operaciones."""
import sys, collections
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
src=open("research/busqueda/buscar.py",encoding="utf-8").read().split("DATOS = {k: cargar")[0]
ns={}; exec(compile(src,"b","exec"),ns)
cargar, met, PUNTO, INSTR, fam_donchian = ns["cargar"], ns["met"], ns["PUNTO"], ns["INSTR"], ns["fam_donchian"]
MAX_HOLD=48
DATOS={k:cargar(INSTR[k],PUNTO[k]) for k in ("GOLD","US100Cash")}

def operaciones(d, lados, sl_atr, tp_r):
    """Como simular(), pero devuelve el DETALLE de cada operacion."""
    o,h,l,c = d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy()
    atr,sp = d.atr.to_numpy(), d.spread.to_numpy()
    idx=d.index; n=len(d); out=[]; i=1
    while i<n-1:
        lado=lados[i-1]
        if lado==0 or atr[i-1]<=0: i+=1; continue
        ent=o[i]; rpx=sl_atr*atr[i-1]
        if rpx<=0: i+=1; continue
        stop,tp = ent-lado*rpx, ent+lado*rpx*tp_r
        res=None; fin=None; j=i
        mfe=mae=0.0
        for j in range(i, min(i+MAX_HOLD, n)):
            mfe=max(mfe, (h[j]-ent)*lado/rpx if lado>0 else (ent-l[j])/rpx)
            mae=min(mae, (l[j]-ent)*lado/rpx if lado>0 else (ent-h[j])/rpx)
            if (l[j]<=stop) if lado>0 else (h[j]>=stop): res,fin=-1.0,"SL"; break
            if (h[j]>=tp) if lado>0 else (l[j]<=tp): res,fin=tp_r,"TP"; break
        if res is None: res,fin=(c[j]-ent)*lado/rpx,"tiempo"
        out.append(dict(t=idx[i], lado=lado, r=res-sp[i]/rpx, fin=fin, velas=j-i+1, mfe=mfe, mae=mae))
        i=j+1
    return out

for N,SL,TP in ((20,2.0,3.0),(50,1.5,4.0)):
    print(f"\n{'='*92}\nDONCHIAN {N} velas · filtro de tendencia · SL {SL} ATR · TP {TP} R\n{'='*92}")
    for sym,d in DATOS.items():
        lados=np.asarray(fam_donchian(d,N,True)).astype(int)
        ops=operaciones(d,lados,SL,TP)
        rs=[x["r"] for x in ops]; m=met(rs)
        print(f"\n--- {sym} ---  n={m['n']}  PF {m['pf']:.2f}  acierto {m['win']:.1f}%  R medio {m['r']:+.3f}  "
              f"total {m['total']:+.1f}R  caída {m['dd']:.1f}R  t {m['t']:+.2f}")
        fin=collections.Counter(x["fin"] for x in ops)
        for k in ("TP","SL","tiempo"):
            sub=[x["r"] for x in ops if x["fin"]==k]
            print(f"   {k:7} {fin[k]:>5} ops ({100*fin[k]/len(ops):>4.1f}%)  aportan {sum(sub):>+8.1f}R  "
                  f"R medio {np.mean(sub) if sub else 0:>+6.2f}")
        vel=[x["velas"] for x in ops]
        print(f"   duración: mediana {int(np.median(vel))} velas H1 · media {np.mean(vel):.0f} · "
              f"tocan el tope de {MAX_HOLD}: {100*sum(1 for v in vel if v>=MAX_HOLD)/len(vel):.0f}%")
        for nom,f in (("compras",lambda x:x["lado"]>0),("ventas",lambda x:x["lado"]<0)):
            sub=[x["r"] for x in ops if f(x)]
            mm=met(sub)
            print(f"   {nom:8} n={mm['n']:>5} PF {mm['pf']:>5.2f} acierto {mm['win']:>4.1f}% "
                  f"R {mm['r']:>+6.3f} total {mm['total']:>+7.1f} t {mm['t']:>+5.2f}")
        print("   sesión (hora servidor):", end="")
        for nom,(a,b) in (("Asia 0-8",(0,8)),("Londres 8-16",(8,16)),("NY 16-24",(16,24))):
            sub=[x["r"] for x in ops if a<=x["t"].hour<b]
            mm=met(sub)
            print(f"  {nom} n={mm['n']} R{mm['r']:+.3f} tot{mm['total']:+.0f}", end="")
        print()
        gan=sorted(rs,reverse=True)
        print(f"   las 5 mejores suman {sum(gan[:5]):+.1f}R de {m['total']:+.1f}R totales "
              f"({100*sum(gan[:5])/m['total'] if m['total'] else 0:.0f}%)")
        mfe_perd=[x["mfe"] for x in ops if x["r"]<0]
        print(f"   de las perdedoras, {100*sum(1 for v in mfe_perd if v>=1.0)/max(1,len(mfe_perd)):.0f}% "
              f"llegó a estar +1R o más antes de perder")
