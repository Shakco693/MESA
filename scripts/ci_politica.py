"""Guardián de la política de riesgo para GitHub Actions: `python -m scripts.ci_politica`.

FALLA si el código afloja un tope documentado en QUANT_MASTER_RISK_REPORT.md o si una estrategia figura VALIDADA sin
aprobar su protocolo. AVISA (sin fallar) de lo que opera en demo sin haber aprobado: esa decisión es del dueño.
Cambiar un tope exige cambiar también este archivo: queda a la vista en la revisión.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

from mesa import consenso
from mesa.config import TOPE_SPREAD, load_settings
from mesa.risk import Limites

RAIZ = Path(__file__).resolve().parent.parent
INSTRUMENTOS = RAIZ / "research" / "instrumentos"
MAXIMOS = {"riesgo_pct": 0.25, "max_posiciones": 1, "max_ops_dia": 3, "stop_diario_pct": 0.75}
MINIMOS = {"min_confianza": 70, "min_rr": 1.5}
SPREAD = {"BTCUSD": 80.0, "US100Cash": 15.0, "GOLD": 1.0, "EURUSD": 0.0006}
CARTERA = {"max_posiciones_global": 2, "max_ops_dia_global": 6, "max_perdidas_seguidas": 3, "max_riesgo_abierto_pct": 0.50}
RIESGO_SIN_VALIDAR = 0.10


def _settings_con_env_laxo():
    """El .env más permisivo posible: los topes del código tienen que aguantar."""
    laxo = {"MODO": "demo", "RIESGO_PCT": "50", "MAX_POSICIONES": "99", "MAX_OPS_DIA": "99", "STOP_DIARIO_PCT": "99",
            "MIN_CONFIANZA": "0", "MIN_RR": "0", "MAX_SPREAD_USD": "9999", "SIMBOLOS": ",".join(TOPE_SPREAD)}
    laxo |= {f"MAX_SPREAD_{k.upper()}": "9999" for k in TOPE_SPREAD}
    with mock.patch.dict(os.environ, laxo, clear=True), tempfile.TemporaryDirectory() as d:
        return load_settings(Path(d) / "sin.env")


def topes() -> list[str]:
    s, lim, mal = _settings_con_env_laxo(), Limites(), []
    mal += [f"{k} = {getattr(s, k)} (máx. {v})" for k, v in MAXIMOS.items() if getattr(s, k) > v]
    mal += [f"{k} = {getattr(s, k)} (mín. {v})" for k, v in MINIMOS.items() if getattr(s, k) < v]
    mal += [f"cartera {k} = {getattr(lim, k)} (máx. {v})" for k, v in CARTERA.items() if getattr(lim, k) > v]
    mal += [f"spread {k} = {v} (máx. {SPREAD.get(k, 'instrumento no autorizado')})"
            for k, v in s.max_spread.items() if v > SPREAD.get(k, 0)]
    if consenso.RIESGO_PCT > RIESGO_SIN_VALIDAR:
        mal.append(f"riesgo del consenso = {consenso.RIESGO_PCT} (máx. {RIESGO_SIN_VALIDAR})")
    return mal


def despliegues(dep: dict, resultados: dict, dep_pa: dict) -> tuple[list[str], list[str]]:
    """(errores, avisos)."""
    mal, avisos = [], []
    for sym, d in dep.items():
        estado, fam, riesgo = d.get("estado"), d.get("familia"), float(d.get("riesgo_pct") or 0)
        if estado == "SOLO_ANALIZA":
            continue
        if estado == "VALIDADA":
            c = resultados.get(sym, {}).get("candidatos", {}).get(fam, {})
            if not (c.get("aprueba_IS") is True and c.get("aprueba_OOS") is True):
                mal.append(f"{sym}: {fam} figura VALIDADA sin aprobar IS y OOS en resultados.json")
            if riesgo > MAXIMOS["riesgo_pct"]:
                mal.append(f"{sym}: riesgo {riesgo} % > {MAXIMOS['riesgo_pct']} %")
        elif estado in ("INCUBACION", "EXPERIMENTAL"):
            avisos.append(f"{sym}: {fam} opera en demo como {estado}, sin ventaja demostrada")
            if riesgo > RIESGO_SIN_VALIDAR:
                mal.append(f"{sym}: riesgo {riesgo} % > {RIESGO_SIN_VALIDAR} % sin estar validada")
        else:
            mal.append(f"{sym}: estado desconocido {estado!r}")
    if dep_pa.get("estado") == "ACTIVA":
        mal.append("PA figura ACTIVA, pero ningún patrón aprobó su protocolo")
    elif dep_pa.get("estado") == "EXPERIMENTAL":
        avisos.append(f"PA ({', '.join(dep_pa.get('patrones', []))}) opera en demo sin haber aprobado su backtest")
    if float(dep_pa.get("riesgo_pct") or 0) > RIESGO_SIN_VALIDAR:
        mal.append(f"PA: riesgo {dep_pa['riesgo_pct']} % > {RIESGO_SIN_VALIDAR} %")
    return mal, avisos


def _json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    mal, avisos = despliegues(_json(INSTRUMENTOS / "despliegue.json"), _json(INSTRUMENTOS / "resultados.json"),
                              _json(RAIZ / "research" / "pa" / "despliegue.json"))
    mal = topes() + mal
    en_actions = os.getenv("GITHUB_ACTIONS") == "true"
    for nivel, textos in (("error", mal), ("warning", avisos)):
        for t in textos:
            print(f"::{nivel} title=Política de riesgo::{t}" if en_actions else f"{nivel}: {t}")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("## Política de riesgo\n" + ("❌ Incumplida\n" if mal else "✅ Topes intactos\n")
                    + "".join(f"- ❌ {t}\n" for t in mal) + "".join(f"- ⚠️ {t}\n" for t in avisos))
    print(f"{len(mal)} errores, {len(avisos)} avisos")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
