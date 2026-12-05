"""Backtest de las reglas deterministas (roles 1, 4, 5 + límites duros) sobre H1.

Supuestos (conservadores):
- Precios de las velas = BID. Spread fijo (por defecto 40 USD): COMPRA entra a ask=open+spread y sale a bid;
  VENTA entra a bid=open y sale a ask (=bid+spread).
- Decisión al cierre de la vela H1 (ciclo horario), entrada a la apertura de la siguiente.
- Solo ciclos dentro del horario 07..22 hora El Salvador; máx. 3 ops/día, 1 posición, stop diario -1%.
- Si SL y TP caen en la misma vela, se asume SL (peor caso).
- Las noticias/sentimiento/LLM NO entran (no hay histórico fiable): solo pueden vetar en vivo,
  así que lo que opera en vivo es un subconjunto de lo que se valida aquí.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from .indicators import resample
from .risk import Limites, stop_diario_alcanzado
from .strategy import VENTANA, Params, analizar

TZ_SERVER = ZoneInfo("Europe/Athens")       # XM MT5 = EET/EEST
TZ_LOCAL = ZoneInfo("America/El_Salvador")


@dataclass
class Trade:
    lado: int
    t_entrada: pd.Timestamp
    entrada: float
    sl: float
    tp: float
    riesgo_usd: float
    t_salida: pd.Timestamp | None = None
    salida: float = 0.0
    pnl_usd: float = 0.0
    r: float = 0.0
    motivo: str = ""


@dataclass
class Resultado:
    trades: list[Trade] = field(default_factory=list)
    equity: list[float] = field(default_factory=list)
    balance_ini: float = 10_000.0

    def metricas(self) -> dict:
        pnl = np.array([t.pnl_usd for t in self.trades])
        g, l = pnl[pnl > 0].sum(), -pnl[pnl < 0].sum()
        eq = np.array([self.balance_ini] + self.equity)
        peak = np.maximum.accumulate(eq)
        dd = ((peak - eq) / peak).max() * 100 if len(eq) else 0.0
        return {
            "operaciones": int(len(pnl)),
            "win_rate": round(float((pnl > 0).mean() * 100), 1) if len(pnl) else 0.0,
            "profit_factor": round(float(g / l), 2) if l > 0 else float("inf") if g > 0 else 0.0,
            "pnl_usd": round(float(pnl.sum()), 2),
            "retorno_pct": round(float(pnl.sum() / self.balance_ini * 100), 2),
            "max_dd_pct": round(float(dd), 2),
            "r_medio": round(float(np.mean([t.r for t in self.trades])), 3) if self.trades else 0.0,
        }


def server_to_local(ts: pd.Timestamp) -> pd.Timestamp:
    return ts.tz_localize(TZ_SERVER, ambiguous=False, nonexistent="shift_forward").tz_convert(TZ_LOCAL)


def run(h1: pd.DataFrame, p: Params = Params(), spread: float = 40.0, balance: float = 10_000.0,
        riesgo_pct: float = 0.25, lim: Limites = Limites(), hora_ini: int = 7, hora_fin: int = 22,
        warmup: int = 900, desde: pd.Timestamp | None = None, hasta: pd.Timestamp | None = None) -> Resultado:
    """h1: velas H1 (bid) indexadas por hora de servidor (naive)."""
    h4_all, d1_all = resample(h1, "4h"), resample(h1, "1D")
    idx = h1.index
    o, hi, lo = h1["open"].to_numpy(), h1["high"].to_numpy(), h1["low"].to_numpy()
    res = Resultado(balance_ini=balance)
    bal = balance
    pos: Trade | None = None
    dia_actual, ops_dia, pnl_dia, bal_ini_dia = None, 0, 0.0, bal

    for i in range(warmup, len(h1) - 1):
        t_close = idx[i] + pd.Timedelta(hours=1)          # momento de decisión (cierre de vela i)
        loc = server_to_local(t_close)
        if loc.date() != dia_actual:
            dia_actual, ops_dia, pnl_dia, bal_ini_dia = loc.date(), 0, 0.0, bal

        # 1) gestionar posición abierta con la vela i
        if pos is not None and idx[i] >= pos.t_entrada:
            if pos.lado > 0:
                hit_sl, hit_tp = lo[i] <= pos.sl, hi[i] >= pos.tp
            else:
                hit_sl, hit_tp = hi[i] + spread >= pos.sl, lo[i] + spread <= pos.tp
            if hit_sl or hit_tp:
                px = pos.sl if hit_sl else pos.tp
                # gap: si la vela abre más allá del SL, se sale a la apertura (peor)
                if hit_sl:
                    op = o[i] if pos.lado > 0 else o[i] + spread
                    if (pos.lado > 0 and op < pos.sl) or (pos.lado < 0 and op > pos.sl):
                        px = op
                vol = pos.riesgo_usd / abs(pos.entrada - pos.sl)
                pos.pnl_usd = (px - pos.entrada) * pos.lado * vol
                pos.salida, pos.t_salida, pos.motivo = px, idx[i], "SL" if hit_sl else "TP"
                pos.r = pos.pnl_usd / pos.riesgo_usd
                bal += pos.pnl_usd
                pnl_dia += pos.pnl_usd
                res.trades.append(pos)
                res.equity.append(bal)
                pos = None

        if desde is not None and idx[i] < desde:
            continue
        if hasta is not None and idx[i] >= hasta:
            continue
        if pos is not None or not (hora_ini <= loc.hour <= hora_fin):
            continue
        if ops_dia >= lim.max_ops_dia or stop_diario_alcanzado(pnl_dia, bal_ini_dia, lim.stop_diario_pct):
            continue

        # 2) decidir con datos cerrados hasta la vela i
        w = h1.iloc[max(0, i - VENTANA["H1"] + 1): i + 1]
        h4 = h4_all[h4_all.index + pd.Timedelta(hours=4) <= t_close].iloc[-VENTANA["H4"]:]
        d1 = d1_all[d1_all.index + pd.Timedelta(days=1) <= t_close].iloc[-VENTANA["D1"]:]
        prop = analizar(w, h4, d1, spread, p, lim.max_spread_usd)
        if prop.accion == "ESPERAR" or prop.confianza < lim.min_confianza:
            continue
        lado = 1 if prop.accion == "COMPRA" else -1
        entrada = o[i + 1] + (spread if lado > 0 else 0.0)
        d_sl, d_tp = abs(prop.entrada - prop.sl), abs(prop.tp - prop.entrada)
        pos = Trade(lado, idx[i + 1], entrada, entrada - lado * d_sl, entrada + lado * d_tp,
                    riesgo_usd=bal * riesgo_pct / 100)
        ops_dia += 1
    return res


def load_mt5_h1(symbol: str = "BTCUSD", n: int = 9000) -> pd.DataFrame:
    import MetaTrader5 as mt5

    if not mt5.initialize():
        raise RuntimeError(f"MT5 init: {mt5.last_error()}")
    r = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H1, 1, n)   # desde 1: excluye vela en curso
    df = pd.DataFrame(r)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df.set_index("time")[["open", "high", "low", "close", "spread"]]
