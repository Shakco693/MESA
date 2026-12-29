"""Tests de auditoria 2026-12-22 para estrategia_don: anti-tarde, Edge407 y modo bidireccional."""
import numpy as np
import pandas as pd
from mesa.estrategia_don import ParamsDON, evaluar, trailing


def _df_trend(n=500, slope=1.0, spread_px=0.5):
    idx = pd.date_range("2026-01-01", periods=n, freq="h", tz="UTC")
    base = 1000.0 + np.arange(n) * slope
    return pd.DataFrame({
        "open": base,
        "high": base + 2.0,
        "low": base - 2.0,
        "close": base,
        "spread_px": spread_px,
    }, index=idx)


def test_don_anti_late_blocks_chased_breakout():
    df = _df_trend(500, slope=1.0, spread_px=0.2)
    df.iloc[-1, df.columns.get_loc("close")] = df["high"].iloc[-2] + 50.0
    df.iloc[-1, df.columns.get_loc("high")] = df["close"].iloc[-1]
    sig, mot = evaluar(df, ParamsDON(donchian_n=72, max_chase_atr=1.5))
    assert sig is None and "tard" in mot.lower()


def test_don_edge407_blocks_high_spread():
    df = _df_trend(500, slope=1.0, spread_px=5.0)
    df.iloc[-1, df.columns.get_loc("close")] = df["high"].iloc[-2] + 1.0
    sig, mot = evaluar(df, ParamsDON(donchian_n=72, max_spread_atr=0.12))
    assert sig is None and "Edge407" in mot


def test_don_bidirectional_short_and_trailing():
    df = _df_trend(500, slope=-1.0, spread_px=0.1)
    df.iloc[-1, df.columns.get_loc("close")] = df["low"].iloc[-2] - 1.0
    p = ParamsDON(donchian_n=72, solo_compras=False, max_chase_atr=2.0)
    sig, mot = evaluar(df, p)
    assert sig is not None and sig.lado == -1
    sl_tr = trailing(1000.0, 10.0, 900.0, p, lado=-1)
    assert sl_tr == 960.0
