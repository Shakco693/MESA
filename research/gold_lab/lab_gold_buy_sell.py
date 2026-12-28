#!/usr/bin/env python3
"""Backtest IS/OOS (60/40) + 1.5x spread stress for GOLD BUY+SELL in mesa_trading_btc.

Compares:
- Baseline: current GOLD config (long-only H1 trident: DON + MOM_H1 + ORB_LON_GOLD)
- Test A: H1 BUY+SELL on DON, MOM_H1, ORB_LON_GOLD (unrestricted & with H4/D1 bearish macro filters)
- Test B: M15 AGIL (PERFIL_H1_SIMBOLOS) PULLBACK_M15 BUY+SELL (with RUPTURA_M15 OFF) + liquidity-sweep pullback
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT_JSON = Path(__file__).resolve().parent / "gold_buy_sell_results.json"

SPREAD_FLOOR_USD = 0.35


def load_csv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    if pd.api.types.is_numeric_dtype(df["time"]):
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_localize(None)
    else:
        df["time"] = pd.to_datetime(df["time"])
    df = df.sort_values("time").drop_duplicates("time").set_index("time")
    for col in ("open", "high", "low", "close"):
        df[col] = df[col].astype(float)
    if "spread" in df.columns:
        sp = df["spread"].astype(float)
        # In XM CSVs, spread may be in points (e.g. 35 -> $0.35) or USD (0.35)
        med = float(sp.median())
        if med > 5.0:
            sp = sp * 0.01
        df["spread_usd"] = np.maximum(sp.fillna(SPREAD_FLOOR_USD), SPREAD_FLOOR_USD)
    else:
        df["spread_usd"] = SPREAD_FLOOR_USD
    return df


def calc_ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def calc_atr_sma(df: pd.DataFrame, n: int = 14) -> pd.Series:
    h, l, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def calc_atr_ewm(df: pd.DataFrame, n: int = 14) -> pd.Series:
    h, l, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / n, adjust=False).mean()


def calc_adx(df: pd.DataFrame, n: int = 14) -> pd.Series:
    h = df["high"].to_numpy(dtype=float)
    l = df["low"].to_numpy(dtype=float)
    c = df["close"].to_numpy(dtype=float)
    up = np.diff(h, prepend=h[0])
    dn = np.diff(-l, prepend=-l[0])
    plus_dm = np.where((up > dn) & (up > 0), up, 0.0)
    minus_dm = np.where((dn > up) & (dn > 0), dn, 0.0)
    prev_c = np.roll(c, 1)
    prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    alpha = 1.0 / float(n)
    tr_s = pd.Series(tr, index=df.index).ewm(alpha=alpha, adjust=False).mean()
    p_s = pd.Series(plus_dm, index=df.index).ewm(alpha=alpha, adjust=False).mean()
    m_s = pd.Series(minus_dm, index=df.index).ewm(alpha=alpha, adjust=False).mean()
    pdi = 100.0 * p_s / tr_s.replace(0.0, np.nan)
    mdi = 100.0 * m_s / tr_s.replace(0.0, np.nan)
    dx = (100.0 * (pdi - mdi).abs() / (pdi + mdi).replace(0.0, np.nan)).fillna(0.0)
    return dx.ewm(alpha=alpha, adjust=False).mean()


def resample_ohlc(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    agg = df.resample(rule, label="left", closed="left").agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
    }).dropna()
    return agg


def align_higher_tf(base_idx: pd.DatetimeIndex, htf: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Zero-lookahead alignment: use strictly closed HTF bars (shift by 1 HTF bar)."""
    shifted = htf[cols].shift(1)
    aligned = shifted.reindex(base_idx, method="ffill")
    return aligned


@dataclass
class Trade:
    entry_idx: int
    exit_idx: int
    side: int
    r_net: float
    is_oos: bool


def summarize_trades(trades: list[Trade], split_idx: int) -> dict:
    def _stats(ts: list[Trade]) -> dict:
        n = len(ts)
        if n == 0:
            return {"n": 0, "wr": 0.0, "pf": 0.0, "r": 0.0, "dd": 0.0, "g4": 0, "g6": 0}
        rs = np.array([t.r_net for t in ts], dtype=float)
        wins = rs[rs > 0]
        losses = rs[rs <= 0]
        gp = float(wins.sum())
        gl = float(-losses.sum())
        pf = (gp / gl) if gl > 1e-9 else (99.0 if gp > 0 else 0.0)
        eq = np.cumsum(rs)
        peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
        dd = float(np.max(peak - eq)) if len(eq) else 0.0
        return {
            "n": n,
            "wr": round(100.0 * len(wins) / n, 1),
            "pf": round(pf, 3),
            "r": round(float(rs.sum()), 2),
            "dd": round(dd, 2),
            "g4": int(np.sum(rs >= 4.0)),
            "g6": int(np.sum(rs >= 6.0)),
        }

    is_t = [t for t in trades if t.entry_idx < split_idx]
    oos_t = [t for t in trades if t.entry_idx >= split_idx]
    return {"all": _stats(trades), "is": _stats(is_t), "oos": _stats(oos_t)}


def sim_trade_h1(
    o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray, sp: np.ndarray,
    sig_i: int, side: int, sl_dist: float, tp_r: float,
    be_r: float, be_buf_r: float, trail_dist: float, max_hold: int,
    spread_mult: float = 1.0,
) -> tuple[int, float]:
    """Enter on open[sig_i + 1], pay spread_mult * spread[sig_i + 1].
    SL checked before TP; BE/trail updated AFTER checking SL on each bar (zero lookahead)."""
    n = len(o)
    ei = sig_i + 1
    if ei >= n or sl_dist <= 0:
        return ei, 0.0
    cost = float(sp[ei]) * spread_mult
    entry = float(o[ei])
    sl = entry - side * sl_dist
    tp = entry + side * (tp_r * sl_dist)
    best = entry
    be_done = False

    last_j = min(n - 1, ei + max_hold - 1)
    for j in range(ei, last_j + 1):
        hj, lj, cj = float(h[j]), float(l[j]), float(c[j])
        # 1) Check SL first (conservative)
        if side == 1:
            if lj <= sl:
                pnl = (sl - entry) - cost
                return j, pnl / sl_dist
            if hj >= tp:
                pnl = (tp - entry) - cost
                return j, pnl / sl_dist
            if hj > best:
                best = hj
            # 2) Update BE / trailing for next bar
            if be_r > 0 and not be_done and (best - entry) >= be_r * sl_dist:
                be_sl = entry + be_buf_r * sl_dist
                if be_sl > sl:
                    sl = be_sl
                be_done = True
            if trail_dist > 0:
                tr_sl = best - trail_dist
                if tr_sl > sl:
                    sl = tr_sl
        else:
            if hj >= sl:
                pnl = (entry - sl) - cost
                return j, pnl / sl_dist
            if lj <= tp:
                pnl = (entry - tp) - cost
                return j, pnl / sl_dist
            if lj < best:
                best = lj
            if be_r > 0 and not be_done and (entry - best) >= be_r * sl_dist:
                be_sl = entry - be_buf_r * sl_dist
                if be_sl < sl:
                    sl = be_sl
                be_done = True
            if trail_dist > 0:
                tr_sl = best + trail_dist
                if tr_sl < sl:
                    sl = tr_sl

    exit_px = float(c[last_j])
    pnl = side * (exit_px - entry) - cost
    return last_j, pnl / sl_dist


# ============================================================================
# TEST A: H1 TRIDENT (DON, MOM_H1, ORB_LON_GOLD)
# ============================================================================
def prepare_h1(df: pd.DataFrame) -> dict:
    h4 = resample_ohlc(df, "4h")
    h4["ema20"] = calc_ema(h4["close"], 20)
    h4["ema50"] = calc_ema(h4["close"], 50)
    h4["adx14"] = calc_adx(h4, 14)

    d1 = resample_ohlc(df, "1D")
    d1["ema20"] = calc_ema(d1["close"], 20)
    d1["ema50"] = calc_ema(d1["close"], 50)
    d1["ema200"] = calc_ema(d1["close"], 200)
    d1["adx14"] = calc_adx(d1, 14)

    h4_al = align_higher_tf(df.index, h4, ["ema20", "ema50", "adx14"])
    d1_al = align_higher_tf(df.index, d1, ["ema20", "ema50", "ema200", "adx14"])

    atr14 = calc_atr_sma(df, 14)
    ema100 = calc_ema(df["close"], 100)
    don200_hi = df["high"].shift(1).rolling(200).max()
    don200_lo = df["low"].shift(1).rolling(200).min()
    don30_hi = df["high"].shift(1).rolling(30).max()
    don30_lo = df["low"].shift(1).rolling(30).min()

    # Asian range (00-06 UTC) per UTC date for ORB_LON_GOLD
    hours = df.index.hour.to_numpy()
    dates = df.index.strftime("%Y-%m-%d").to_numpy()

    return {
        "o": df["open"].to_numpy(),
        "h": df["high"].to_numpy(),
        "l": df["low"].to_numpy(),
        "c": df["close"].to_numpy(),
        "sp": df["spread_usd"].to_numpy(),
        "hours": hours,
        "dates": dates,
        "atr14": atr14.to_numpy(),
        "ema100": ema100.to_numpy(),
        "don200_hi": don200_hi.to_numpy(),
        "don200_lo": don200_lo.to_numpy(),
        "don30_hi": don30_hi.to_numpy(),
        "don30_lo": don30_lo.to_numpy(),
        "h4_e20": h4_al["ema20"].to_numpy(),
        "h4_e50": h4_al["ema50"].to_numpy(),
        "h4_adx": h4_al["adx14"].to_numpy(),
        "d1_e20": d1_al["ema20"].to_numpy(),
        "d1_e50": d1_al["ema50"].to_numpy(),
        "d1_e200": d1_al["ema200"].to_numpy(),
        "d1_adx": d1_al["adx14"].to_numpy(),
    }


def short_filter_ok(arr: dict, i: int, mode: str) -> bool:
    if mode == "none":
        return True
    h4_bear = (arr["h4_e20"][i] < arr["h4_e50"][i])
    h4_adx = arr["h4_adx"][i]
    d1_bear = (arr["d1_e20"][i] < arr["d1_e50"][i])
    d1_adx = arr["d1_adx"][i]
    if mode == "h4_adx20":
        return bool(h4_bear and h4_adx >= 20.0)
    if mode == "h4_adx25":
        return bool(h4_bear and h4_adx >= 25.0)
    if mode == "d1_adx20":
        return bool(d1_bear and d1_adx >= 20.0)
    if mode == "h4_d1_adx20":
        return bool(h4_bear and h4_adx >= 20.0 and d1_bear)
    if mode == "d1_below_ema200":
        return bool(arr["c"][i] < arr["d1_e200"][i])
    raise ValueError(mode)


def run_don(arr: dict, split_idx: int, allow_long: bool, allow_short: bool, short_filter: str, spread_mult: float) -> list[Trade]:
    n = len(arr["c"])
    trades: list[Trade] = []
    busy_until = -1
    for i in range(250, n - 2):
        if i <= busy_until:
            continue
        atr = arr["atr14"][i]
        d1_e200 = arr["d1_e200"][i]
        if not np.isfinite(atr) or atr <= 0 or not np.isfinite(d1_e200):
            continue
        if arr["sp"][i] / atr > 0.12:
            continue
        c = arr["c"][i]
        side = 0
        if allow_long and c > d1_e200 and c > arr["don200_hi"][i]:
            side = 1
        elif allow_short and c < d1_e200 and c < arr["don200_lo"][i] and short_filter_ok(arr, i, short_filter):
            side = -1
        if side == 0:
            continue
        sl_dist = 1.5 * atr
        if sl_dist < 4.0 * arr["sp"][i]:
            continue
        exit_j, r_net = sim_trade_h1(
            arr["o"], arr["h"], arr["l"], arr["c"], arr["sp"],
            i, side, sl_dist, tp_r=8.0,  # 12 ATR / 1.5 ATR = 8R
            be_r=0.0, be_buf_r=0.0, trail_dist=6.0 * atr, max_hold=120,
            spread_mult=spread_mult,
        )
        trades.append(Trade(i + 1, exit_j, side, r_net, (i + 1) >= split_idx))
        busy_until = exit_j
    return trades


def run_mom(arr: dict, split_idx: int, allow_long: bool, allow_short: bool, short_filter: str, spread_mult: float) -> list[Trade]:
    n = len(arr["c"])
    trades: list[Trade] = []
    busy_until = -1
    for i in range(150, n - 2):
        if i <= busy_until:
            continue
        if arr["hours"][i] in (20, 21, 22, 23):
            continue
        atr = arr["atr14"][i]
        e100 = arr["ema100"][i]
        if not np.isfinite(atr) or atr <= 0 or not np.isfinite(e100):
            continue
        c = arr["c"][i]
        side = 0
        if allow_long and c > e100 and c > arr["don30_hi"][i]:
            chase = (c - arr["don30_hi"][i]) / atr
            if chase <= 2.0:
                side = 1
        elif allow_short and c < e100 and c < arr["don30_lo"][i] and short_filter_ok(arr, i, short_filter):
            chase = (arr["don30_lo"][i] - c) / atr
            if chase <= 2.0:
                side = -1
        if side == 0:
            continue
        sl_dist = 2.2 * atr
        if sl_dist < 4.0 * arr["sp"][i]:
            continue
        exit_j, r_net = sim_trade_h1(
            arr["o"], arr["h"], arr["l"], arr["c"], arr["sp"],
            i, side, sl_dist, tp_r=12.0,
            be_r=1.5, be_buf_r=0.10, trail_dist=6.0 * atr, max_hold=168,
            spread_mult=spread_mult,
        )
        trades.append(Trade(i + 1, exit_j, side, r_net, (i + 1) >= split_idx))
        busy_until = exit_j
    return trades


def run_orb(arr: dict, split_idx: int, allow_long: bool, allow_short: bool, short_filter: str, spread_mult: float) -> list[Trade]:
    n = len(arr["c"])
    trades: list[Trade] = []
    busy_until = -1
    used_dates: set[str] = set()
    # Precompute Asian range per date
    asia_hi: dict[str, float] = {}
    asia_lo: dict[str, float] = {}
    asia_cnt: dict[str, int] = {}
    for i in range(n):
        if 0 <= arr["hours"][i] <= 6:
            d = arr["dates"][i]
            asia_hi[d] = max(asia_hi.get(d, -1e18), arr["h"][i])
            asia_lo[d] = min(asia_lo.get(d, 1e18), arr["l"][i])
            asia_cnt[d] = asia_cnt.get(d, 0) + 1

    for i in range(150, n - 2):
        if i <= busy_until:
            continue
        hr = arr["hours"][i]
        if not (7 <= hr <= 11):
            continue
        d = arr["dates"][i]
        if d in used_dates or asia_cnt.get(d, 0) < 4:
            continue
        atr = arr["atr14"][i]
        e100 = arr["ema100"][i]
        if not np.isfinite(atr) or atr <= 0 or not np.isfinite(e100):
            continue
        c = arr["c"][i]
        ah, al = asia_hi[d], asia_lo[d]
        side = 0
        if allow_long and c > e100 and c > ah:
            if (c - ah) / atr <= 2.0:
                side = 1
        elif allow_short and c < e100 and c < al and short_filter_ok(arr, i, short_filter):
            if (al - c) / atr <= 2.0:
                side = -1
        if side == 0:
            continue
        sl_dist = 1.5 * atr
        if sl_dist < 4.0 * arr["sp"][i]:
            continue
        used_dates.add(d)
        exit_j, r_net = sim_trade_h1(
            arr["o"], arr["h"], arr["l"], arr["c"], arr["sp"],
            i, side, sl_dist, tp_r=12.0,
            be_r=1.5, be_buf_r=0.10, trail_dist=6.0 * atr, max_hold=24,
            spread_mult=spread_mult,
        )
        trades.append(Trade(i + 1, exit_j, side, r_net, (i + 1) >= split_idx))
        busy_until = exit_j
    return trades


# ============================================================================
# TEST B: M15 AGIL (PERFIL_H1_SIMBOLOS) ON GOLD
# ============================================================================
def prepare_m15(df_m15: pd.DataFrame) -> dict:
    h1 = resample_ohlc(df_m15, "1h")
    h1["ema20"] = calc_ema(h1["close"], 20)
    h1["ema50"] = calc_ema(h1["close"], 50)
    h1["atr14"] = calc_atr_ewm(h1, 14)
    h1["adx14"] = calc_adx(h1, 14)

    h4 = resample_ohlc(df_m15, "4h")
    h4["ema20"] = calc_ema(h4["close"], 20)
    h4["ema50"] = calc_ema(h4["close"], 50)
    h4["adx14"] = calc_adx(h4, 14)

    h1_al = align_higher_tf(df_m15.index, h1, ["ema20", "ema50", "atr14", "adx14"])
    h4_al = align_higher_tf(df_m15.index, h4, ["ema20", "ema50", "adx14"])

    ema8 = calc_ema(df_m15["close"], 8)
    ema20 = calc_ema(df_m15["close"], 20)
    atr14 = calc_atr_ewm(df_m15, 14)
    don10_hi = df_m15["high"].shift(1).rolling(10).max()
    don10_lo = df_m15["low"].shift(1).rolling(10).min()
    sw8_hi = df_m15["high"].shift(1).rolling(8).max()
    sw8_lo = df_m15["low"].shift(1).rolling(8).min()

    return {
        "o": df_m15["open"].to_numpy(),
        "h": df_m15["high"].to_numpy(),
        "l": df_m15["low"].to_numpy(),
        "c": df_m15["close"].to_numpy(),
        "sp": df_m15["spread_usd"].to_numpy(),
        "hours": df_m15.index.hour.to_numpy(),
        "ema8": ema8.to_numpy(),
        "ema20": ema20.to_numpy(),
        "atr_m15": atr14.to_numpy(),
        "don10_hi": don10_hi.to_numpy(),
        "don10_lo": don10_lo.to_numpy(),
        "sw8_hi": sw8_hi.to_numpy(),
        "sw8_lo": sw8_lo.to_numpy(),
        "h1_e20": h1_al["ema20"].to_numpy(),
        "h1_e50": h1_al["ema50"].to_numpy(),
        "h1_atr": h1_al["atr14"].to_numpy(),
        "h1_adx": h1_al["adx14"].to_numpy(),
        "h4_e20": h4_al["ema20"].to_numpy(),
        "h4_e50": h4_al["ema50"].to_numpy(),
        "h4_adx": h4_al["adx14"].to_numpy(),
    }


def run_agil_gold(
    arr: dict, split_idx: int,
    patterns: set[str],
    allow_long: bool, allow_short: bool,
    h4_mode: str = "non_contra",  # "non_contra", "aligned", "adx20_aligned"
    add_sweep: bool = False,
    spread_mult: float = 1.0,
) -> list[Trade]:
    n = len(arr["c"])
    trades: list[Trade] = []
    busy_until = -1
    for i in range(250, n - 2):
        if i <= busy_until:
            continue
        hr = arr["hours"][i]
        if hr in (21, 22):  # GOLD_ROLLOVER_HORAS_UTC
            continue
        atr_m15 = arr["atr_m15"][i]
        atr_h1 = arr["h1_atr"][i]
        h1_e20, h1_e50 = arr["h1_e20"][i], arr["h1_e50"][i]
        h4_e20, h4_e50, h4_adx = arr["h4_e20"][i], arr["h4_e50"][i], arr["h4_adx"][i]
        if not (np.isfinite(atr_m15) and atr_m15 > 0 and np.isfinite(atr_h1) and atr_h1 > 0 and np.isfinite(h1_e20) and np.isfinite(h4_e20)):
            continue
        sp = arr["sp"][i]
        if sp / atr_m15 > 0.30:  # GOLD_MAX_SPREAD_ATR_M15
            continue

        diff_h1 = h1_e20 - h1_e50
        bias_h1 = 1 if diff_h1 > 0 else (-1 if diff_h1 < 0 else 0)
        tend_clara = abs(diff_h1) >= 0.20 * atr_h1
        h1_plano = abs(diff_h1) <= 0.20 * atr_h1
        tend_h4 = 1 if h4_e20 > h4_e50 else (-1 if h4_e20 < h4_e50 else 0)

        o, h, l, c = arr["o"][i], arr["h"][i], arr["l"][i], arr["c"][i]
        prev_c = arr["c"][i - 1]
        e8, e8_prev = arr["ema8"][i], arr["ema8"][i - 1]
        e20, e20_prev = arr["ema20"][i], arr["ema20"][i - 1]
        cuerpo = abs(c - o)
        rango = max(h - l, 1e-9)

        bias_m15 = 1 if (e8 > e20 and c > e20) else (-1 if (e8 < e20 and c < e20) else 0)
        tend_m15_alc = bias_m15 > 0 and (e8 - e20) >= 0.12 * atr_m15
        tend_m15_baj = bias_m15 < 0 and (e20 - e8) >= 0.12 * atr_m15
        cierre_alc = (h - c) <= 0.35 * rango
        cierre_baj = (c - l) <= 0.35 * rango

        lado, patron = 0, ""
        # 1. RUPTURA_M15
        if "RUPTURA" in patterns and not (0 <= hr <= 6):
            if c > arr["don10_hi"][i] and c > o and cuerpo >= 0.30 * atr_m15 and cierre_alc and (bias_h1 >= 0 or h1_plano or bias_m15 > 0):
                lado, patron = 1, "RUPTURA"
            elif c < arr["don10_lo"][i] and c < o and cuerpo >= 0.30 * atr_m15 and cierre_baj and (bias_h1 <= 0 or h1_plano or bias_m15 < 0):
                lado, patron = -1, "RUPTURA"
        # 2. PULLBACK_M15
        if lado == 0 and "PULLBACK" in patterns:
            if (((tend_clara and bias_h1 > 0) or tend_m15_alc)
                and l <= e20 + 0.35 * atr_m15 and c > e20 and c > o and cuerpo >= 0.20 * atr_m15 and cierre_alc):
                lado, patron = 1, "PULLBACK"
            elif (((tend_clara and bias_h1 < 0) or tend_m15_baj)
                  and h >= e20 - 0.35 * atr_m15 and c < e20 and c < o and cuerpo >= 0.20 * atr_m15 and cierre_baj):
                lado, patron = -1, "PULLBACK"
        # 3. GIRO_M15
        if lado == 0 and "GIRO" in patterns:
            if (c > o and cuerpo >= 0.35 * atr_m15 and cierre_alc and c > e8 and c > e20
                and ((e8_prev <= e20_prev and e8 > e20) or (prev_c <= e20_prev and c > e20))):
                lado, patron = 1, "GIRO"
            elif (c < o and cuerpo >= 0.35 * atr_m15 and cierre_baj and c < e8 and c < e20
                  and ((e8_prev >= e20_prev and e8 < e20) or (prev_c >= e20_prev and c < e20))):
                lado, patron = -1, "GIRO"
        # 4. Optional liquidity-sweep pullback (sweeps 8-bar M15 swing and rejects back with H1 trend)
        if lado == 0 and add_sweep:
            wick_lo = min(o, c) - l
            wick_hi = h - max(o, c)
            if (bias_h1 > 0 and l < arr["sw8_lo"][i] and c > arr["sw8_lo"][i]
                and c > o and wick_lo >= 0.35 * rango and cierre_alc):
                lado, patron = 1, "SWEEP"
            elif (bias_h1 < 0 and h > arr["sw8_hi"][i] and c < arr["sw8_hi"][i]
                  and c < o and wick_hi >= 0.35 * rango and cierre_baj):
                lado, patron = -1, "SWEEP"

        if lado == 0:
            continue
        if lado == 1 and not allow_long:
            continue
        if lado == -1 and not allow_short:
            continue

        # Anti-climax & anti-exhaustion
        if (rango / atr_m15) > 2.20:
            continue
        if (lado * (prev_c - e20_prev) / atr_m15) > 2.60:
            continue
        # Entry at open[i+1], check anti-tarde / ext_actual
        px_open = arr["o"][i + 1]
        avance = lado * (px_open - c) / atr_m15
        if avance > 0.75 or avance < -0.90:
            continue
        if (lado * (px_open - e20) / atr_m15) > 2.10:
            continue

        # PERFIL_H1_SIMBOLOS alignment
        if bias_h1 != lado:
            continue
        if h4_mode == "non_contra":
            if tend_h4 == -lado:
                continue
        elif h4_mode == "aligned":
            if tend_h4 != lado:
                continue
        elif h4_mode == "adx20_aligned":
            if not (tend_h4 == lado and h4_adx >= 20.0):
                continue

        sl_dist = max(1.50 * atr_h1, 5.0 * sp)
        # Max hold 168h = 672 M15 bars (runner profile has no 2h timestop)
        exit_j, r_net = sim_trade_h1(
            arr["o"], arr["h"], arr["l"], arr["c"], arr["sp"],
            i, lado, sl_dist, tp_r=12.0,
            be_r=2.00, be_buf_r=0.15, trail_dist=5.0 * atr_h1, max_hold=672,
            spread_mult=spread_mult,
        )
        trades.append(Trade(i + 1, exit_j, lado, r_net, (i + 1) >= split_idx))
        busy_until = exit_j
    return trades


def eval_pair(fn, split_idx: int) -> dict:
    t10 = fn(1.0)
    t15 = fn(1.5)
    s10 = summarize_trades(t10, split_idx)
    s15 = summarize_trades(t15, split_idx)
    return {"s10": s10, "s15": s15}


def fmt_row(name: str, res: dict) -> str:
    a = res["s10"]["all"]
    i = res["s10"]["is"]
    o = res["s10"]["oos"]
    o15 = res["s15"]["oos"]
    i15 = res["s15"]["is"]
    return (
        f"{name:<34} | n={a['n']:>4} (IS {i['n']:>3}/OOS {o['n']:>3}) | WR={a['wr']:>4.1f}% | "
        f"PF IS={i['pf']:>5.3f} OOS={o['pf']:>5.3f} | R={a['r']:>+7.2f} (IS {i['r']:>+6.1f}/OOS {o['r']:>+6.1f}) | "
        f"DD={a['dd']:>5.1f} | >=4R:{a['g4']:>3} >=6R:{a['g6']:>3} | "
        f"1.5x PF IS={i15['pf']:>5.3f} OOS={o15['pf']:>5.3f} R_OOS={o15['r']:>+6.1f}"
    )


def main():
    results = {}

    # ---------------- H1 10-YEAR DATASET ----------------
    df_h1 = load_csv(DATA / "gold_h1_multi.csv")
    split_h1 = int(len(df_h1) * 0.60)
    arr_h1 = prepare_h1(df_h1)
    print(f"=== H1 GOLD ({len(df_h1)} bars: {df_h1.index[0]} -> {df_h1.index[-1]}, IS/OOS split @ {df_h1.index[split_h1]}) ===")

    h1_specs = [
        # Baseline (LONG only)
        ("BASE_DON_LONG", lambda sm: run_don(arr_h1, split_h1, True, False, "none", sm)),
        ("BASE_MOM_LONG", lambda sm: run_mom(arr_h1, split_h1, True, False, "none", sm)),
        ("BASE_ORB_LONG", lambda sm: run_orb(arr_h1, split_h1, True, False, "none", sm)),
        # SHORT-only diagnostics
        ("DON_SHORT_UNRESTR", lambda sm: run_don(arr_h1, split_h1, False, True, "none", sm)),
        ("DON_SHORT_H4_ADX20", lambda sm: run_don(arr_h1, split_h1, False, True, "h4_adx20", sm)),
        ("DON_SHORT_D1_ADX20", lambda sm: run_don(arr_h1, split_h1, False, True, "d1_adx20", sm)),
        ("MOM_SHORT_UNRESTR", lambda sm: run_mom(arr_h1, split_h1, False, True, "none", sm)),
        ("MOM_SHORT_H4_ADX20", lambda sm: run_mom(arr_h1, split_h1, False, True, "h4_adx20", sm)),
        ("MOM_SHORT_H4_ADX25", lambda sm: run_mom(arr_h1, split_h1, False, True, "h4_adx25", sm)),
        ("MOM_SHORT_D1_ADX20", lambda sm: run_mom(arr_h1, split_h1, False, True, "d1_adx20", sm)),
        ("MOM_SHORT_H4_D1_ADX20", lambda sm: run_mom(arr_h1, split_h1, False, True, "h4_d1_adx20", sm)),
        ("MOM_SHORT_D1_BELOW200", lambda sm: run_mom(arr_h1, split_h1, False, True, "d1_below_ema200", sm)),
        ("ORB_SHORT_UNRESTR", lambda sm: run_orb(arr_h1, split_h1, False, True, "none", sm)),
        ("ORB_SHORT_H4_ADX20", lambda sm: run_orb(arr_h1, split_h1, False, True, "h4_adx20", sm)),
        ("ORB_SHORT_D1_ADX20", lambda sm: run_orb(arr_h1, split_h1, False, True, "d1_adx20", sm)),
        ("ORB_SHORT_H4_D1_ADX20", lambda sm: run_orb(arr_h1, split_h1, False, True, "h4_d1_adx20", sm)),
        # BUY+SELL combined
        ("DON_BIDIR_UNRESTR", lambda sm: run_don(arr_h1, split_h1, True, True, "none", sm)),
        ("MOM_BIDIR_UNRESTR", lambda sm: run_mom(arr_h1, split_h1, True, True, "none", sm)),
        ("MOM_BIDIR_H4_ADX20", lambda sm: run_mom(arr_h1, split_h1, True, True, "h4_adx20", sm)),
        ("MOM_BIDIR_D1_ADX20", lambda sm: run_mom(arr_h1, split_h1, True, True, "d1_adx20", sm)),
        ("ORB_BIDIR_UNRESTR", lambda sm: run_orb(arr_h1, split_h1, True, True, "none", sm)),
        ("ORB_BIDIR_H4_ADX20", lambda sm: run_orb(arr_h1, split_h1, True, True, "h4_adx20", sm)),
    ]
    results["h1_10y"] = {}
    for name, fn in h1_specs:
        r = eval_pair(fn, split_h1)
        results["h1_10y"][name] = r
        print(fmt_row(name, r))

    # ---------------- M15 2024-2026 DATASET ----------------
    df_m15 = load_csv(DATA / "gold_m15.csv")
    split_m15 = int(len(df_m15) * 0.60)
    arr_m15 = prepare_m15(df_m15)
    print(f"\n=== M15 GOLD ({len(df_m15)} bars: {df_m15.index[0]} -> {df_m15.index[-1]}, IS/OOS split @ {df_m15.index[split_m15]}) ===")

    m15_specs = [
        ("AGIL_ALL_BIDIR", lambda sm: run_agil_gold(arr_m15, split_m15, {"RUPTURA", "PULLBACK", "GIRO"}, True, True, "non_contra", False, sm)),
        ("AGIL_ALL_LONG", lambda sm: run_agil_gold(arr_m15, split_m15, {"RUPTURA", "PULLBACK", "GIRO"}, True, False, "non_contra", False, sm)),
        ("AGIL_ALL_SHORT", lambda sm: run_agil_gold(arr_m15, split_m15, {"RUPTURA", "PULLBACK", "GIRO"}, False, True, "non_contra", False, sm)),
        ("AGIL_PB_ONLY_BIDIR", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, True, True, "non_contra", False, sm)),
        ("AGIL_PB_ONLY_LONG", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, True, False, "non_contra", False, sm)),
        ("AGIL_PB_ONLY_SHORT", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, False, True, "non_contra", False, sm)),
        ("AGIL_PB_GIRO_BIDIR", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK", "GIRO"}, True, True, "non_contra", False, sm)),
        ("AGIL_PB_GIRO_SHORT", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK", "GIRO"}, False, True, "non_contra", False, sm)),
        ("AGIL_PB_H4_ALIGN_BIDIR", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, True, True, "aligned", False, sm)),
        ("AGIL_PB_H4_ALIGN_SHORT", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, False, True, "aligned", False, sm)),
        ("AGIL_PB_H4_ADX20_BIDIR", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, True, True, "adx20_aligned", False, sm)),
        ("AGIL_PB_H4_ADX20_SHORT", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, False, True, "adx20_aligned", False, sm)),
        ("AGIL_PB_SWEEP_BIDIR", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, True, True, "non_contra", True, sm)),
        ("AGIL_PB_SWEEP_SHORT", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, False, True, "non_contra", True, sm)),
        ("AGIL_PB_SWEEP_H4ADX20_BIDIR", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, True, True, "adx20_aligned", True, sm)),
        ("AGIL_PB_SWEEP_H4ADX20_SHORT", lambda sm: run_agil_gold(arr_m15, split_m15, {"PULLBACK"}, False, True, "adx20_aligned", True, sm)),
    ]
    results["m15_2y"] = {}
    for name, fn in m15_specs:
        r = eval_pair(fn, split_m15)
        results["m15_2y"][name] = r
        print(fmt_row(name, r))

    OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved: {OUT_JSON}")


if __name__ == "__main__":
    main()
