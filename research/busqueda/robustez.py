"""¿El candidato es una ventaja o una celda con suerte? Tres pruebas:
   1. vecindario: ¿funcionan tambien los parametros de al lado?
   2. ano a ano: ¿esta repartido o viene de un solo ano?
   3. los tres instrumentos con la MISMA regla.
"""
import sys, importlib.util
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
spec=importlib.util.spec_from_file_location("b","research/busqueda/buscar.py")
# reutilizar funciones sin re-ejecutar los 396 backtests
src=open("research/busqueda/buscar.py",encoding="utf-8").read()
src=src.split("DATOS = {k: cargar")[0]
ns={}; exec(compile(src,"buscar","exec"),ns)
cargar, simular, met, PUNTO, INSTR = ns["cargar"], ns["simular"], ns["met"], ns["PUNTO"], ns["INSTR"]
fam_donchian = ns["fam_donchian"]
DATOS={k:cargar(v,PUNTO[k]) for k,v in INSTR.items()}

print("=== 1. VECINDARIO · Donchian con filtro de tendencia, los 3 instrumentos ===")
print(f"{'n velas':>8} {'SL':>4} {'TP':>4} | " + " ".join(f"{s:>20}" for s in INSTR))
for n_don in (20, 30, 50):
    for sl in (1.0, 1.5, 2.0):
        for tp in (2.0, 3.0, 4.0):
            cel=[]
            for sym,d in DATOS.items():
                lados=np.asarray(fam_donchian(d,n_don,True)).astype(int)
                m=met(simular(d,lados,sl,tp))
                cel.append(f"PF{m['pf']:>5.2f} t{m['t']:>+5.2f} n{m['n']:>4}")
            print(f"{n_don:>8} {sl:>4} {tp:>4} | " + " ".join(cel))

print("\n=== 2. AÑO A AÑO · DON50-tend SL 1,5 TP 3 ===")
print(f"{'año':>6} | " + " ".join(f"{s:>18}" for s in INSTR))
for sym,d in DATOS.items():
    pass
anios=sorted({t.year for t in DATOS['GOLD'].index})
tot={s:[] for s in INSTR}
for a in anios:
    cel=[]
    for sym,d in DATOS.items():
        sub=d[d.index.year==a]
        if len(sub)<500: cel.append(" "*18); continue
        lados=np.asarray(fam_donchian(sub,50,True)).astype(int)
        m=met(simular(sub,lados,1.5,3.0))
        tot[sym].append(m["total"])
        cel.append(f"{m['total']:>+7.1f}R n{m['n']:>4} {'+' if m['total']>0 else '-'}")
    print(f"{a:>6} | " + " ".join(cel))
print(f"{'años +':>6} | " + " ".join(f"{sum(1 for x in tot[s] if x>0):>5}/{len(tot[s]):<12}" for s in INSTR))
