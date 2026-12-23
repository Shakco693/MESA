"""Indicadores puros (pandas). Entrada: DataFrame con open/high/low/close indexado por tiempo."""
from __future__ import annotations

import pandas as pd


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def adx(df: pd.DataFrame, n: int = 14) -> pd.Series:
    """ADX de Wilder (n=14 por defecto). Devuelve Series alineada con df.index; tolera DataFrames cortos."""
    if df is None or len(df) == 0:
        return pd.Series(dtype=float)
    if len(df) < n or n <= 0:
        return pd.Series(float("nan"), index=df.index, dtype=float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    atr_s = tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    plus_s = plus_dm.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    minus_s = minus_dm.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    atr_safe = atr_s.replace(0.0, float("nan"))
    plus_di = (100.0 * plus_s / atr_safe).fillna(0.0).where(atr_s.notna())
    minus_di = (100.0 * minus_s / atr_safe).fillna(0.0).where(atr_s.notna())
    di_sum = (plus_di + minus_di).replace(0.0, float("nan"))
    dx = (100.0 * (plus_di - minus_di).abs() / di_sum).fillna(0.0).where(atr_s.notna())
    return dx.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def donchian(df: pd.DataFrame, n: int = 20) -> tuple[pd.Series, pd.Series]:
    """Canal de las n velas ANTERIORES (excluye la actual) para que la ruptura no se vea a sí misma."""
    return df["high"].rolling(n).max().shift(1), df["low"].rolling(n).min().shift(1)


def bollinger(s: pd.Series, n: int = 20, k: float = 2.0) -> tuple[pd.Series, pd.Series, pd.Series]:
    mid = s.rolling(n).mean()
    sd = s.rolling(n).std(ddof=0)
    return mid - k * sd, mid, mid + k * sd


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """H1 -> H4/D1 alineado a hora de servidor (igual que MT5)."""
    out = df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}
    )
    return out.dropna()
