#!/usr/bin/env python3
"""
Backtest SWEEP_M15 (Liquidity Sweep + HTF-aligned Rejection) Blueprint
Modeled on Shaken's manual GOLD SELL #658546829 (+14.02 pts, +1.40R, +$280.40)
Evaluated across GOLD, US100Cash, BTCUSD, ETHUSD (2024-2026 M15 + H1, IS 60% / OOS 40%, 1.0x & 1.5x spread stress)
and compared alongside mesa_trading_btc's current AGIL PULLBACK_M15.
"""
import os
import json
import math
import time
import numpy as np
import pandas as pd

REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
OUT_DIR = os.path.join(REPO, "research", "sweep_golazo_lab")
os.makedirs(OUT_DIR, exist_ok=True)

# Instrument definitions (M15 + H1 CSVs, spread point scale, and fallback median spread in price units)
INSTRUMENTS = {
    "GOLD": {
        "m15": os.path.join(REPO, "data", "gold_m15.csv"),
        "h1": os.path.join(REPO, "data", "gold_h1_multi.csv"),
        "point": 0.01,
        "spread_floor": 0.35,
        "spread_cap": 1.20,
        "block_hours_utc": {21, 22},  # GOLD rollover
    },
    "US100Cash": {
        "m15": os.path.join(REPO, "data", "us100cash_m15.csv"),
        "h1": os.path.join(REPO, "data", "us100cash_h1_multi.csv"),
        "point": 0.01,
        "spread_floor": 2.0,
        "spread_cap": 15.0,
        "block_hours_utc": {3, 4, 5, 6, 7},  # Asian illiquid block from estrategia_agil.py
    },
    "BTCUSD": {
        "m15": os.path.join(REPO, "data", "btcusd_m15_largo.csv"),
        "h1": os.path.join(REPO, "data", "btcusd_h1_multi.csv"),
        "point": 0.01,
        "spread_floor": 25.0,
        "spread_cap": 80.0,
        "block_hours_utc": set(),
    },
    "ETHUSD": {
        "m15": os.path.join(REPO, "research", "cripto_lab", "ethusd_m15_binance_xmspread.csv"),
        "h1": os.path.join(REPO, "data", "ethusd_h1_multi.csv"),
        "point": 0.01,
        "spread_floor": 2.0,
        "spread_cap": 6.0,
        "block_hours_utc": set(),
    },
}


def ema_np(arr: np.ndarray, n: int) -> np.ndarray:
    out = np.empty_like(arr, dtype=np.float64)
    alpha = 2.0 / (n + 1.0)
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = alpha * arr[i] + (1.0 - alpha) * out[i - 1]
    return out


def atr_np(h: np.ndarray, l: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    tr = np.empty_like(c, dtype=np.float64)
    tr[0] = h[0] - l[0]
    prev_c = c[:-1]
    tr[1:] = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - prev_c), np.abs(l[1:] - prev_c)))
    out = np.full_like(c, np.nan, dtype=np.float64)
    if len(c) >= n:
        out[n - 1] = np.mean(tr[:n])
        for i in range(n, len(c)):
            out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return out


def load_instrument(sym: str, cfg: dict) -> dict:
    m15 = pd.read_csv(cfg["m15"])
    m15["time"] = pd.to_datetime(m15["time"])
    m15 = m15.sort_values("time").drop_duplicates("time").reset_index(drop=True)

    h1 = pd.read_csv(cfg["h1"])
    h1["time"] = pd.to_datetime(h1["time"])
    h1 = h1.sort_values("time").drop_duplicates("time").reset_index(drop=True)

    # Strictly causal H1 indicators: shift H1 by 1 bar so M15 bar i only sees the LAST CLOSED H1 bar!
    hc = h1["close"].values.astype(np.float64)
    hh = h1["high"].values.astype(np.float64)
    hl = h1["low"].values.astype(np.float64)
    h1["ema20_h1"] = ema_np(hc, 20)
    h1["ema50_h1"] = ema_np(hc, 50)
    h1["atr14_h1"] = atr_np(hh, hl, hc, 14)
    # Shift H1 features by 1 so at H1 bar open time T, we only know H1 bar [T-1h, T)
    h1_feat = h1[["time", "ema20_h1", "ema50_h1", "atr14_h1"]].copy()
    h1_feat[["ema20_h1", "ema50_h1", "atr14_h1"]] = h1_feat[["ema20_h1", "ema50_h1", "atr14_h1"]].shift(1)

    merged = pd.merge_asof(
        m15,
        h1_feat,
        on="time",
        direction="backward",
    )

    O = merged["open"].values.astype(np.float64)
    H = merged["high"].values.astype(np.float64)
    L = merged["low"].values.astype(np.float64)
    C = merged["close"].values.astype(np.float64)

    # Normalize spread column to price units (check if already in price units vs points)
    sp_raw = merged["spread"].values.astype(np.float64) if "spread" in merged.columns else np.full(len(C), cfg["spread_floor"])
    med_raw = float(np.nanmedian(sp_raw))
    # If median raw spread * point is within reasonable range of floor..cap, it's in points; else already in price units
    if med_raw * cfg["point"] >= cfg["spread_floor"] * 0.25 and med_raw > cfg["spread_cap"]:
        sp_px = sp_raw * cfg["point"]
    elif med_raw <= cfg["spread_cap"] * 2.0 and med_raw >= cfg["spread_floor"] * 0.25:
        sp_px = sp_raw.copy()
    else:
        sp_px = sp_raw * cfg["point"]
    sp_px = np.clip(np.where(np.isfinite(sp_px), sp_px, cfg["spread_floor"]), cfg["spread_floor"], cfg["spread_cap"] * 2.0)

    atr14 = atr_np(H, L, C, 14)
    ema8 = ema_np(C, 8)
    ema20 = ema_np(C, 20)
    hours = merged["time"].dt.hour.values
    times = merged["time"].values

    # Precompute rolling swing high/low excluding current bar i
    sH = pd.Series(H)
    sL = pd.Series(L)
    sw_hi = {n: sH.shift(1).rolling(n).max().values for n in (12, 20)}
    sw_lo = {n: sL.shift(1).rolling(n).min().values for n in (12, 20)}

    n = len(C)
    split = int(n * 0.60)
    days_is = max((merged["time"].iloc[split - 1] - merged["time"].iloc[0]).total_seconds() / 86400.0, 1.0)
    days_oos = max((merged["time"].iloc[-1] - merged["time"].iloc[split]).total_seconds() / 86400.0, 1.0)

    return {
        "sym": sym,
        "n": n,
        "split": split,
        "t_start": str(merged["time"].iloc[0]),
        "t_split": str(merged["time"].iloc[split]),
        "t_end": str(merged["time"].iloc[-1]),
        "months_is": days_is / 30.4375,
        "months_oos": days_oos / 30.4375,
        "med_spread": float(np.median(sp_px)),
        "O": O, "H": H, "L": L, "C": C,
        "SP": sp_px,
        "ATR": atr14,
        "EMA8": ema8,
        "EMA20": ema20,
        "EMA20_H1": merged["ema20_h1"].values.astype(np.float64),
        "EMA50_H1": merged["ema50_h1"].values.astype(np.float64),
        "ATR_H1": merged["atr14_h1"].values.astype(np.float64),
        "HOURS": hours,
        "TIMES": times,
        "SW_HI": sw_hi,
        "SW_LO": sw_lo,
        "block_hours": cfg["block_hours_utc"],
        "spread_cap": cfg["spread_cap"],
    }


def simulate_trades(data: dict, signals: list, exit_profile: str, spread_mult: float = 1.0, max_bars: int = 192) -> list:
    """
    Strictly anti-lookahead bar-by-bar trade simulator (1 position at a time).
    signals: list of (bar_i, side [+1/-1], sl_price)
    Entry at bar_i + 1 Open with full spread cost.
    Conservative intrabar ordering: SL checked BEFORE TP on the same bar.
    """
    O, H, L, C, SP, ATR = data["O"], data["H"], data["L"], data["C"], data["SP"], data["ATR"]
    n = data["n"]
    trades = []
    busy_until = -1

    for sig_i, side, sl_raw in signals:
        entry_i = sig_i + 1
        if entry_i <= busy_until or entry_i >= n - 2:
            continue
        sp = SP[entry_i] * spread_mult
        if side == 1:
            entry = O[entry_i] + sp
            sl = sl_raw
            risk = entry - sl
        else:
            entry = O[entry_i]  # Bid entry; Ask exit adds sp
            sl = sl_raw
            risk = sl - entry

        if not np.isfinite(risk) or risk <= max(sp * 1.5, 1e-9):
            continue

        # Exit simulation
        r_realized = 0.0
        rem_w = 1.0
        cur_sl = sl
        be_done = False
        partial_done = False
        best_px = entry
        exit_i = min(entry_i + max_bars, n - 1)
        mfe_r = 0.0

        # Determine fixed TP if applicable
        fix_tp_r = None
        if exit_profile == "FIX_2R":
            fix_tp_r = 2.0
        elif exit_profile == "FIX_3R":
            fix_tp_r = 3.0
        elif exit_profile == "FIX_4R":
            fix_tp_r = 4.0

        tp_px = (entry + side * fix_tp_r * risk) if fix_tp_r is not None else None

        closed = False
        for j in range(entry_i, exit_i + 1):
            sp_j = SP[j] * spread_mult
            # Bid/Ask bar extremes for exit
            if side == 1:
                # BUY exits on Bid (H[j], L[j], C[j])
                bar_adverse = L[j]
                bar_favor = H[j]
                bar_close = C[j]
                cur_mfe = (bar_favor - entry) / risk
            else:
                # SELL exits on Ask (H[j]+sp_j, L[j]+sp_j, C[j]+sp_j)
                bar_adverse = H[j] + sp_j
                bar_favor = L[j] + sp_j
                bar_close = C[j] + sp_j
                cur_mfe = (entry - bar_favor) / risk

            if cur_mfe > mfe_r:
                mfe_r = cur_mfe

            # 1. Conservative SL check FIRST
            hit_sl = (bar_adverse <= cur_sl) if side == 1 else (bar_adverse >= cur_sl)
            if hit_sl:
                r_leg = ((cur_sl - entry) / risk) if side == 1 else ((entry - cur_sl) / risk)
                r_realized += rem_w * r_leg
                exit_i = j
                closed = True
                break

            # 2. Fixed TP check
            if tp_px is not None:
                hit_tp = (bar_favor >= tp_px) if side == 1 else (bar_favor <= tp_px)
                if hit_tp:
                    r_realized += rem_w * fix_tp_r
                    exit_i = j
                    closed = True
                    break

            # 3. Partial + Trailing management (evaluated at bar close for next bar)
            if exit_profile == "PARTIAL_TRAIL":
                if not partial_done and cur_mfe >= 1.5:
                    # Take 40% at +1.5R, move SL to +0.05R BE
                    r_realized += 0.40 * 1.5
                    rem_w = 0.60
                    partial_done = True
                    be_done = True
                    be_sl = entry + side * 0.05 * risk
                    cur_sl = max(cur_sl, be_sl) if side == 1 else min(cur_sl, be_sl)
                if partial_done and np.isfinite(ATR[j]):
                    if side == 1:
                        best_px = max(best_px, bar_favor)
                        tr_sl = best_px - 2.0 * ATR[j]
                        if tr_sl > cur_sl:
                            cur_sl = tr_sl
                    else:
                        best_px = min(best_px, bar_favor)
                        tr_sl = best_px + 2.0 * ATR[j]
                        if tr_sl < cur_sl:
                            cur_sl = tr_sl

            elif exit_profile == "RUNNER_ATR":
                if not be_done and cur_mfe >= 1.5:
                    be_done = True
                    be_sl = entry + side * 0.05 * risk
                    cur_sl = max(cur_sl, be_sl) if side == 1 else min(cur_sl, be_sl)
                if be_done and np.isfinite(ATR[j]):
                    if side == 1:
                        best_px = max(best_px, bar_favor)
                        tr_sl = best_px - 2.5 * ATR[j]
                        if tr_sl > cur_sl:
                            cur_sl = tr_sl
                    else:
                        best_px = min(best_px, bar_favor)
                        tr_sl = best_px + 2.5 * ATR[j]
                        if tr_sl < cur_sl:
                            cur_sl = tr_sl

        if not closed:
            sp_end = SP[exit_i] * spread_mult
            end_px = C[exit_i] if side == 1 else (C[exit_i] + sp_end)
            r_leg = ((end_px - entry) / risk) if side == 1 else ((entry - end_px) / risk)
            r_realized += rem_w * r_leg

        busy_until = exit_i
        trades.append({
            "sig_i": sig_i,
            "entry_i": entry_i,
            "exit_i": exit_i,
            "side": side,
            "r": float(r_realized),
            "mfe_r": float(mfe_r),
        })
    return trades


def summarize(trades: list, split: int, months_is: float, months_oos: float) -> dict:
    def stats(tr, months):
        n = len(tr)
        if n == 0:
            return {
                "n": 0, "tpm": 0.0, "wr": 0.0, "pf": 0.0, "tot_r": 0.0,
                "maxdd": 0.0, "avg_w": 0.0, "avg_l": 0.0,
                "g2": 0, "g4": 0, "g6": 0, "buy_r": 0.0, "sell_r": 0.0,
            }
        rs = np.array([t["r"] for t in tr], dtype=np.float64)
        wins = rs[rs > 0]
        losses = rs[rs <= 0]
        gp = float(np.sum(wins))
        gl = float(-np.sum(losses))
        pf = (gp / gl) if gl > 1e-9 else (99.0 if gp > 0 else 0.0)
        eq = np.cumsum(rs)
        peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
        dd = peak - eq
        maxdd = float(np.max(dd)) if len(dd) else 0.0
        buy_r = float(sum(t["r"] for t in tr if t["side"] == 1))
        sell_r = float(sum(t["r"] for t in tr if t["side"] == -1))
        return {
            "n": n,
            "tpm": round(n / max(months, 0.1), 1),
            "wr": round(100.0 * len(wins) / n, 1),
            "pf": round(pf, 3),
            "tot_r": round(float(np.sum(rs)), 2),
            "maxdd": round(maxdd, 2),
            "avg_w": round(float(np.mean(wins)) if len(wins) else 0.0, 2),
            "avg_l": round(float(np.mean(losses)) if len(losses) else 0.0, 2),
            "g2": int(np.sum(rs >= 2.0)),
            "g4": int(np.sum(rs >= 4.0)),
            "g6": int(np.sum(rs >= 6.0)),
            "buy_r": round(buy_r, 2),
            "sell_r": round(sell_r, 2),
        }

    tr_is = [t for t in trades if t["entry_i"] < split]
    tr_oos = [t for t in trades if t["entry_i"] >= split]
    return {"is": stats(tr_is, months_is), "oos": stats(tr_oos, months_oos)}


def generate_sweep_signals(
    data: dict,
    lookback: int = 12,
    min_sw_atr: float = 0.05,
    max_sw_atr: float = 1.25,
    rej_mode: str = "CLOSE_INSIDE",
    bias_mode: str = "H1_ONLY",
    sl_buf_atr: float = 0.20,
) -> list:
    """
    Generate strictly causal SWEEP_M15 signals on closed bar i.
    - SELL: H1 bearish (+ optional M15 aligned), bar i sweeps above prior N-bar swing high by [min_sw, max_sw]*ATR,
            and rejects (closes back inside or strong upper wick). SL = H[i] + sl_buf_atr * ATR[i].
    - BUY:  symmetric.
    """
    O, H, L, C, SP = data["O"], data["H"], data["L"], data["C"], data["SP"]
    ATR, EMA8, EMA20 = data["ATR"], data["EMA8"], data["EMA20"]
    E20H, E50H, ATRH = data["EMA20_H1"], data["EMA50_H1"], data["ATR_H1"]
    HOURS, blk = data["HOURS"], data["block_hours"]
    SW_HI, SW_LO = data["SW_HI"][lookback], data["SW_LO"][lookback]
    sym = data["sym"]

    sigs = []
    start = max(60, lookback + 5)
    for i in range(start, data["n"] - 2):
        if HOURS[i] in blk:
            continue
        atr = ATR[i]
        atrh = ATRH[i]
        if not (np.isfinite(atr) and atr > 0 and np.isfinite(atrh) and atrh > 0):
            continue
        if sym == "GOLD" and (SP[i] / atr) > 0.30:
            continue
        if SP[i] > data["spread_cap"]:
            continue

        # HTF Bias (strictly causal previous closed H1 bar)
        diff_h1 = E20H[i] - E50H[i]
        if not np.isfinite(diff_h1):
            continue
        h1_bull = diff_h1 >= 0.15 * atrh
        h1_bear = diff_h1 <= -0.15 * atrh

        if bias_mode == "H1_M15":
            m15_bull = EMA8[i] > EMA20[i]
            m15_bear = EMA8[i] < EMA20[i]
            allow_buy = h1_bull and m15_bull
            allow_sell = h1_bear and m15_bear
        else:
            allow_buy = h1_bull
            allow_sell = h1_bear

        if not (allow_buy or allow_sell):
            continue

        o, h, l, c = O[i], H[i], L[i], C[i]
        rng = max(h - l, 1e-9)
        swh, swl = SW_HI[i], SW_LO[i]
        if not (np.isfinite(swh) and np.isfinite(swl)):
            continue

        # SELL sweep check (like #658546829)
        if allow_sell:
            sw_dist = h - swh
            if min_sw_atr * atr <= sw_dist <= max_sw_atr * atr:
                upper_wick = h - max(o, c)
                if rej_mode == "CLOSE_INSIDE":
                    ok_rej = (c < swh) and ((c < o) or (upper_wick >= 0.35 * rng))
                else:  # WICK_REJ
                    ok_rej = (c <= swh + 0.20 * atr) and (upper_wick >= 0.40 * rng) and ((h - c) >= 0.50 * rng)
                if ok_rej:
                    sl = h + max(sl_buf_atr * atr, 0.0)
                    # Ensure minimum SL distance >= 0.50 ATR from close
                    if (sl - c) < 0.50 * atr:
                        sl = c + 0.50 * atr
                    sigs.append((i, -1, sl))
                    continue

        # BUY sweep check (symmetric)
        if allow_buy:
            sw_dist = swl - l
            if min_sw_atr * atr <= sw_dist <= max_sw_atr * atr:
                lower_wick = min(o, c) - l
                if rej_mode == "CLOSE_INSIDE":
                    ok_rej = (c > swl) and ((c > o) or (lower_wick >= 0.35 * rng))
                else:
                    ok_rej = (c >= swl - 0.20 * atr) and (lower_wick >= 0.40 * rng) and ((c - l) >= 0.50 * rng)
                if ok_rej:
                    sl = l - max(sl_buf_atr * atr, 0.0)
                    if (c - sl) < 0.50 * atr:
                        sl = c - 0.50 * atr
                    sigs.append((i, 1, sl))
    return sigs


def generate_pullback_m15_signals(data: dict) -> list:
    """Replicate mesa/estrategia_agil.py PULLBACK_M15 (strictly causal)."""
    O, H, L, C, SP = data["O"], data["H"], data["L"], data["C"], data["SP"]
    ATR, EMA8, EMA20 = data["ATR"], data["EMA8"], data["EMA20"]
    E20H, E50H, ATRH = data["EMA20_H1"], data["EMA50_H1"], data["ATR_H1"]
    HOURS, blk = data["HOURS"], data["block_hours"]
    sym = data["sym"]

    sigs = []
    for i in range(60, data["n"] - 2):
        if HOURS[i] in blk:
            continue
        atr = ATR[i]
        atrh = ATRH[i]
        if not (np.isfinite(atr) and atr > 0 and np.isfinite(atrh) and atrh > 0):
            continue
        if sym == "GOLD" and (SP[i] / atr) > 0.30:
            continue
        if SP[i] > data["spread_cap"]:
            continue

        diff_h1 = E20H[i] - E50H[i]
        bias_h1 = 1 if diff_h1 > 0 else (-1 if diff_h1 < 0 else 0)
        tend_clara = abs(diff_h1) >= 0.20 * atrh

        o, h, l, c = O[i], H[i], L[i], C[i]
        cuerpo = abs(c - o)
        rango = max(h - l, 1e-9)

        bias_m15 = 1 if (EMA8[i] > EMA20[i] and c > EMA20[i]) else (-1 if (EMA8[i] < EMA20[i] and c < EMA20[i]) else 0)
        tend_m15_alc = bias_m15 > 0 and (EMA8[i] - EMA20[i]) >= 0.12 * atr
        tend_m15_baj = bias_m15 < 0 and (EMA20[i] - EMA8[i]) >= 0.12 * atr
        cierre_alc = (h - c) <= 0.35 * rango
        cierre_baj = (c - l) <= 0.35 * rango

        if ((tend_clara and bias_h1 > 0) or tend_m15_alc) and l <= EMA20[i] + 0.35 * atr and c > EMA20[i] and c > o and cuerpo >= 0.20 * atr and cierre_alc:
            sl_dist = max(1.5 * atr, c - l + 0.20 * atr)
            sigs.append((i, 1, c - sl_dist))
        elif ((tend_clara and bias_h1 < 0) or tend_m15_baj) and h >= EMA20[i] - 0.35 * atr and c < EMA20[i] and c < o and cuerpo >= 0.20 * atr and cierre_baj:
            sl_dist = max(1.5 * atr, h - c + 0.20 * atr)
            sigs.append((i, -1, c + sl_dist))
    return sigs


def combine_portfolio(tr_a: list, tr_b: list, split: int, months_is: float, months_oos: float) -> dict:
    """Combine two independent strategy trade lists sorted by exit bar (checking overlap)."""
    # Count exact entry overlap (within 4 bars)
    idx_a = set(t["entry_i"] // 4 for t in tr_a)
    overlap = sum(1 for t in tr_b if (t["entry_i"] // 4) in idx_a)
    comb = sorted(tr_a + tr_b, key=lambda x: x["entry_i"])
    res = summarize(comb, split, months_is, months_oos)
    res["overlap_pct"] = round(100.0 * overlap / max(len(tr_b), 1), 1)
    return res


def main():
    t0 = time.time()
    all_results = {}

    variants = [
        # (name, lookback, rej_mode, bias_mode, sl_buf)
        ("SW12_CLOSE_H1",      12, "CLOSE_INSIDE", "H1_ONLY", 0.20),
        ("SW12_CLOSE_H1M15",   12, "CLOSE_INSIDE", "H1_M15",  0.20),
        ("SW12_WICK_H1",       12, "WICK_REJ",     "H1_ONLY", 0.20),
        ("SW20_CLOSE_H1",      20, "CLOSE_INSIDE", "H1_ONLY", 0.20),
        ("SW20_CLOSE_H1M15",   20, "CLOSE_INSIDE", "H1_M15",  0.20),
        ("SW20_WICK_H1",       20, "WICK_REJ",     "H1_ONLY", 0.20),
    ]
    exits = ["FIX_2R", "FIX_3R", "FIX_4R", "PARTIAL_TRAIL", "RUNNER_ATR"]

    for sym, cfg in INSTRUMENTS.items():
        data = load_instrument(sym, cfg)
        print(f"\n==================== {sym} ====================")
        print(f"  Bars={data['n']} | IS: {data['t_start']} -> {data['t_split']} ({data['months_is']:.1f}m) | OOS: -> {data['t_end']} ({data['months_oos']:.1f}m) | med_spread={data['med_spread']:.2f}")

        # Baseline: current AGIL PULLBACK_M15 with PARTIAL_TRAIL and RUNNER_ATR
        pb_sigs = generate_pullback_m15_signals(data)
        pb_tr = simulate_trades(data, pb_sigs, "PARTIAL_TRAIL", spread_mult=1.0)
        pb_tr_15 = simulate_trades(data, pb_sigs, "PARTIAL_TRAIL", spread_mult=1.5)
        pb_sum = summarize(pb_tr, data["split"], data["months_is"], data["months_oos"])
        pb_sum_15 = summarize(pb_tr_15, data["split"], data["months_is"], data["months_oos"])
        print(f"  [BASELINE PULLBACK_M15 PARTIAL_TRAIL] IS: n={pb_sum['is']['n']} ({pb_sum['is']['tpm']}/m) WR={pb_sum['is']['wr']}% PF={pb_sum['is']['pf']} R={pb_sum['is']['tot_r']:+.1f} DD={pb_sum['is']['maxdd']:.1f}R | OOS: n={pb_sum['oos']['n']} ({pb_sum['oos']['tpm']}/m) WR={pb_sum['oos']['wr']}% PF={pb_sum['oos']['pf']} (1.5x={pb_sum_15['oos']['pf']}) R={pb_sum['oos']['tot_r']:+.1f} DD={pb_sum['oos']['maxdd']:.1f}R | >=2R:{pb_sum['oos']['g2']} >=4R:{pb_sum['oos']['g4']} >=6R:{pb_sum['oos']['g6']}")

        # Scan SWEEP_M15 grid
        grid_res = []
        best_item = None
        best_trades = None

        for vname, lb, rmode, bmode, sbuf in variants:
            sigs = generate_sweep_signals(data, lookback=lb, rej_mode=rmode, bias_mode=bmode, sl_buf_atr=sbuf)
            for ex in exits:
                tr10 = simulate_trades(data, sigs, ex, spread_mult=1.0)
                s10 = summarize(tr10, data["split"], data["months_is"], data["months_oos"])
                # Stress 1.5x spread
                tr15 = simulate_trades(data, sigs, ex, spread_mult=1.5)
                s15 = summarize(tr15, data["split"], data["months_is"], data["months_oos"])

                rec = {
                    "variant": vname,
                    "exit": ex,
                    "is": s10["is"],
                    "oos": s10["oos"],
                    "oos_15x_pf": s15["oos"]["pf"],
                    "oos_15x_r": s15["oos"]["tot_r"],
                    "is_15x_pf": s15["is"]["pf"],
                }
                grid_res.append(rec)

                # Rank by IS+OOS robustness (require n_is >= 25 and n_oos >= 20 to avoid tiny-sample noise)
                if s10["is"]["n"] >= 25 and s10["oos"]["n"] >= 20:
                    score = min(s10["is"]["pf"], s10["oos"]["pf"]) * math.log1p(s10["oos"]["n"]) + 0.02 * s10["oos"]["tot_r"]
                    if best_item is None or score > best_item["_score"]:
                        best_item = dict(rec)
                        best_item["_score"] = score
                        best_trades = tr10

        # Sort top 5 by OOS PF (with n_oos >= 20)
        valid = [r for r in grid_res if r["is"]["n"] >= 25 and r["oos"]["n"] >= 20]
        top5 = sorted(valid, key=lambda r: (min(r["is"]["pf"], r["oos"]["pf"]), r["oos"]["tot_r"]), reverse=True)[:5]

        print("  --- TOP 5 SWEEP_M15 VARIANTS (ranked by min(IS PF, OOS PF)) ---")
        for r in top5:
            si, so = r["is"], r["oos"]
            print(
                f"  {r['variant']:17s} | {r['exit']:13s} | "
                f"IS: n={si['n']:3d} ({si['tpm']:4.1f}/m) WR={si['wr']:4.1f}% PF={si['pf']:.3f} R={si['tot_r']:+6.1f} DD={si['maxdd']:4.1f} | "
                f"OOS: n={so['n']:3d} ({so['tpm']:4.1f}/m) WR={so['wr']:4.1f}% PF={so['pf']:.3f} (1.5x={r['oos_15x_pf']:.3f}, R1.5={r['oos_15x_r']:+5.1f}) "
                f"R={so['tot_r']:+6.1f} DD={so['maxdd']:4.1f} avgW/L={so['avg_w']:.2f}/{so['avg_l']:.2f} | "
                f"golazos >=2R:{so['g2']} >=4R:{so['g4']} >=6R:{so['g6']} | B/S={so['buy_r']:+.1f}/{so['sell_r']:+.1f}"
            )

        # Portfolio impact with best SWEEP_M15
        port = None
        if best_trades is not None:
            port = combine_portfolio(pb_tr, best_trades, data["split"], data["months_is"], data["months_oos"])
            po = port["oos"]
            print(
                f"  [PORTFOLIO PULLBACK + {best_item['variant']}/{best_item['exit']}] overlap={port['overlap_pct']}% | "
                f"OOS: n={po['n']} ({po['tpm']}/m) WR={po['wr']}% PF={po['pf']:.3f} R={po['tot_r']:+.1f} DD={po['maxdd']:.1f}R | "
                f"golazos >=2R:{po['g2']} >=4R:{po['g4']} >=6R:{po['g6']}"
            )

        # Verdict
        verdict = "NO-GO"
        if best_item:
            bi, bo = best_item["is"], best_item["oos"]
            if bi["pf"] >= 1.15 and bo["pf"] >= 1.15 and best_item["oos_15x_pf"] >= 1.05 and bo["tot_r"] > 5.0:
                verdict = "GO"
            elif bi["pf"] >= 1.05 and bo["pf"] >= 1.05 and best_item["oos_15x_pf"] >= 1.00 and bo["tot_r"] > 0:
                verdict = "SELECTIVE GO"
        print(f"  >>> VERDICT {sym}: {verdict}")

        all_results[sym] = {
            "meta": {
                "n": data["n"], "t_start": data["t_start"], "t_split": data["t_split"], "t_end": data["t_end"],
                "months_is": round(data["months_is"], 1), "months_oos": round(data["months_oos"], 1),
                "med_spread": round(data["med_spread"], 3),
            },
            "pullback_baseline": {"std": pb_sum, "stress_15x": pb_sum_15},
            "best_sweep": {k: v for k, v in best_item.items() if k != "_score"} if best_item else None,
            "top5": top5,
            "portfolio": port,
            "verdict": verdict,
        }

    out_json = os.path.join(OUT_DIR, "sweep_m15_results.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)
    print(f"\nSaved full results to {out_json} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
