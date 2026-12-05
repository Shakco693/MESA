"""Backtest H1 último año con spread 40 USD.

Protocolo anti-sobreoptimización (fijado ANTES de ver resultados):
- Variantes pre-registradas (máx. 4). Se elige en los primeros 8 meses (IS) por PF,
  y se reporta tal cual en los últimos 4 meses (OOS) y en el año completo.
- Criterio: PF >= 1.3 y DD <= 15% en el año completo y PF OOS >= 1.0.

Uso:  python -m scripts.backtest [--refresh]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mesa.backtest import Resultado, load_mt5_h1, run  # noqa: E402
from mesa.strategy import Params  # noqa: E402

# Ronda 1 (DESCARTADA 2026-12-05: PF año 0.51-1.00, OOS <= 1.03). Se conserva como registro.
RONDA1 = {
    "A_dc20_sl1.5_tp3": Params(familia="donchian_h1", atr_tf="H1", donchian_n=20, sl_atr=1.5, tp_atr=3.0),
    "B_dc20_sl2_tp4": Params(familia="donchian_h1", atr_tf="H1", donchian_n=20, sl_atr=2.0, tp_atr=4.0),
    "C_dc55_sl1.5_tp3": Params(familia="donchian_h1", atr_tf="H1", donchian_n=55, sl_atr=1.5, tp_atr=3.0),
    "D_dc55_sl2_tp4": Params(familia="donchian_h1", atr_tf="H1", donchian_n=55, sl_atr=2.0, tp_atr=4.0),
}
# Ronda 2 (pre-registrada antes de correrla): tendencia EMA20/80 H4, la única familia BTC con
# evidencia previa independiente (EXP-010). Stops con ATR H4. Última ronda: si no pasa, no se sigue buscando.
RONDA2 = {
    "E_cruceH4_sl1.5_tp3": Params(familia="ema_h4", atr_tf="H4", sl_atr=1.5, tp_atr=3.0),
    "F_cruceH4_sl2_tp4": Params(familia="ema_h4", atr_tf="H4", sl_atr=2.0, tp_atr=4.0),
    "G_pullback_sl1.5_tp3": Params(familia="ema_h4_pullback", atr_tf="H4", sl_atr=1.5, tp_atr=3.0),
    "H_pullback_sl2_tp4": Params(familia="ema_h4_pullback", atr_tf="H4", sl_atr=2.0, tp_atr=4.0),
}
VARIANTES = {**RONDA1, **RONDA2}
def sub(res: Resultado, d, h) -> Resultado:
    """Sub-periodo por fecha de entrada (la equity se reconstruye desde el balance inicial)."""
    tr = [t for t in res.trades if (d is None or t.t_entrada >= d) and (h is None or t.t_entrada < h)]
    out = Resultado(trades=tr, balance_ini=res.balance_ini)
    b = res.balance_ini
    for t in tr:
        b += t.pnl_usd
        out.equity.append(b)
    return out


CACHE = ROOT / "data" / "btcusd_h1.csv"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--spread", type=float, default=40.0)
    ap.add_argument("--solo", default="", help="correr solo esta variante")
    ap.add_argument("--ronda", default="2", help="1, 2 o todas")
    a = ap.parse_args()
    if a.refresh or not CACHE.exists():
        df = load_mt5_h1(n=10_000)
        df.to_csv(CACHE)
    df = pd.read_csv(CACHE, index_col=0, parse_dates=True)
    fin = df.index[-1]
    inicio = fin - pd.Timedelta(days=365)
    corte = inicio + pd.Timedelta(days=243)    # ~8 meses IS / ~4 meses OOS
    print(f"datos {df.index[0]} .. {fin} ({len(df)} velas); año {inicio.date()}..{fin.date()}; corte IS/OOS {corte.date()}")
    out = {}
    variantes = {"1": RONDA1, "2": RONDA2}.get(a.ronda, VARIANTES)
    for nombre, p in variantes.items():
        if a.solo and a.solo != nombre:
            continue
        res = run(df, p, spread=a.spread, desde=inicio)
        fila = {"ANIO": res.metricas(), "IS": sub(res, None, corte).metricas(), "OOS": sub(res, corte, None).metricas()}
        out[nombre] = fila
        print(nombre, json.dumps(fila, ensure_ascii=False))
    (ROOT / "data" / f"backtest_ronda{a.ronda}.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
