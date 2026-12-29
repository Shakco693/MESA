"""Ejecuta research/instrumentos/PROTOCOLO.md (v2) y aplica la regla de despliegue.
Uso: python -m research.instrumentos.correr
Salida: resultados.json, despliegue.json (lo lee la mesa en vivo)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.oro.familias import (F0CruceEMAH4, F1DonchianD1, F2TendenciaD1, F3RetrocesoH4,  # noqa: E402
                                   F4ReversionD1, F5RangoAsiatico, F6SMC)
from research.oro.sim import Costes, cargar, metricas, remuestrear, simular  # noqa: E402

AQUI = Path(__file__).resolve().parent
CORTE_H1 = pd.Timestamp("2023-01-01")
ARCHIVO = {"GOLD": "gold", "US100Cash": "us100cash", "EURUSD": "eurusd", "BTCUSD": "btcusd",
           "ETHUSD": "ethusd"}   # ETHUSD el 10-dic: se operaba y no se podia medir
SESION_F5 = {"US100Cash": dict(rango=(16, 16), ventana=(17, 19))}


def costes(sym: str) -> Costes:
    sp = json.loads((ROOT / "data" / "specs_instrumentos.json").read_text())[sym]
    meta = json.loads((ROOT / "data" / f"{ARCHIVO[sym]}_h1_multi.json").read_text())
    h1 = pd.read_csv(ROOT / "data" / f"{ARCHIVO[sym]}_h1_multi.csv", usecols=["spread"])
    spread = max(float(h1.spread.median()) * meta["point"], meta["spread_actual"], float(sp["spread_now"]))

    def swap(v):
        if sp["swap_mode"] == 1:                   # puntos
            return v * sp["point"]
        if sp["swap_mode"] in (2, 3, 4):           # dinero por lote (USD) -> precio
            return v / sp["trade_contract_size"]
        raise ValueError(f"{sym}: swap_mode {sp['swap_mode']} no soportado")
    d3 = int(sp["swap_rollover3days"])
    return Costes(spread=spread, slip=0.2 * spread, swap_largo=swap(sp["swap_long"]), swap_corto=swap(sp["swap_short"]),
                  dia_triple=None if d3 not in range(7) else (d3 - 1) % 7, precio_ref=float(sp["mid"]))


def familias_h1(sym):
    f5 = SESION_F5.get(sym, {})
    return [("F0", F0CruceEMAH4, {}), ("F1", F1DonchianD1, {}), ("F2", F2TendenciaD1, {}),
            ("F3", F3RetrocesoH4, {}), ("F4", F4ReversionD1, {}), ("F5", F5RangoAsiatico, f5)]


def anios_planos(h1: pd.DataFrame) -> set[int]:
    d1 = remuestrear(h1, "1D").close
    return {int(y) for y, s in d1.groupby(d1.index.year)
            if y < CORTE_H1.year and len(s) > 100 and s.iloc[-1] / s.iloc[0] - 1 < 0.05}


def evaluar(nombre, F, kw, datos, cfg, corte, planos=None, n_min=60):
    tab = simular(datos, F(**kw), cfg=cfg).tabla()
    if tab.empty:
        tab = pd.DataFrame(columns=["t", "lado", "r", "motivo"])
    is_, oos = tab[tab.t < corte], tab[tab.t >= corte]
    m = metricas(is_.r.to_numpy(dtype=float))
    if planos is not None:
        sub = is_[is_.t.dt.year.isin(planos)].r
        c3 = len(sub) > 0 and sub.mean() >= 0
        c3_txt = f"R años planos {sub.mean():.3f}" if len(sub) else "sin ops en años planos"
    else:
        mitad = is_.t.min() + (is_.t.max() - is_.t.min()) / 2 if len(is_) else corte
        a, b = is_[is_.t < mitad].r, is_[is_.t >= mitad].r
        c3 = len(a) > 0 and len(b) > 0 and a.mean() >= 0 and b.mean() >= 0
        c3_txt = f"R mitades IS {a.mean() if len(a) else float('nan'):.3f} / {b.mean() if len(b) else float('nan'):.3f}"

    def pf_is(**extra):
        k = extra.pop("k", 1.0)
        t = simular(datos, F(k=k, **kw), cfg=cfg, **extra).tabla()
        return metricas(t[t.t < corte].r.to_numpy(dtype=float))["pf"] if not t.empty else 0.0
    vec = {k: pf_is(k=k) for k in (0.75, 1.25)}
    caro = pf_is(coste=1.5)
    crit = {f"1 n>={n_min}": m["n"] >= n_min, "2 PF>=1.2 t>=2.3": m["pf"] >= 1.2 and m["t"] >= 2.3 and m["r_medio"] > 0,
            "3 " + c3_txt: c3, "4 vecindad PF>=1": all(v >= 1.0 for v in vec.values()), "5 costes x1.5 PF>=1.05": caro >= 1.05}
    fila = {"IS": m, "IS_largos": metricas(is_[is_.lado > 0].r.to_numpy(dtype=float)),
            "IS_cortos": metricas(is_[is_.lado < 0].r.to_numpy(dtype=float)), "vecindad_pf": vec, "pf_costes_x1.5": caro,
            "criterios": {k: bool(v) for k, v in crit.items()}, "aprueba_IS": all(crit.values())}
    if fila["aprueba_IS"]:
        mo = metricas(oos.r.to_numpy(dtype=float))
        fila.update(OOS=mo, OOS_largos=metricas(oos[oos.lado > 0].r.to_numpy(dtype=float)),
                    OOS_cortos=metricas(oos[oos.lado < 0].r.to_numpy(dtype=float)),
                    aprueba_OOS=bool(mo["pf"] >= 1.15 and mo["r_medio"] > 0 and mo["dd_r"] <= 20))
    print(f"  {nombre:3s} IS {m}")
    print("      " + " | ".join(f"{k}: {'OK' if v else 'NO'}" for k, v in crit.items())
          + f" | vecindad {vec} | costes x1.5 {caro}")
    if "OOS" in fila:
        print(f"      OOS {fila['OOS']} -> {'APRUEBA' if fila['aprueba_OOS'] else 'NO aprueba'}"
              f" (largos {fila['OOS_largos']['total_r']} R, cortos {fila['OOS_cortos']['total_r']} R)")
    return fila


def decidir(cands: dict) -> dict:
    ok = [(n, f) for n, f in cands.items() if f.get("aprueba_OOS")]
    if ok:
        n, f = max(ok, key=lambda x: x[1]["IS"]["t"])
        return {"estado": "VALIDADA", "familia": n, "riesgo_pct": 0.25}
    n, f = max(cands.items(), key=lambda x: x[1]["IS"]["t"])
    if f["IS"]["r_medio"] > 0 and f["pf_costes_x1.5"] >= 1.0:
        return {"estado": "INCUBACION", "familia": n, "riesgo_pct": 0.10}
    return {"estado": "SOLO_ANALIZA", "familia": None, "riesgo_pct": 0.0, "mejor_t": n}


def main() -> int:
    res, dep = {}, {}
    for sym, arch in ARCHIVO.items():
        cfg = costes(sym)
        print(f"\n=== {sym}  spread {cfg.spread:g} slip {cfg.slip:g} swap L {cfg.swap_largo:g} C {cfg.swap_corto:g}"
              f" triple {cfg.dia_triple}")
        h1 = cargar(ROOT / "data" / f"{arch}_h1_multi.csv")
        planos = anios_planos(h1)
        print(f"  H1 {h1.index[0]}..{h1.index[-1]}  años IS planos/bajistas {sorted(planos)}")
        cands = {n: evaluar(n, F, kw, h1, cfg, CORTE_H1, planos=planos) for n, F, kw in familias_h1(sym)}
        m15 = cargar(ROOT / "data" / f"{arch}_m15.csv")
        corte15 = m15.index[0] + (m15.index[-1] - m15.index[0]) * 0.6
        print(f"  M15 {m15.index[0]}..{m15.index[-1]}  corte IS/OOS {corte15}")
        cands["F6"] = evaluar("F6", F6SMC, {}, m15, cfg, corte15, n_min=40)
        res[sym] = {"costes": cfg.__dict__, "anios_planos": sorted(planos), "candidatos": cands}
        dep[sym] = decidir(cands)
        print(f"  => DESPLIEGUE {sym}: {dep[sym]}")
    (AQUI / "resultados.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    (AQUI / "despliegue.json").write_text(json.dumps(dep, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
