"""Backtest de la MISMA estrategia de producción (variante E: cruce EMA20/80 H4, SL 1.5 ATR H4, TP 3 ATR H4)
en Nasdaq (US100Cash), Oro (GOLD) y EURUSD. BTCUSD se incluye como referencia.

Protocolo (fijado ANTES de ver resultados, 2026-12-06):
- Sin optimizar nada: mismos parámetros que BTC. Ninguna variante nueva.
- Spread fijo = el MAYOR entre la mediana histórica del spread de las velas H1 de XM y el spread actual.
- Criterio de aprobación (igual que BTC): último año PF >= 1.3 y DD <= 15 %, e historial completo PF >= 1.0.
- Resultado informativo: todos se activan en DEMO igualmente (decisión del usuario), marcando los que no pasan.

Uso:  python -m scripts.backtest_multi [--refresh]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mesa.backtest import Resultado, run  # noqa: E402
from mesa.risk import Limites  # noqa: E402
from mesa.strategy import Params  # noqa: E402
from scripts.backtest import sub  # noqa: E402

SIMBOLOS = ["US100Cash", "GOLD", "EURUSD", "BTCUSD"]
P = Params(familia="ema_h4", atr_tf="H4", sl_atr=1.5, tp_atr=3.0)


def descargar(sym: str, n: int = 60_000) -> tuple[pd.DataFrame, float, float]:
    import MetaTrader5 as mt5

    if not mt5.initialize():
        raise RuntimeError(f"MT5 init: {mt5.last_error()}")
    mt5.symbol_select(sym, True)
    info = mt5.symbol_info(sym)
    r = None
    while n >= 2000 and (r is None or len(r) == 0):
        r = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_H1, 1, n)
        n //= 2
    if r is None or len(r) == 0:
        raise RuntimeError(f"{sym}: sin velas H1 ({mt5.last_error()})")
    df = pd.DataFrame(r)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df = df.set_index("time")[["open", "high", "low", "close", "spread"]]
    t = mt5.symbol_info_tick(sym)
    return df, float(info.point), float(t.ask - t.bid)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    out = {}
    for sym in SIMBOLOS:
        cache = ROOT / "data" / f"{sym.lower()}_h1_multi.csv"
        meta = ROOT / "data" / f"{sym.lower()}_h1_multi.json"
        if a.refresh or not cache.exists():
            df, point, spread_now = descargar(sym)
            df.to_csv(cache)
            meta.write_text(json.dumps({"point": point, "spread_actual": spread_now}))
        df = pd.read_csv(cache, index_col=0, parse_dates=True)
        m = json.loads(meta.read_text())
        spread = max(float(df["spread"].median()) * m["point"], m["spread_actual"])
        fin = df.index[-1]
        anio = fin - pd.Timedelta(days=365)
        res = run(df, P, spread=spread, lim=Limites(max_spread_usd=spread * 10))
        fila = {
            "datos": f"{df.index[0].date()}..{fin.date()} ({len(df)} velas H1)",
            "spread_usado": spread,
            "HISTORIAL": res.metricas(),
            "ULTIMO_ANIO": sub(res, anio, None).metricas(),
            "POR_ANIO": {str(y): sub(res, pd.Timestamp(f"{y}-01-01"), pd.Timestamp(f"{y+1}-01-01")).metricas()
                         for y in sorted({t.t_entrada.year for t in res.trades})},
        }
        u, h = fila["ULTIMO_ANIO"], fila["HISTORIAL"]
        fila["APRUEBA"] = bool(u["profit_factor"] >= 1.3 and u["max_dd_pct"] <= 15 and h["profit_factor"] >= 1.0)
        out[sym] = fila
        print(sym, fila["datos"], f"spread={spread:g}")
        print("   historial ", h)
        print("   último año", u)
        print("   APRUEBA" if fila["APRUEBA"] else "   NO aprueba")
    (ROOT / "data" / "backtest_multi.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
