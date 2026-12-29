"""La prueba que de verdad importa: una estrategia SOLO DE COMPRAS en un activo que sube puede estar
capturando la deriva del mercado, no una ventaja. Se compara con entradas largas AL AZAR, con el mismo
numero de operaciones y las mismas reglas de salida. 400 simulaciones."""
import sys
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")
src=open("research/busqueda/buscar.py",encoding="utf-8").read().split("DATOS = {k: cargar")[0]
ns={}; exec(compile(src,"b","exec"),ns)
cargar,simular,met,PUNTO,INSTR,fam_donchian = (ns["cargar"],ns["simular"],ns["met"],ns["PUNTO"],ns["INSTR"],ns["fam_donchian"])
DATOS={k:cargar(INSTR[k],PUNTO[k]) for k in ("GOLD","US100Cash")}
rng=np.random.default_rng(7)
N,SL,TP=50,1.5,4.0
print(f"Donchian {N} solo compras, SL {SL} ATR, TP {TP} R · contra 400 carteras de compras al azar\n")
print(f"{'inst':10} {'ops':>5} {'R real':>8} {'azar medio':>11} {'azar p5':>8} {'azar p95':>9} {'percentil':>10}  veredicto")
for sym,d in DATOS.items():
    lados=np.asarray(fam_donchian(d,N,True)).astype(int)
    solo=np.where(lados>0,1,0)
    real=met(simular(d,solo,SL,TP))
    n_ops=real["n"]; n=len(d)
    # el azar entra largo solo cuando el regimen tambien es alcista: se aisla el VALOR DE LA RUPTURA
    validos=np.where(d.reg.to_numpy()==1)[0]
    validos=validos[(validos>1)&(validos<n-1)]
    muestras=[]
    for _ in range(400):
        pick=rng.choice(validos, size=min(len(validos), int(n_ops*1.6)), replace=False)
        az=np.zeros(n,dtype=int); az[pick]=1
        muestras.append(met(simular(d,az,SL,TP))["r"])
    a=np.array(muestras)
    pct=100*(a<real["r"]).mean()
    v=("la ruptura APORTA" if pct>=95 else "indistinguible del azar" if pct>=5 else "peor que el azar")
    print(f"{sym:10} {n_ops:>5} {real['r']:>+8.3f} {a.mean():>+11.3f} {np.percentile(a,5):>+8.3f} "
          f"{np.percentile(a,95):>+9.3f} {pct:>9.0f}%  {v}")
