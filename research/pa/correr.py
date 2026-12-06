"""PA BTCUSD (research/pa/PROTOCOLO.md).
  python -m research.pa.correr --is   [n=20 ret_tol=0.2 margen_sl=0.1]   -> solo IS (para iterar)
  python -m research.pa.correr --final [params]                            -> IS + OOS A + OOS B, escribe resultados"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mesa.estrategia_pa import PATRONES, ParamsPA, confirmacion_m5, detectar  # noqa: E402
from research.instrumentos.correr import costes  # noqa: E402
from research.oro.sim import cargar  # noqa: E402
from research.pa.sim import CostesPA, metricas, simular, tabla  # noqa: E402

AQUI = Path(__file__).resolve().parent
FIN_IS, INI_OOS = pd.Timestamp("2025-01-01"), pd.Timestamp("2025-01-01")


def datos():
    m15 = cargar(ROOT / "data" / "btcusd_m15_largo.csv").iloc[:-1]      # la última vela estaba en formación
    m5 = cargar(ROOT / "data" / "btcusd_m5.csv").iloc[:-1]
    c = costes("BTCUSD")
    return m15, m5, CostesPA(40.0, 8.0, c.swap_largo, c.swap_corto, c.precio_ref)


def ops_a(m15, senales, cost, p):
    pos = {t: i for i, t in enumerate(m15.index)}
    return tabla(simular(m15, [(pos[s.t] + 1, s) for s in senales], cost, p))


def ops_b(m5, senales, cost, p):
    ent = []
    for s in senales:
        if s.t + pd.Timedelta(minutes=15) < m5.index[0]:
            continue
        k = confirmacion_m5(m5, s, p)
        if k is not None:
            ent.append((k + 1, s))
    return tabla(simular(m5, ent, cost, p))


def dias(a, b):
    return max((b - a).total_seconds() / 86400, 1)


def evaluar(m15, m5, cost, p, final):
    res = {}
    t0, t1 = m15.index[0], m15.index[-1]
    for pat in PATRONES:
        s = detectar(m15, p, patrones=(pat,))
        ta = ops_a(m15, s, cost, p)
        is_ = ta[ta.t < FIN_IS]
        fila = {"IS_A": metricas(is_, dias(t0, FIN_IS))}
        vec = {}
        for k in (0.75, 1.25):
            pk = replace(p, n=max(5, round(p.n * k)))
            tk = ops_a(m15, detectar(m15, pk, patrones=(pat,)), cost, pk)
            vec[k] = metricas(tk[tk.t < FIN_IS], dias(t0, FIN_IS))["pf"]
        fila["vecindad_IS_pf"] = vec
        if final:
            oos = ta[ta.t >= INI_OOS]
            fila["OOS_A"] = metricas(oos, dias(INI_OOS, t1))
            tb = ops_b(m5, [x for x in s if x.t >= m5.index[0]], cost, p)
            fila["OOS_B_M5"] = metricas(tb, dias(m5.index[0], t1))
            fila["motivos_salida_B"] = tb.motivo.value_counts().to_dict() if len(tb) else {}
            fila["mfe_mae_B"] = {"mfe_medio": round(float(tb.mfe.mean()), 2), "mae_medio": round(float(tb.mae.mean()), 2)} if len(tb) else {}
            oa, ob = fila["OOS_A"], fila["OOS_B_M5"]
            fila["activa"] = bool(oa["pf"] >= 1.15 and oa["ops_dia"] >= 0.5 and ob["pf"] >= 1.15 and ob["ops_dia"] >= 0.5
                                  and all(v >= 1.0 for v in vec.values()))
        res[pat] = fila
        m = fila["IS_A"]
        print(f"{pat}  IS-A n={m['n']} ops/d={m['ops_dia']} PF={m['pf']} exp={m['exp_r']} neto={m['neto_r']}R dd={m['dd_r']}R "
              f"peor mes {m['peor_mes_r']}R | vecindad PF {vec}")
        if final:
            for k in ("OOS_A", "OOS_B_M5"):
                m = fila[k]
                print(f"     {k:8s} n={m['n']} ops/d={m['ops_dia']} PF={m['pf']} win={m['win']}% exp={m['exp_r']} "
                      f"neto={m['neto_r']}R dd={m['dd_r']}R ({m['dd_pct']}%) peor mes {m['peor_mes_r']}R")
            print(f"     => {'ACTIVA' if fila['activa'] else 'no se activa'}")
    return res


def main(argv) -> int:
    final = "--final" in argv
    kw = dict(a.split("=") for a in argv if "=" in a)
    p = ParamsPA(**{k: type(getattr(ParamsPA(), k))(v) for k, v in kw.items()})
    m15, m5, cost = datos()
    print(f"M15 {m15.index[0]} -> {m15.index[-1]} | M5 {m5.index[0]} -> {m5.index[-1]} | swap L/C {cost.swap_largo:.1f}/"
          f"{cost.swap_corto:.1f} | params {asdict(p)}")
    res = evaluar(m15, m5, cost, p, final)
    if final:
        (AQUI / "resultados.json").write_text(json.dumps({"params": asdict(p), "patrones": res}, indent=1,
                                                          ensure_ascii=False, default=str), encoding="utf-8")
        act = [k for k, v in res.items() if v["activa"]]
        dep = {"estado": "ACTIVA" if act else "SOMBRA", "simbolo": "BTCUSD", "patrones": act, "params": asdict(p),
               "riesgo_pct": 0.10, "nota": "decidido por research/pa/PROTOCOLO.md"}
        (AQUI / "despliegue.json").write_text(json.dumps(dep, indent=1, ensure_ascii=False), encoding="utf-8")
        print("despliegue:", dep["estado"], act)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
