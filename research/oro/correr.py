"""Ejecuta el PROTOCOLO.md de oro.  Uso: python -m research.oro.correr
El OOS (2023+) solo se calcula/imprime para los candidatos que aprueban TODOS los criterios IS."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.oro.familias import FAMILIAS  # noqa: E402
from research.oro.sim import cargar, metricas, remuestrear, simular  # noqa: E402

CORTE = pd.Timestamp("2023-01-01")


def anios_planos_o_bajistas(h1: pd.DataFrame) -> set[int]:
    d1 = remuestrear(h1, "1D").close
    out = set()
    for y, s in d1.groupby(d1.index.year):
        if y >= CORTE.year or len(s) < 100:
            continue
        cambio = s.iloc[-1] / s.iloc[0] - 1
        if cambio < 0.05:
            out.add(int(y))
    return out


def partir(tab: pd.DataFrame):
    return tab[tab.t < CORTE], tab[tab.t >= CORTE]


def main() -> int:
    h1 = cargar(ROOT / "data" / "gold_h1_multi.csv")
    planos = anios_planos_o_bajistas(h1)
    print(f"Datos {h1.index[0]} .. {h1.index[-1]} ({len(h1)} H1). Años IS planos/bajistas: {sorted(planos)}\n")
    informe = {"anios_planos_bajistas": sorted(planos), "candidatos": {}}
    for F in FAMILIAS:
        base = simular(h1, F()).tabla()
        is_, oos = partir(base)
        m = metricas(is_.r.to_numpy())
        r_plano = is_[is_.t.dt.year.isin(planos)].r
        vec = {kk: metricas(partir(simular(h1, F(k=kk)).tabla())[0].r.to_numpy())["pf"] for kk in (0.75, 1.25)}
        caro = metricas(partir(simular(h1, F(), coste=1.5).tabla())[0].r.to_numpy())["pf"]
        crit = {
            "1 n>=60": m["n"] >= 60,
            "2 PF>=1.2 y t>=2.3": m["pf"] >= 1.2 and m["t"] >= 2.3 and m["r_medio"] > 0,
            "3 R>=0 en años planos/bajistas": len(r_plano) > 0 and r_plano.mean() >= 0,
            "4 vecindad PF>=1.0": all(v >= 1.0 for v in vec.values()),
            "5 costes x1.5 PF>=1.05": caro >= 1.05,
        }
        aprueba_is = all(crit.values())
        fila = {"IS": m, "IS_largos": metricas(is_[is_.lado > 0].r.to_numpy()),
                "IS_cortos": metricas(is_[is_.lado < 0].r.to_numpy()),
                "IS_por_anio": {int(y): round(float(g.r.mean()), 3) for y, g in is_.groupby(is_.t.dt.year)},
                "R_anios_planos": round(float(r_plano.mean()), 3) if len(r_plano) else None,
                "vecindad_pf": vec, "pf_costes_x1.5": caro, "criterios_IS": crit, "aprueba_IS": aprueba_is}
        print(F.nombre)
        print(f"   IS  {m}")
        print(f"       largos {fila['IS_largos']}\n       cortos {fila['IS_cortos']}")
        print(f"       por año {fila['IS_por_anio']}")
        print(f"       años planos R={fila['R_anios_planos']} | vecindad {vec} | costes x1.5 PF {caro}")
        print("       " + " | ".join(f"{k}: {'OK' if v else 'NO'}" for k, v in crit.items()))
        if aprueba_is:
            mo = metricas(oos.r.to_numpy())
            fila["OOS"] = mo
            fila["OOS_largos"] = metricas(oos[oos.lado > 0].r.to_numpy())
            fila["OOS_cortos"] = metricas(oos[oos.lado < 0].r.to_numpy())
            fila["aprueba_OOS"] = mo["pf"] >= 1.15 and mo["r_medio"] > 0 and mo["dd_r"] <= 20
            fila["dependiente_rally"] = fila["OOS_cortos"]["total_r"] <= 0 < fila["OOS_largos"]["total_r"]
            print(f"   OOS {mo}\n       largos {fila['OOS_largos']} cortos {fila['OOS_cortos']}")
            print(f"   => {'APRUEBA' if fila['aprueba_OOS'] else 'NO aprueba'} OOS"
                  + (" (dependiente del rally)" if fila["dependiente_rally"] else ""))
        else:
            print("   => NO aprueba IS (OOS no se mira)")
        print()
        informe["candidatos"][F.nombre] = fila
    (ROOT / "research" / "oro" / "resultados.json").write_text(
        json.dumps(informe, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
