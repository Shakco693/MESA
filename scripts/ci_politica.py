"""Guardián de la política de riesgo para GitHub Actions: `python -m scripts.ci_politica`.

FALLA si el código deja que el .env rebase un tope de `mesa/config.py`, si una ficha sin VALIDAR arriesga más de 0,10 % o si
algo figura VALIDADA sin aprobar su protocolo. AVISA (sin fallar) de qué opera: esa decisión es del dueño.
Cambiar un tope exige cambiar también este archivo: queda a la vista en la revisión.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

from mesa.config import TOPE_SPREAD, load_settings

RAIZ = Path(__file__).resolve().parent.parent
# demo no tiene topes de cantidad por decisión del dueño (0 = sin límite); lo que sigue vale en TODOS los modos
MAXIMOS = {"riesgo_pct": 0.25, "agil_riesgo_estandar_pct": 0.25, "agil_riesgo_aplus_pct": 0.25, "max_perdidas_seguidas": 3}
# y esto, además, en MODO=real
MAXIMOS_REAL = {"max_posiciones": 1, "max_ops_dia": 3, "stop_diario_pct": 0.75, "max_posiciones_global": 6,
                "max_ops_dia_global": 12, "max_riesgo_abierto_pct": 1.50}
MINIMOS = {"min_confianza": 70, "min_rr": 1.5}
SPREAD = {"BTCUSD": 80.0, "US100Cash": 15.0, "GOLD": 1.0, "EURUSD": 0.0006, "ETHUSD": 6.0}
RIESGO_SIN_VALIDAR = 0.10
APAGADAS = ("SOLO_ANALIZA", "SOMBRA", "CORTADA")
OPERAN = ("ACTIVA", "VALIDADA", "INCUBACION", "EXPERIMENTAL")


def _settings_con_env_laxo(modo: str):
    """El .env más permisivo posible: los topes del código tienen que aguantar."""
    laxo = {"MODO": modo, "RIESGO_PCT": "50", "AGIL_RIESGO_ESTANDAR_PCT": "50", "AGIL_RIESGO_APLUS_PCT": "50",
            "MAX_POSICIONES_GLOBAL": "99", "MAX_OPS_DIA_GLOBAL": "99", "MAX_PERDIDAS_SEGUIDAS": "99",
            "MAX_RIESGO_ABIERTO_PCT": "99", "MAX_POSICIONES": "99", "MAX_OPS_DIA": "99", "STOP_DIARIO_PCT": "99",
            "MIN_CONFIANZA": "0", "MIN_RR": "0", "MAX_SPREAD_USD": "9999", "SIMBOLOS": ",".join(TOPE_SPREAD)}
    laxo |= {f"MAX_SPREAD_{k.upper()}": "9999" for k in TOPE_SPREAD}
    with mock.patch.dict(os.environ, laxo, clear=True), tempfile.TemporaryDirectory() as d:
        return load_settings(Path(d) / "sin.env")


def topes() -> list[str]:
    mal = []
    for modo, maximos in (("demo", MAXIMOS), ("real", MAXIMOS | MAXIMOS_REAL)):
        s = _settings_con_env_laxo(modo)
        mal += [f"{modo}: {k} = {getattr(s, k)} (máx. {v})" for k, v in maximos.items() if getattr(s, k) > v]
        mal += [f"{modo}: {k} = {getattr(s, k)} (mín. {v})" for k, v in MINIMOS.items() if getattr(s, k) < v]
        mal += [f"{modo}: spread {k} = {v} (máx. {SPREAD.get(k, 'instrumento no autorizado')})"
                for k, v in s.max_spread.items() if v > SPREAD.get(k, 0)]
    return mal


def despliegues(fichas: dict[str, dict], resultados: dict) -> tuple[list[str], list[str]]:
    """(errores, avisos) de las fichas {nombre: {estado, familia, riesgo_pct}}."""
    mal, avisos = [], []
    for nombre, d in fichas.items():
        estado, fam, riesgo = d.get("estado"), d.get("familia"), float(d.get("riesgo_pct") or 0)
        if estado in APAGADAS:
            continue
        if estado not in OPERAN:
            mal.append(f"{nombre}: estado desconocido {estado!r}")
            continue
        tope = MAXIMOS["riesgo_pct"] if estado == "VALIDADA" else RIESGO_SIN_VALIDAR
        if riesgo > tope:
            mal.append(f"{nombre}: riesgo {riesgo} % > {tope} % como {estado}")
        p = d.get("params") or {}
        rr = p.get("tp_r") or (p["tp_atr"] / p["sl_atr"] if p.get("tp_atr") and p.get("sl_atr") else None)
        if rr is not None and rr <= MINIMOS["min_rr"]:
            mal.append(f"{nombre}: figura como {estado} pero no puede abrir nunca: objetivo {rr:g} R y el mínimo es {MINIMOS['min_rr']} R")
        if estado == "VALIDADA":
            c = resultados.get(nombre, {}).get("candidatos", {}).get(fam, {})
            if not (c.get("aprueba_IS") is True and c.get("aprueba_OOS") is True):
                mal.append(f"{nombre}: {fam} figura VALIDADA sin aprobar IS y OOS en resultados.json")
        else:
            avisos.append(f"{nombre}: {fam} opera como {estado} al {riesgo} %")
    return mal, avisos


def fichas() -> dict[str, dict]:
    """Todas las fichas despliegue.json de research/: una por familia, o una por instrumento."""
    out = {}
    for p in sorted((RAIZ / "research").glob("*/despliegue.json")):
        d = _json(p)
        out |= {f"{p.parent.name}/{d.get('familia') or 'PA'}": d} if "estado" in d else d
    return out


def _json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    mal, avisos = despliegues(fichas(), _json(RAIZ / "research" / "instrumentos" / "resultados.json"))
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
