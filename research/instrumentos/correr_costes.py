"""Diagnóstico PROTOCOLO_COSTES.md: candidatos F0-F5 y R1-R3 con costes tipo XM Zero (solo IS)."""
from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.instrumentos.correr import ARCHIVO, CORTE_H1, anios_planos, costes, evaluar, familias_h1  # noqa: E402
from research.instrumentos.correr_r3 import candidatos  # noqa: E402
from research.oro.sim import cargar  # noqa: E402

ZERO = {"GOLD": 0.28, "EURUSD": 0.00009}


def main() -> int:
    out = {}
    for sym, spread in ZERO.items():
        cfg = dataclasses.replace(costes(sym), spread=spread, slip=0.2 * spread)
        h1 = cargar(ROOT / "data" / f"{ARCHIVO[sym]}_h1_multi.csv")
        planos = anios_planos(h1)
        print(f"\n=== {sym} costes Zero: spread+comisión {spread:g}, swap L {cfg.swap_largo:g}")
        out[sym] = {}
        for n, F, kw in familias_h1(sym) + candidatos(sym):
            f = evaluar(n, F, kw, h1, cfg, CORTE_H1, planos=planos)
            f.pop("OOS", None), f.pop("OOS_largos", None), f.pop("OOS_cortos", None), f.pop("aprueba_OOS", None)
            out[sym][n] = f
        print("  aprueban IS:", [n for n, f in out[sym].items() if f["aprueba_IS"]] or "ninguno")
    (Path(__file__).parent / "resultados_costes.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
