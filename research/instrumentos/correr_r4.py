"""Ronda 4 (PROTOCOLO_R4.md). Uso: python -m research.instrumentos.correr_r4"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.instrumentos.correr import ARCHIVO, CORTE_H1, anios_planos, costes, evaluar  # noqa: E402
from research.instrumentos.correr_r3 import riesgo_lote_min  # noqa: E402
from research.instrumentos.familias_r3 import R4RupturaRetroceso  # noqa: E402
from research.oro.sim import cargar  # noqa: E402


def main() -> int:
    aqui = Path(__file__).parent
    dep_p = aqui / "despliegue.json"
    dep = json.loads(dep_p.read_text(encoding="utf-8"))
    res = {}
    for sym in ("BTCUSD", "GOLD", "US100Cash", "EURUSD"):
        cfg = costes(sym)
        h1 = cargar(ROOT / "data" / f"{ARCHIVO[sym]}_h1_multi.csv")
        planos = anios_planos(h1)
        print(f"\n=== {sym}")
        f = evaluar("R4", R4RupturaRetroceso, {}, h1, cfg, CORTE_H1, planos=planos)
        f["riesgo_usd_lote_min"] = riesgo_lote_min(sym, R4RupturaRetroceso, {}, h1, cfg)
        print(f"      largos {f['IS_largos']['total_r']} R · cortos {f['IS_cortos']['total_r']} R · "
              f"riesgo lote mín. ≈ {f['riesgo_usd_lote_min']} USD")
        res[sym] = f
        if f.get("aprueba_OOS"):
            dep[sym] = {"estado": "VALIDADA", "familia": "R4", "riesgo_pct": 0.25, "ronda": 4}
            print(f"  => {sym}: VALIDADA con R4")
    (aqui / "resultados_r4.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    dep_p.write_text(json.dumps(dep, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
