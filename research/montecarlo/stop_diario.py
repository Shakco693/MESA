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
todas=pd.concat(partes).sort_values("t_ent")
todas=todas[todas.t_ent>="2016-11-20"].reset_index(drop=True)

print("STOP DIARIO: dejar de ABRIR cuando el día acumula −N R\n")
print("Es la única palanca que reduce días rojos SIN tocar a las ganadoras: no cierra nada,")
print("solo deja de abrir más cuando el día ya va mal. Lo que ya está abierto sigue su curso.\n")
print(f"{'regla':20} {'ops':>6} {'total':>10} {'caída':>9} {'días verdes':>13} {'día rojo medio':>16} {'peor día':>10}")

def caida(r):
    eq=np.cumsum(r); return float((np.maximum.accumulate(np.concatenate([[0],eq]))[1:]-eq).max())

for tope in (None, 2.0, 3.0, 4.0, 5.0):
    acum={}; tomadas=[]
    for x in todas.itertuples():
        dia = x.t_ent.normalize()
        if tope is not None and acum.get(dia, 0.0) <= -tope:
            continue                       # el día ya alcanzó el tope: no se abre más
        tomadas.append((x.t_sal, x.r))
        # el resultado se imputa al día de ENTRADA para decidir si se sigue abriendo
        acum[dia] = acum.get(dia, 0.0) + x.r
    t = pd.DataFrame(tomadas, columns=["t_sal","r"])
    t["dia"]=t.t_sal.dt.normalize()
    dia=t.groupby("dia").r.sum()
    et = "sin tope (hoy)" if tope is None else f"parar en −{tope:.0f} R"
    print(f"{et:20} {len(t):>6} {t.r.sum():>+9.1f}R {caida(t.r.to_numpy()):>8.1f}R "
          f"{(dia>0).mean()*100:>12.0f}% {dia[dia<0].mean():>+15.2f}R {dia.min():>+9.1f}R")
