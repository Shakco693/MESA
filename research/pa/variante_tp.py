"""PA variante "opción 1" (pedido del usuario 2026-12-06): TP alejado para que el R:R EFECTIVO con spread >= 1,52
(pasa el Escéptico sin relajarlo) + el veto H4/D1 del Escéptico aplicado también en el backtest (paridad con vivo).

NO es una iteración del protocolo PA (que ya cerró sin aprobar ningún patrón): es la medición de la variante que se
despliega como EXPERIMENTAL en demo. No escribe despliegue.json.
  python -m research.pa.variante_tp
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mesa.estrategia_pa import PATRONES, ParamsPA, detectar  # noqa: E402
from research.oro.sim import cargar, ema, remuestrear  # noqa: E402
from research.pa.correr import FIN_IS, INI_OOS, datos, dias, ops_a, ops_b  # noqa: E402
from research.pa.sim import metricas  # noqa: E402

AQUI = Path(__file__).resolve().parent


def _tend_serie(df: pd.DataFrame, fast: int, slow: int) -> pd.Series:
    """Misma regla que strategy._tendencia: +1 si close > EMArápida > EMAlenta, −1 al revés, 0 si no."""
    c = df.close
    f, s = ema(c, fast), ema(c, slow)
    t = np.where((c > f) & (f > s), 1, np.where((c < f) & (f < s), -1, 0))
    t[: slow + 2] = 0
    return pd.Series(t, index=df.index)


def tendencias_htf(h1: pd.DataFrame, periodo: str, fast: int, slow: int):
    """(cierres de cada vela, tendencia) — solo velas CERRADAS."""
    x = remuestrear(h1[["open", "high", "low", "close"]], periodo)
    t = _tend_serie(x, fast, slow)
    return (x.index + pd.Timedelta(periodo)).values, t.to_numpy()


def veto_htf(senales, h1):
    c4, t4 = tendencias_htf(h1, "4h", 50, 200)
    cd, td = tendencias_htf(h1, "1D", 20, 50)
    out = []
    for s in senales:
        tc = (s.t + pd.Timedelta(minutes=15)).to_datetime64()
        i4 = np.searchsorted(c4, tc, side="right") - 1
        idd = np.searchsorted(cd, tc, side="right") - 1
        th4 = t4[i4] if i4 >= 0 else 0
        thd = td[idd] if idd >= 0 else 0
        if th4 == -s.lado or thd == -s.lado:
            continue
        out.append(s)
    return out


def main() -> int:
    m15, m5, cost = datos()
    h1 = cargar(ROOT / "data" / "btcusd_h1_multi.csv")
    base = json.loads((AQUI / "despliegue.json").read_text(encoding="utf-8"))["params"]
    p = replace(ParamsPA(**{k: v for k, v in base.items() if k != "rr_ef_min"}), rr_ef_min=1.52)
    t0, t1 = m15.index[0], m15.index[-1]
    res = {}
    print(f"params {asdict(p)}")
    for pat in PATRONES:
        s = veto_htf(detectar(m15, p, patrones=(pat,)), h1)
        ta = ops_a(m15, s, cost, p)
        tb = ops_b(m5, [x for x in s if x.t >= m5.index[0]], cost, p)
        fila = {"IS_A": metricas(ta[ta.t < FIN_IS], dias(t0, FIN_IS)),
                "OOS_A": metricas(ta[ta.t >= INI_OOS], dias(INI_OOS, t1)),
                "OOS_B_M5": metricas(tb, dias(m5.index[0], t1)),
                "motivos_salida_B": tb.motivo.value_counts().to_dict() if len(tb) else {}}
        res[pat] = fila
        for k in ("IS_A", "OOS_A", "OOS_B_M5"):
            m = fila[k]
            print(f"{pat} {k:8s} n={m['n']} ops/d={m['ops_dia']} PF={m['pf']} win={m['win']}% exp={m['exp_r']} "
                  f"neto={m['neto_r']}R dd={m['dd_r']}R peor mes {m['peor_mes_r']}R")
    (AQUI / "resultados_variante_tp.json").write_text(
        json.dumps({"params": asdict(p), "veto_htf": True, "patrones": res}, indent=1, ensure_ascii=False, default=str),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
