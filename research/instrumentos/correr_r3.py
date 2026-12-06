"""Ronda 3 (PROTOCOLO_R3.md).  Uso: python -m research.instrumentos.correr_r3
Si un candidato aprueba IS+OOS, actualiza despliegue.json de ese instrumento a VALIDADA (regla v2)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.instrumentos.correr import ARCHIVO, CORTE_H1, anios_planos, costes, evaluar  # noqa: E402
from research.instrumentos.familias_r3 import R1ReboteRegimen, R2Momentum60, R3DerivaSesion  # noqa: E402
from research.oro.sim import cargar, simular  # noqa: E402

AQUI = Path(__file__).resolve().parent
SPECS = json.loads((ROOT / "data" / "specs_instrumentos.json").read_text())


def candidatos(sym):
    c = [("R1", R1ReboteRegimen, {}), ("R2", R2Momentum60, {"dia_semana": 6 if sym == "BTCUSD" else 4})]
    if sym == "GOLD":
        c.append(("R3", R3DerivaSesion, {"entrada": 1, "salida": 9}))
    if sym == "US100Cash":
        c.append(("R3", R3DerivaSesion, {"entrada": 22, "salida": 16}))
    return c


def riesgo_lote_min(sym, F, kw, h1, cfg) -> float:
    ops = simular(h1, F(**kw), cfg=cfg).ops
    if not ops:
        return float("nan")
    sp = SPECS[sym]
    dist = float(np.median([o.riesgo for o in ops[-50:]]))          # stops recientes (precios actuales)
    return round(0.01 * dist / sp["trade_tick_size"] * sp["trade_tick_value"], 1)


def main() -> int:
    res = {}
    dep_path = AQUI / "despliegue.json"
    dep = json.loads(dep_path.read_text(encoding="utf-8"))
    for sym, arch in ARCHIVO.items():
        cfg = costes(sym)
        h1 = cargar(ROOT / "data" / f"{arch}_h1_multi.csv")
        planos = anios_planos(h1)
        print(f"\n=== {sym}  años IS planos/bajistas {sorted(planos)}")
        res[sym] = {}
        for n, F, kw in candidatos(sym):
            fila = evaluar(n, F, kw, h1, cfg, CORTE_H1, planos=planos)
            fila["riesgo_usd_lote_min"] = riesgo_lote_min(sym, F, kw, h1, cfg)
            print(f"      riesgo del lote mínimo con el stop mediano reciente: {fila['riesgo_usd_lote_min']} USD")
            res[sym][n] = fila
        ok = [(n, f) for n, f in res[sym].items() if f.get("aprueba_OOS")]
        if ok:
            n, f = max(ok, key=lambda x: x[1]["IS"]["t"])
            dep[sym] = {"estado": "VALIDADA", "familia": n, "riesgo_pct": 0.25, "ronda": 3}
            print(f"  => {sym}: VALIDADA con {n}")
        else:
            print(f"  => {sym}: ninguno aprueba; despliegue sin cambios ({dep.get(sym)})")
    (AQUI / "resultados_r3.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    dep_path.write_text(json.dumps(dep, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
