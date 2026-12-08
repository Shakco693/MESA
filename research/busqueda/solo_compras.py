"""¿La ventaja esta solo en las compras? Vecindario completo con IS/OOS, Oro y Nasdaq."""
import sys
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")
src=open("research/busqueda/buscar.py",encoding="utf-8").read().split("DATOS = {k: cargar")[0]
ns={}; exec(compile(src,"b","exec"),ns)
cargar,simular,met,PUNTO,INSTR,fam_donchian = (ns["cargar"],ns["simular"],ns["met"],ns["PUNTO"],ns["INSTR"],ns["fam_donchian"])
DATOS={k:cargar(INSTR[k],PUNTO[k]) for k in ("GOLD","US100Cash")}
IS=0.65
print(f"{'inst':10} {'N':>3} {'SL':>4} {'TP':>4} | {'TODO: IS t':>11} {'OOS t':>7} | "
      f"{'SOLO COMPRAS: IS PF':>20} {'IS t':>6} {'OOS PF':>7} {'OOS t':>7} {'OOS n':>6}")
mejores=[]
for sym,d in DATOS.items():
    corte=int(len(d)*IS)
    for N in (20,30,50):
        for sl in (1.5,2.0):
            for tp in (3.0,4.0):
                lados=np.asarray(fam_donchian(d,N,True)).astype(int)
                solo=np.where(lados>0,1,0)
                a_is=met(simular(d.iloc[:corte],lados[:corte],sl,tp)); a_oos=met(simular(d.iloc[corte:],lados[corte:],sl,tp))
                c_is=met(simular(d.iloc[:corte],solo[:corte],sl,tp)); c_oos=met(simular(d.iloc[corte:],solo[corte:],sl,tp))
                mejores.append((sym,N,sl,tp,c_is,c_oos))
                print(f"{sym:10} {N:>3} {sl:>4} {tp:>4} | {a_is['t']:>+11.2f} {a_oos['t']:>+7.2f} | "
                      f"{c_is['pf']:>20.2f} {c_is['t']:>+6.2f} {c_oos['pf']:>7.2f} {c_oos['t']:>+7.2f} {c_oos['n']:>6}")
print()
for sym in ("GOLD","US100Cash"):
    xs=[m for m in mejores if m[0]==sym]
    pos_is=sum(1 for m in xs if m[4]["r"]>0); pos_oos=sum(1 for m in xs if m[5]["r"]>0)
    print(f"{sym:10} solo compras: positivas {pos_is}/{len(xs)} dentro y {pos_oos}/{len(xs)} fuera de muestra · "
          f"PF OOS medio {np.mean([m[5]['pf'] for m in xs]):.2f}")
