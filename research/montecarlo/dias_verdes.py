import sys
sys.path.insert(0, "."); sys.path.insert(0, "research/montecarlo")
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
import numpy as np, pandas as pd
from base import carga, operaciones, senal
CAN = {"BTCUSD":200,"ETHUSD":150,"XAUUSD":200,"NAS100":150}
NOM = {"XAUUSD":"GOLD","NAS100":"US100Cash"}
partes=[]
for s_,c in CAN.items():
    d=carga(s_); t=operaciones(d, senal(d,c)); t["sym"]=NOM.get(s_,s_); partes.append(t)
t=pd.concat(partes).sort_values("t_sal")
t=t[t.t_ent>="2016-11-20"]
t["dia"]=t.t_sal.dt.normalize()
dia=t.groupby("dia").r.agg(["sum","count"])
tot_dias=(t.t_sal.max()-t.t_sal.min()).days
print("CÓMO SON LOS DÍAS DE ESTA ESTRATEGIA  (cartera DON, 10 años)\n")
print(f"  días del periodo:                 {tot_dias:>6}")
print(f"  días con alguna operación CERRADA: {len(dia):>6}  ({len(dia)/tot_dias*100:.0f} %)")
print(f"  días sin ninguna:                  {tot_dias-len(dia):>6}  ({(tot_dias-len(dia))/tot_dias*100:.0f} %)")
print()
pos=(dia["sum"]>0).sum(); neg=(dia["sum"]<0).sum()
print(f"  de los {len(dia)} días con cierre:")
print(f"    EN VERDE  {pos:>5}  ({pos/len(dia)*100:.0f} %)   suman {dia[dia['sum']>0]['sum'].sum():+.1f} R")
print(f"    EN ROJO   {neg:>5}  ({neg/len(dia)*100:.0f} %)   suman {dia[dia['sum']<0]['sum'].sum():+.1f} R")
print()
print(f"  el día verde medio:  {dia[dia['sum']>0]['sum'].mean():+.2f} R")
print(f"  el día rojo medio:   {dia[dia['sum']<0]['sum'].mean():+.2f} R")
print(f"  el mejor día:        {dia['sum'].max():+.2f} R")
print(f"  el peor día:         {dia['sum'].min():+.2f} R")
print()
# cuanto aporta la cola de dias
s=np.sort(dia["sum"].to_numpy())[::-1]
for k in (5,10,20,50):
    print(f"  los {k:>2} mejores días aportan {s[:k].sum():>+7.1f} R de {s.sum():+.1f} R  "
          f"({s[:k].sum()/s.sum()*100:>3.0f} %)")
print()
print("POR MES  (¿cuántos meses acaban en rojo?)")
t["mes"]=t.t_sal.dt.to_period("M")
mes=t.groupby("mes").r.sum()
print(f"  meses: {len(mes)} · en verde {(mes>0).sum()} ({(mes>0).mean()*100:.0f} %) · "
      f"en rojo {(mes<0).sum()} ({(mes<0).mean()*100:.0f} %)")
print(f"  el mes rojo medio: {mes[mes<0].mean():+.1f} R · el peor: {mes.min():+.1f} R")
print()
print("POR AÑO")
ano=t.groupby(t.t_sal.dt.year).r.sum()
for y,v in ano.items(): print(f"    {y}  {v:>+8.1f} R  {'verde' if v>0 else 'ROJO'}")
