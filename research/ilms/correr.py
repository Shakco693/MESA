"""ILMS-PA walk-forward 60/20/20 (research/ilms/PROTOCOLO.md).  Uso: python -m research.ilms.correr"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.ilms.estrategia import UMBRAL_A_MAS, ILMSPA  # noqa: E402
from research.instrumentos.correr import ARCHIVO, costes  # noqa: E402
from research.oro.sim import cargar, metricas, simular  # noqa: E402

AQUI = Path(__file__).resolve().parent
N_MIN = 200


def tabla(m15, sym, cfg, **kw):
    sim_kw = {k: kw.pop(k) for k in ("coste",) if k in kw}
    t = simular(m15, ILMSPA(sym, **kw), cfg=cfg, **sim_kw).tabla()
    return t if not t.empty else pd.DataFrame(columns=["t", "lado", "r", "motivo"])


def bloques(m15):
    t0, t1 = m15.index[0], m15.index[-1]
    return t0 + (t1 - t0) * 0.6, t0 + (t1 - t0) * 0.8


def evaluar(sym):
    m15 = cargar(ROOT / "data" / f"{ARCHIVO[sym]}_m15.csv")
    cfg = costes(sym)
    c60, c80 = bloques(m15)
    t = tabla(m15, sym, cfg)
    r = lambda x: x.r.to_numpy(dtype=float)
    tr, va, te = t[t.t < c60], t[(t.t >= c60) & (t.t < c80)], t[t.t >= c80]
    M = {"TOTAL": metricas(r(t)), "TRAIN": metricas(r(tr)), "VALID": metricas(r(va)), "TEST": metricas(r(te))}
    vec = {}
    for k in (0.75, 1.25):
        tk = tabla(m15, sym, cfg, k=k)
        vec[k] = metricas(r(tk[tk.t < c60]))["pf"]
    caro = metricas(r(tabla(m15, sym, cfg, coste=1.5)))["pf"]
    a_mas = tabla(m15, sym, cfg, umbral=UMBRAL_A_MAS)
    crit = {
        f"muestra n>={N_MIN}": M["TOTAL"]["n"] >= N_MIN,
        "TRAIN PF>=1.2 t>=2.0": M["TRAIN"]["pf"] >= 1.2 and M["TRAIN"]["t"] >= 2.0 and M["TRAIN"]["r_medio"] > 0,
        "VALID PF>=1.1 R>0": M["VALID"]["pf"] >= 1.1 and M["VALID"]["total_r"] > 0,
        "TEST PF>=1.1 R>0": M["TEST"]["pf"] >= 1.1 and M["TEST"]["total_r"] > 0,
        "vecindad PF>=1": all(v >= 1.0 for v in vec.values()),
        "costes x1.5 PF>=1.05": caro >= 1.05,
    }
    if not crit[f"muestra n>={N_MIN}"]:
        veredicto = "INSUFFICIENT_SAMPLE"
    else:
        veredicto = "APRUEBA" if all(crit.values()) else "RECHAZADA"
    eq = t.sort_values("t")
    return {"simbolo": sym, "desde": str(m15.index[0]), "hasta": str(m15.index[-1]), "corte_60": str(c60),
            "corte_80": str(c80), "metricas": M, "largos": metricas(r(t[t.lado > 0])), "cortos": metricas(r(t[t.lado < 0])),
            "A_mas": metricas(r(a_mas)), "vecindad_pf": vec, "pf_costes_x1.5": caro,
            "criterios": {k: bool(v) for k, v in crit.items()}, "veredicto": veredicto,
            "curva": [[str(x), round(float(y), 3)] for x, y in zip(eq.t, eq.r.astype(float).cumsum())]}


def main() -> int:
    res = {}
    for sym in ARCHIVO:
        res[sym] = e = evaluar(sym)
        print(f"\n=== {sym} {e['desde'][:10]} -> {e['hasta'][:10]}  => {e['veredicto']}")
        for b, m in e["metricas"].items():
            print(f"  {b:5s} {m}")
        print(f"  largos {e['largos']['total_r']} R / cortos {e['cortos']['total_r']} R · A+ {e['A_mas']}")
        print("  " + " | ".join(f"{k}: {'OK' if v else 'NO'}" for k, v in e["criterios"].items())
              + f" | vecindad {e['vecindad_pf']} | costes x1.5 {e['pf_costes_x1.5']}")
    (AQUI / "resultados.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    with (ROOT / "QUANT_MASTER_METRICS.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["estrategia", "simbolo", "bloque", "n", "pf", "r_medio", "t", "dd_r", "win_pct", "total_r", "veredicto"])
        for sym, e in res.items():
            for b, m in list(e["metricas"].items()) + [("A+ (score>=90)", e["A_mas"])]:
                w.writerow(["ILMS-PA M15", sym, b, m["n"], m["pf"], m["r_medio"], m["t"], m["dd_r"], m["win"], m["total_r"],
                            e["veredicto"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
