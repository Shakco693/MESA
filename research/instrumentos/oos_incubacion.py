"""Revisión OOS única de las incubaciones F2 (VIGILANCIA.md). Uso: python -m research.instrumentos.oos_incubacion"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.instrumentos.correr import ARCHIVO, CORTE_H1, costes  # noqa: E402
from research.oro.familias import F2TendenciaD1  # noqa: E402
from research.oro.sim import cargar, metricas, simular  # noqa: E402


class F2Vivo(F2TendenciaD1):
    """F2 tal como opera en vivo: con TP de seguridad a 10 ATR."""
    def decisiones(self, h1):
        d = super().decisiones(h1)

        def envolver(f):
            def g(op):
                a = f(op)
                if a.entrar:
                    a.tp_dist = a.stop_dist / 3 * 10
                return a
            return g
        return {i: envolver(f) for i, f in d.items()}


def main() -> int:
    aqui = Path(__file__).parent
    dep_p = aqui / "despliegue.json"
    dep = json.loads(dep_p.read_text(encoding="utf-8"))
    out = {}
    for sym in ("GOLD", "US100Cash", "BTCUSD"):
        h1 = cargar(ROOT / "data" / f"{ARCHIVO[sym]}_h1_multi.csv")
        t = simular(h1, F2Vivo(), cfg=costes(sym)).tabla()
        o = t[t.t >= CORTE_H1]
        m = metricas(o.r.to_numpy(float))
        por_anio = {int(y): round(float(g.r.sum()), 2) for y, g in o.groupby(o.t.dt.year)}
        lados = {"largos": metricas(o[o.lado > 0].r.to_numpy(float)), "cortos": metricas(o[o.lado < 0].r.to_numpy(float))}
        decision = "SOLO_ANALIZA" if m["r_medio"] <= 0 else "INCUBACION"
        out[sym] = {"OOS": m, "R_por_anio": por_anio, **lados, "decision": decision}
        print(sym, "OOS", m, "\n   R por año", por_anio, "\n   largos", lados["largos"]["total_r"], "R  cortos",
              lados["cortos"]["total_r"], "R  ->", decision)
        if decision == "SOLO_ANALIZA" and dep.get(sym, {}).get("estado") == "INCUBACION":
            dep[sym] = {**dep[sym], "estado": "SOLO_ANALIZA", "estado_anterior": "INCUBACION",
                        "corte": f"OOS 2023+ R medio {m['r_medio']} ≤ 0 ({m['n']} ops)"}
    (aqui / "oos_incubacion.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    dep_p.write_text(json.dumps(dep, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
