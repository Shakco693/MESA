import os, json, time, math
import numpy as np
import pandas as pd

REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
DATA_DIR = os.path.join(REPO, "data")
OUT_DIR = os.path.join(REPO, "research", "cripto_lab")
os.makedirs(OUT_DIR, exist_ok=True)


def load_m15(path, spread_floor):
    df = pd.read_csv(path)
    df["time"] = pd.to_datetime(df["time"]).astype("datetime64[ns]")
    df = df.sort_values("time").drop_duplicates("time").reset_index(drop=True)
    df["spread_usd"] = np.maximum(df["spread"].values.astype(np.float64) * 0.01, spread_floor)
    return df


def calc_atr(h, l, c, n=14):
    prev_c = np.roll(c, 1)
    prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    return pd.Series(tr).ewm(alpha=1.0 / n, adjust=False).mean().values


def calc_adx(h, l, c, n=14):
    prev_c = np.roll(c, 1); prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    up = h - np.roll(h, 1); up[0] = 0.0
    dn = np.roll(l, 1) - l; dn[0] = 0.0
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    str_ = pd.Series(tr).ewm(alpha=1.0 / n, adjust=False).mean().values
    sp_ = pd.Series(pdm).ewm(alpha=1.0 / n, adjust=False).mean().values
    sm_ = pd.Series(mdm).ewm(alpha=1.0 / n, adjust=False).mean().values
    pdi = 100.0 * sp_ / np.where(str_ > 0, str_, 1e-9)
    mdi = 100.0 * sm_ / np.where(str_ > 0, str_, 1e-9)
    dx = 100.0 * np.abs(pdi - mdi) / np.where((pdi + mdi) > 0, pdi + mdi, 1e-9)
    return pd.Series(dx).ewm(alpha=1.0 / n, adjust=False).mean().values


def prepare_asset(df, name):
    o = df["open"].values.astype(np.float64)
    h = df["high"].values.astype(np.float64)
    l = df["low"].values.astype(np.float64)
    c = df["close"].values.astype(np.float64)
    sp = df["spread_usd"].values.astype(np.float64)
    times = df["time"].values
    n = len(c)

    atr_m15 = calc_atr(h, l, c, 14)
    sc = pd.Series(c)
    ema8_m15 = sc.ewm(span=8, adjust=False).mean().values
    ema20_m15 = sc.ewm(span=20, adjust=False).mean().values

    df_idx = df[["time", "open", "high", "low", "close"]].set_index("time")
    m15_close_ts = df_idx.index + pd.Timedelta(minutes=15)

    h1 = df_idx.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    h1_sp = pd.Series(sp, index=df_idx.index).resample("1h").median().reindex(h1.index).ffill().bfill()
    h1["spread_usd"] = h1_sp.values.astype(np.float64)

    h1_o = h1["open"].values.astype(np.float64)
    h1_h = h1["high"].values.astype(np.float64)
    h1_l = h1["low"].values.astype(np.float64)
    h1_c = h1["close"].values.astype(np.float64)
    h1_sc = pd.Series(h1_c)

    h1["atr14"] = calc_atr(h1_h, h1_l, h1_c, 14)
    h1["adx14"] = calc_adx(h1_h, h1_l, h1_c, 14)
    h1["ema9"] = h1_sc.ewm(span=9, adjust=False).mean().values
    h1["ema20"] = h1_sc.ewm(span=20, adjust=False).mean().values
    h1["ema50"] = h1_sc.ewm(span=50, adjust=False).mean().values
    h1["ema100"] = h1_sc.ewm(span=100, adjust=False).mean().values

    diff_h1 = h1["ema20"].values - h1["ema50"].values
    h1["bias_h1"] = np.where(diff_h1 > 0, 1, np.where(diff_h1 < 0, -1, 0))
    h1["tend_clara"] = (np.abs(diff_h1) >= 0.20 * h1["atr14"].values).astype(np.int8)
    h1["ema50_dir"] = np.where(h1_c > h1["ema50"].values, 1, -1)
    h1["ema100_dir"] = np.where(h1_c > h1["ema100"].values, 1, -1)
    h1["ema20_50_dir"] = np.where((h1["ema20"].values > h1["ema50"].values) & (h1_c > h1["ema50"].values), 1,
                         np.where((h1["ema20"].values < h1["ema50"].values) & (h1_c < h1["ema50"].values), -1, 0))

    # Causal alignment of closed H1 bars onto M15 bar closes
    h1_by_close = h1[["atr14", "adx14", "bias_h1", "tend_clara", "ema50_dir", "ema100_dir", "ema20_50_dir"]].copy()
    h1_by_close.index = h1_by_close.index + pd.Timedelta(hours=1)
    h1_aligned = h1_by_close.reindex(m15_close_ts, method="ffill")

    # Causal H4 alignment
    h4 = df_idx.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    h4_h = h4["high"].values.astype(np.float64)
    h4_l = h4["low"].values.astype(np.float64)
    h4_c = h4["close"].values.astype(np.float64)
    h4_sc = pd.Series(h4_c)
    h4["ema20"] = h4_sc.ewm(span=20, adjust=False).mean().values
    h4["ema50"] = h4_sc.ewm(span=50, adjust=False).mean().values
    h4["adx14"] = calc_adx(h4_h, h4_l, h4_c, 14)
    h4["h4_dir"] = np.where((h4["adx14"] >= 20.0) & (h4["ema20"] > h4["ema50"]), 1,
                   np.where((h4["adx14"] >= 20.0) & (h4["ema20"] < h4["ema50"]), -1, 0))
    h4_by_close = h4[["h4_dir"]].copy()
    h4_by_close.index = h4_by_close.index + pd.Timedelta(hours=4)
    h4_aligned = h4_by_close.reindex(m15_close_ts, method="ffill")

    split_idx = int(n * 0.60)
    split_time = times[split_idx]
    h1_times = h1.index.values
    h1_split_idx = int(np.searchsorted(h1_times, split_time))

    return {
        "name": name,
        "n": n,
        "times": times,
        "split_idx": split_idx,
        "split_time": split_time,
        "o": o, "h": h, "l": l, "c": c, "sp": sp,
        "atr_m15": atr_m15,
        "ema8_m15": ema8_m15,
        "ema20_m15": ema20_m15,
        "atr_h1_m15": h1_aligned["atr14"].fillna(0.0).values.astype(np.float64),
        "adx_h1_m15": h1_aligned["adx14"].fillna(0.0).values.astype(np.float64),
        "bias_h1_m15": h1_aligned["bias_h1"].fillna(0).values.astype(np.int8),
        "tend_clara_m15": h1_aligned["tend_clara"].fillna(0).values.astype(np.int8),
        "ema50_h1_m15": h1_aligned["ema50_dir"].fillna(0).values.astype(np.int8),
        "ema100_h1_m15": h1_aligned["ema100_dir"].fillna(0).values.astype(np.int8),
        "ema20_50_h1_m15": h1_aligned["ema20_50_dir"].fillna(0).values.astype(np.int8),
        "h4_dir_m15": h4_aligned["h4_dir"].fillna(0).values.astype(np.int8),
        # H1 native arrays
        "h1_n": len(h1),
        "h1_times": h1_times,
        "h1_split_idx": h1_split_idx,
        "h1_o": h1_o, "h1_h": h1_h, "h1_l": h1_l, "h1_c": h1_c,
        "h1_sp": h1["spread_usd"].values.astype(np.float64),
        "h1_atr": h1["atr14"].values.astype(np.float64),
        "h1_adx": h1["adx14"].values.astype(np.float64),
        "h1_ema9": h1["ema9"].values.astype(np.float64),
        "h1_ema20": h1["ema20"].values.astype(np.float64),
        "h1_ema50": h1["ema50"].values.astype(np.float64),
        "h1_ema100": h1["ema100"].values.astype(np.float64),
        "h1_bias": h1["bias_h1"].values.astype(np.int8),
        "h1_ema50_dir": h1["ema50_dir"].values.astype(np.int8),
        "h1_ema100_dir": h1["ema100_dir"].values.astype(np.int8),
        "h1_ema20_50_dir": h1["ema20_50_dir"].values.astype(np.int8),
    }


def simulate_arrays(o, h, l, c, sp, atr, times, sig_arr, sl_mult=2.0, tp_r=2.0, be_r=0.0, be_buf=0.10,
                    trail_atr=0.0, max_bars=192, spread_mult=1.0, start_idx=200, custom_sl_arr=None):
    n = len(c)
    trades = []
    i = start_idx
    while i < n - 2:
        s = int(sig_arr[i])
        if s == 0:
            i += 1
            continue
        ent_idx = i + 1
        a = atr[i]
        if not np.isfinite(a) or a <= 0:
            i += 1
            continue
        sp_ent = sp[ent_idx] * spread_mult
        if s == 1:
            entry = o[ent_idx] + sp_ent
            if custom_sl_arr is not None and np.isfinite(custom_sl_arr[i]):
                sl = min(custom_sl_arr[i], entry - sl_mult * a)
            else:
                sl = entry - sl_mult * a
            risk = entry - sl
        else:
            entry = o[ent_idx]
            if custom_sl_arr is not None and np.isfinite(custom_sl_arr[i]):
                sl = max(custom_sl_arr[i], entry + sl_mult * a)
            else:
                sl = entry + sl_mult * a
            risk = sl - entry

        if risk <= 0 or risk < 4.0 * sp_ent:
            i += 1
            continue

        tp = entry + tp_r * risk if s == 1 else entry - tp_r * risk
        cur_sl = sl
        be_done = False
        best_fav = entry
        exit_idx = min(ent_idx + max_bars, n - 1)
        exit_px = c[exit_idx] if s == 1 else (c[exit_idx] + sp[exit_idx] * spread_mult)
        reason = "TIME"

        end_j = min(ent_idx + max_bars + 1, n)
        for j in range(ent_idx, end_j):
            sp_j = sp[j] * spread_mult
            if s == 1:
                if l[j] <= cur_sl:
                    exit_px = cur_sl; exit_idx = j
                    reason = "SL" if cur_sl <= entry else "TRAIL"
                    break
                if h[j] >= tp:
                    exit_px = tp; exit_idx = j; reason = "TP"; break
                if h[j] > best_fav:
                    best_fav = h[j]
                fav_r = (best_fav - entry) / risk
                if be_r > 0 and (not be_done) and fav_r >= be_r:
                    cur_sl = max(cur_sl, entry + be_buf * risk)
                    be_done = True
                if trail_atr > 0:
                    tr_sl = best_fav - trail_atr * a
                    if tr_sl > cur_sl:
                        cur_sl = tr_sl
            else:
                ask_h = h[j] + sp_j
                ask_l = l[j] + sp_j
                if ask_h >= cur_sl:
                    exit_px = cur_sl; exit_idx = j
                    reason = "SL" if cur_sl >= entry else "TRAIL"
                    break
                if ask_l <= tp:
                    exit_px = tp; exit_idx = j; reason = "TP"; break
                if ask_l < best_fav:
                    best_fav = ask_l
                fav_r = (entry - best_fav) / risk
                if be_r > 0 and (not be_done) and fav_r >= be_r:
                    cur_sl = min(cur_sl, entry - be_buf * risk)
                    be_done = True
                if trail_atr > 0:
                    tr_sl = best_fav + trail_atr * a
                    if tr_sl < cur_sl:
                        cur_sl = tr_sl

        pnl_r = (exit_px - entry) / risk if s == 1 else (entry - exit_px) / risk
        trades.append((ent_idx, exit_idx, s, pnl_r, reason, times[ent_idx], times[exit_idx]))
        i = exit_idx + 1

    return trades


def summarize_trades(trades, t_start, t_end):
    n = len(trades)
    months = max((pd.Timestamp(t_end) - pd.Timestamp(t_start)).total_seconds() / (30.4375 * 86400.0), 0.1)
    if n == 0:
        return {"n": 0, "tpm": 0.0, "wr": 0.0, "pf": 0.0, "total_r": 0.0, "avg_r": 0.0, "max_dd": 0.0, "r_dd": 0.0, "golazos_3r": 0}
    rs = np.array([t[3] for t in trades], dtype=np.float64)
    wins = rs[rs > 0]
    losses = rs[rs <= 0]
    gp = float(wins.sum())
    gl = float(-losses.sum())
    pf = gp / gl if gl > 1e-9 else (99.0 if gp > 0 else 0.0)
    eq = np.cumsum(rs)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    dd = peak - eq
    max_dd = float(dd.max()) if len(dd) else 0.0
    tot_r = float(rs.sum())
    return {
        "n": int(n),
        "tpm": round(n / months, 2),
        "wr": round(float((rs > 0).mean() * 100.0), 2),
        "pf": round(pf, 3),
        "total_r": round(tot_r, 2),
        "avg_r": round(float(rs.mean()), 4),
        "max_dd": round(max_dd, 2),
        "r_dd": round(tot_r / max_dd, 2) if max_dd > 1e-9 else 0.0,
        "golazos_3r": int((rs >= 3.0).sum()),
    }


def eval_split(asset, trades, tf="H1"):
    sp_t = asset["split_time"]
    t0 = asset["h1_times"][150] if tf == "H1" else asset["times"][400]
    t1 = asset["h1_times"][-1] if tf == "H1" else asset["times"][-1]
    is_tr = [t for t in trades if t[5] < sp_t]
    oos_tr = [t for t in trades if t[5] >= sp_t]
    return {
        "IS": summarize_trades(is_tr, t0, sp_t),
        "OOS": summarize_trades(oos_tr, sp_t, t1),
        "is_trades": is_tr,
        "oos_trades": oos_tr,
    }


def simulate_mom_h1(asset, spread_mult=1.0):
    o, h, l, c, sp = asset["h1_o"], asset["h1_h"], asset["h1_l"], asset["h1_c"], asset["h1_sp"]
    atr = asset["h1_atr"]
    ema100 = asset["h1_ema100"]
    don_h = pd.Series(h).rolling(30).max().shift(1).values
    don_l = pd.Series(l).rolling(30).min().shift(1).values
    n = len(c)
    sig = np.zeros(n, dtype=np.int8)
    valid_a = np.isfinite(atr) & (atr > 0) & np.isfinite(don_h) & np.isfinite(ema100)
    buy = valid_a & (c > don_h) & (c > ema100) & ((c - don_h) <= 2.0 * atr)
    sell = valid_a & (c < don_l) & (c < ema100) & ((don_l - c) <= 2.0 * atr)
    sig[buy] = 1
    sig[sell] = -1
    sig[:120] = 0
    tr = simulate_arrays(o, h, l, c, sp, atr, asset["h1_times"], sig,
                         sl_mult=2.2, tp_r=12.0, be_r=1.5, be_buf=0.10, trail_atr=6.0,
                         max_bars=168, spread_mult=spread_mult, start_idx=120)
    return tr


# ==================== SIGNAL GENERATORS ====================

# Family A: AGIL_PULLBACK_M15
def sig_fam_a(asset, gate="H1_ONLY", side="BOTH"):
    o, h, l, c = asset["o"], asset["h"], asset["l"], asset["c"]
    atr = asset["atr_m15"]
    ema8 = asset["ema8_m15"]
    ema20 = asset["ema20_m15"]
    bias_h1 = asset["bias_h1_m15"]
    tend_clara = asset["tend_clara_m15"] == 1
    h4 = asset["h4_dir_m15"]
    ema50_h1 = asset["ema50_h1_m15"]
    ema100_h1 = asset["ema100_h1_m15"]
    ema20_50_h1 = asset["ema20_50_h1_m15"]

    rango = np.maximum(h - l, 1e-9)
    cuerpo = np.abs(c - o)
    prev_c = np.roll(c, 1); prev_c[0] = c[0]
    ema20_prev = np.roll(ema20, 1); ema20_prev[0] = ema20[0]

    bias_m15 = np.where((ema8 > ema20) & (c > ema20), 1, np.where((ema8 < ema20) & (c < ema20), -1, 0))
    tend_m15_alc = (bias_m15 > 0) & ((ema8 - ema20) >= 0.12 * atr)
    tend_m15_baj = (bias_m15 < 0) & ((ema20 - ema8) >= 0.12 * atr)
    cf_alc = (h - c) <= 0.35 * rango
    cf_baj = (c - l) <= 0.35 * rango

    raw_buy = (((tend_clara & (bias_h1 > 0)) | tend_m15_alc) &
               (l <= ema20 + 0.35 * atr) & (c > ema20) & (c > o) & (cuerpo >= 0.20 * atr) & cf_alc)
    raw_sell = (((tend_clara & (bias_h1 < 0)) | tend_m15_baj) &
                (h >= ema20 - 0.35 * atr) & (c < ema20) & (c < o) & (cuerpo >= 0.20 * atr) & cf_baj)

    # Anti-climax, anti-exhaustion, anti-chase
    ok_base = (atr > 0) & (rango <= 2.20 * atr)
    ok_buy = raw_buy & ok_base & ((prev_c - ema20_prev) <= 2.60 * atr) & ((c - ema20) <= 2.10 * atr)
    ok_sell = raw_sell & ok_base & ((ema20_prev - prev_c) <= 2.60 * atr) & ((ema20 - c) <= 2.10 * atr)

    if gate == "WITH_H4_LIVE":
        ok_buy &= (bias_h1 == 1) & (h4 != -1)
        ok_sell &= (bias_h1 == -1) & (h4 != 1)
    elif gate == "WITH_H4_STRICT":
        ok_buy &= (bias_h1 == 1) & (h4 == 1)
        ok_sell &= (bias_h1 == -1) & (h4 == -1)
    elif gate == "H1_ONLY":
        ok_buy &= (bias_h1 == 1)
        ok_sell &= (bias_h1 == -1)
    elif gate == "H1_EMA50":
        ok_buy &= (ema50_h1 == 1)
        ok_sell &= (ema50_h1 == -1)
    elif gate == "H1_EMA100":
        ok_buy &= (ema100_h1 == 1)
        ok_sell &= (ema100_h1 == -1)
    elif gate == "H1_EMA20_50":
        ok_buy &= (ema20_50_h1 == 1)
        ok_sell &= (ema20_50_h1 == -1)

    sig = np.zeros(asset["n"], dtype=np.int8)
    sig[ok_buy] = 1
    if side == "BOTH":
        sig[ok_sell] = -1
    sig[:400] = 0
    return sig


# Family B: Short-Horizon H1 Breakouts (DON_SHORT_H1 & SQUEEZE_H1)
def sig_fam_b_don(asset, don_n=10, trend="EMA100", max_chase=2.0, side="BOTH"):
    h, l, c = asset["h1_h"], asset["h1_l"], asset["h1_c"]
    atr = asset["h1_atr"]
    don_h = pd.Series(h).rolling(don_n).max().shift(1).values
    don_l = pd.Series(l).rolling(don_n).min().shift(1).values
    valid = np.isfinite(atr) & (atr > 0) & np.isfinite(don_h)
    buy = valid & (c > don_h) & ((c - don_h) <= max_chase * atr)
    sell = valid & (c < don_l) & ((don_l - c) <= max_chase * atr)

    if trend == "EMA50":
        buy &= (asset["h1_ema50_dir"] == 1)
        sell &= (asset["h1_ema50_dir"] == -1)
    elif trend == "EMA100":
        buy &= (asset["h1_ema100_dir"] == 1)
        sell &= (asset["h1_ema100_dir"] == -1)
    elif trend == "EMA20_50":
        buy &= (asset["h1_ema20_50_dir"] == 1)
        sell &= (asset["h1_ema20_50_dir"] == -1)

    sig = np.zeros(asset["h1_n"], dtype=np.int8)
    sig[buy] = 1
    if side == "BOTH":
        sig[sell] = -1
    sig[:150] = 0
    return sig


def sig_fam_b_squeeze(asset, don_n=8, comp_mode="ATR_MED", trend="EMA100", side="BOTH"):
    o, h, l, c = asset["h1_o"], asset["h1_h"], asset["h1_l"], asset["h1_c"]
    atr = asset["h1_atr"]
    don_h = pd.Series(h).rolling(don_n).max().shift(1).values
    don_l = pd.Series(l).rolling(don_n).min().shift(1).values

    if comp_mode == "ATR_MED":
        atr_s = pd.Series(atr)
        comp = (atr_s.shift(1) < atr_s.rolling(50).median().shift(1)).values
    elif comp_mode == "ATR_Q35":
        atr_s = pd.Series(atr)
        comp = (atr_s.shift(1) < atr_s.rolling(100).quantile(0.35).shift(1)).values
    elif comp_mode == "BB_COMP":
        sc = pd.Series(c)
        bbw = (sc.rolling(20).std() / sc.rolling(20).mean()).values
        bbw_s = pd.Series(bbw)
        comp = (bbw_s.shift(1) < bbw_s.rolling(50).median().shift(1)).values
    else: # NR6
        rng = pd.Series(h - l)
        comp = (rng.shift(1) <= rng.rolling(6).min().shift(1) * 1.05).values

    valid = np.isfinite(atr) & (atr > 0) & np.isfinite(don_h) & comp
    buy = valid & (c > don_h) & (c > o) & ((c - don_h) <= 2.0 * atr)
    sell = valid & (c < don_l) & (c < o) & ((don_l - c) <= 2.0 * atr)

    if trend == "EMA50":
        buy &= (asset["h1_ema50_dir"] == 1)
        sell &= (asset["h1_ema50_dir"] == -1)
    elif trend == "EMA100":
        buy &= (asset["h1_ema100_dir"] == 1)
        sell &= (asset["h1_ema100_dir"] == -1)

    sig = np.zeros(asset["h1_n"], dtype=np.int8)
    sig[buy] = 1
    if side == "BOTH":
        sig[sell] = -1
    sig[:150] = 0
    return sig


# Family C: Liquidity Sweep / False-Breakout Reversal (H1 & M15)
def sig_fam_c_sweep(asset, tf="H1", lookback=20, filt="NONE", sl_buf=0.35, side="BOTH"):
    if tf == "H1":
        o, h, l, c = asset["h1_o"], asset["h1_h"], asset["h1_l"], asset["h1_c"]
        atr = asset["h1_atr"]
        ema100_d = asset["h1_ema100_dir"]
        adx = asset["h1_adx"]
        n = asset["h1_n"]
        start = 150
    else:
        o, h, l, c = asset["o"], asset["h"], asset["l"], asset["c"]
        atr = asset["atr_m15"]
        ema100_d = asset["ema100_h1_m15"]
        adx = asset["adx_h1_m15"]
        n = asset["n"]
        start = 400

    prev_h = pd.Series(h).rolling(lookback).max().shift(1).values
    prev_l = pd.Series(l).rolling(lookback).min().shift(1).values
    valid = np.isfinite(atr) & (atr > 0) & np.isfinite(prev_h)

    buy = valid & (l < prev_l) & (c > prev_l) & (c > o)
    sell = valid & (h > prev_h) & (c < prev_h) & (c < o)

    if filt == "EMA100":
        buy &= (ema100_d == 1)
        sell &= (ema100_d == -1)
    elif filt == "ADX_LT25":
        buy &= (adx < 25.0)
        sell &= (adx < 25.0)

    sig = np.zeros(n, dtype=np.int8)
    sig[buy] = 1
    if side == "BOTH":
        sig[sell] = -1
    sig[:start] = 0

    custom_sl = np.full(n, np.nan, dtype=np.float64)
    custom_sl[sig == 1] = l[sig == 1] - sl_buf * atr[sig == 1]
    custom_sl[sig == -1] = h[sig == -1] + sl_buf * atr[sig == -1]
    return sig, custom_sl


# Family D: H1 Momentum Pullback (EMA9 / EMA20 H1 Continuation)
def sig_fam_d_pb(asset, ema_type="EMA20", trend="EMA20_50", touch_buf=0.15, side="BOTH"):
    o, h, l, c = asset["h1_o"], asset["h1_h"], asset["h1_l"], asset["h1_c"]
    atr = asset["h1_atr"]
    ema = asset["h1_ema9"] if ema_type == "EMA9" else asset["h1_ema20"]
    rango = np.maximum(h - l, 1e-9)
    valid = np.isfinite(atr) & (atr > 0) & (rango <= 2.2 * atr)

    buy = valid & (l <= ema + touch_buf * atr) & (c > ema) & (c > o) & ((c - ema) <= 2.0 * atr)
    sell = valid & (h >= ema - touch_buf * atr) & (c < ema) & (c < o) & ((ema - c) <= 2.0 * atr)

    if trend == "EMA20_50":
        buy &= (asset["h1_ema20_50_dir"] == 1)
        sell &= (asset["h1_ema20_50_dir"] == -1)
    elif trend == "EMA100":
        buy &= (asset["h1_ema100_dir"] == 1)
        sell &= (asset["h1_ema100_dir"] == -1)
    elif trend == "EMA20_50_100":
        buy &= (asset["h1_ema20_50_dir"] == 1) & (asset["h1_ema100_dir"] == 1)
        sell &= (asset["h1_ema20_50_dir"] == -1) & (asset["h1_ema100_dir"] == -1)

    sig = np.zeros(asset["h1_n"], dtype=np.int8)
    sig[buy] = 1
    if side == "BOTH":
        sig[sell] = -1
    sig[:150] = 0
    return sig


def run_config(asset, spec, spread_mult=1.0):
    fam = spec["fam"]
    tf = spec["tf"]
    ecfg = spec["ecfg"]
    xcfg = spec["xcfg"]
    custom_sl = None

    if fam == "A_AGIL_PB":
        sig = sig_fam_a(asset, **ecfg)
    elif fam == "B_DON_SHORT":
        sig = sig_fam_b_don(asset, **ecfg)
    elif fam == "B_SQUEEZE":
        sig = sig_fam_b_squeeze(asset, **ecfg)
    elif fam == "C_SWEEP":
        sig, custom_sl = sig_fam_c_sweep(asset, tf=tf, **ecfg)
    elif fam == "D_H1_PB":
        sig = sig_fam_d_pb(asset, **ecfg)
    else:
        raise ValueError(fam)

    if tf == "M15":
        atr = asset["atr_m15"] if xcfg.get("atr_ref", "H1") == "M15" else asset["atr_h1_m15"]
        tr = simulate_arrays(
            asset["o"], asset["h"], asset["l"], asset["c"], asset["sp"], atr, asset["times"], sig,
            sl_mult=xcfg["sl_mult"], tp_r=xcfg["tp_r"], be_r=xcfg["be_r"], be_buf=xcfg.get("be_buf", 0.10),
            trail_atr=xcfg["trail_atr"], max_bars=xcfg["max_bars"], spread_mult=spread_mult,
            start_idx=400, custom_sl_arr=custom_sl
        )
    else:
        tr = simulate_arrays(
            asset["h1_o"], asset["h1_h"], asset["h1_l"], asset["h1_c"], asset["h1_sp"], asset["h1_atr"],
            asset["h1_times"], sig,
            sl_mult=xcfg["sl_mult"], tp_r=xcfg["tp_r"], be_r=xcfg["be_r"], be_buf=xcfg.get("be_buf", 0.10),
            trail_atr=xcfg["trail_atr"], max_bars=xcfg["max_bars"], spread_mult=spread_mult,
            start_idx=150, custom_sl_arr=custom_sl
        )
    return sig, custom_sl, tr


def overlap_stats(trades, intervals):
    if not trades:
        return {"total": 0, "overlap_n": 0, "when_flat_pct": 0.0}
    in_pos = 0
    for t in trades:
        t_ent = t[5]
        for a, b in intervals:
            if a <= t_ent <= b:
                in_pos += 1
                break
    return {"total": len(trades), "overlap_n": in_pos, "when_flat_pct": round((1.0 - in_pos / len(trades)) * 100.0, 1)}


def portfolio_oos_stats(trades_list, t_start, t_end):
    all_tr = []
    for tr in trades_list:
        all_tr.extend(tr)
    all_tr.sort(key=lambda x: x[6]) # sort by exit_time for realized equity curve
    return summarize_trades(all_tr, t_start, t_end)


def permutation_test(asset, spec, sig, custom_sl, obs_oos_pf, obs_oos_r, n_perm=300, seed=42):
    rng = np.random.default_rng(seed)
    tf = spec["tf"]
    xcfg = spec["xcfg"]
    if tf == "M15":
        sp_idx = asset["split_idx"]
        n_tot = asset["n"]
        o, h, l, c, sp, times = asset["o"], asset["h"], asset["l"], asset["c"], asset["sp"], asset["times"]
        atr = asset["atr_m15"] if xcfg.get("atr_ref", "H1") == "M15" else asset["atr_h1_m15"]
    else:
        sp_idx = asset["h1_split_idx"]
        n_tot = asset["h1_n"]
        o, h, l, c, sp, times = asset["h1_o"], asset["h1_h"], asset["h1_l"], asset["h1_c"], asset["h1_sp"], asset["h1_times"]
        atr = asset["h1_atr"]

    oos_sig = sig[sp_idx:]
    n_buy = int((oos_sig == 1).sum())
    n_sell = int((oos_sig == -1).sum())
    n_oos = n_tot - sp_idx - 2
    if n_buy + n_sell < 10 or n_oos <= n_buy + n_sell:
        return {"p_pf": 1.0, "p_r": 1.0, "n_perm": 0, "rand_pf_med": 0.0, "rand_r_med": 0.0}

    ge_pf = 0; ge_r = 0; pfs = []; tot_rs = []
    for _ in range(n_perm):
        perm_sig = np.zeros(n_tot, dtype=np.int8)
        idxs = rng.choice(n_oos, size=n_buy + n_sell, replace=False) + sp_idx
        perm_sig[idxs[:n_buy]] = 1
        perm_sig[idxs[n_buy:]] = -1
        tr = simulate_arrays(
            o, h, l, c, sp, atr, times, perm_sig,
            sl_mult=xcfg["sl_mult"], tp_r=xcfg["tp_r"], be_r=xcfg["be_r"], be_buf=xcfg.get("be_buf", 0.10),
            trail_atr=xcfg["trail_atr"], max_bars=xcfg["max_bars"], spread_mult=1.0, start_idx=sp_idx
        )
        st = summarize_trades(tr, asset["split_time"], times[-1])
        pfs.append(st["pf"]); tot_rs.append(st["total_r"])
        if st["pf"] >= obs_oos_pf: ge_pf += 1
        if st["total_r"] >= obs_oos_r: ge_r += 1
    return {
        "n_perm": n_perm,
        "p_pf": round((ge_pf + 1) / (n_perm + 1), 4),
        "p_r": round((ge_r + 1) / (n_perm + 1), 4),
        "rand_pf_med": round(float(np.median(pfs)), 3),
        "rand_r_med": round(float(np.median(tot_rs)), 2),
    }


def neighbor_plateau_check(assets, spec):
    """Test SL +/- 15% and lookback N +/- 2 (when applicable) on OOS."""
    neighbors = []
    base_sl = spec["xcfg"]["sl_mult"]
    for sl_f in [0.85, 1.0, 1.15]:
        sl_val = round(base_sl * sl_f, 2)
        n_vals = [None]
        if "don_n" in spec["ecfg"]:
            bn = spec["ecfg"]["don_n"]
            n_vals = [max(4, bn - 2), bn, bn + 2]
        elif "lookback" in spec["ecfg"]:
            bn = spec["ecfg"]["lookback"]
            n_vals = [max(8, bn - 4), bn, bn + 4]
        for nv in n_vals:
            sp_copy = {
                "fam": spec["fam"], "tf": spec["tf"],
                "ecfg": dict(spec["ecfg"]), "xcfg": dict(spec["xcfg"])
            }
            sp_copy["xcfg"]["sl_mult"] = sl_val
            if nv is not None:
                if "don_n" in sp_copy["ecfg"]:
                    sp_copy["ecfg"]["don_n"] = nv
                elif "lookback" in sp_copy["ecfg"]:
                    sp_copy["ecfg"]["lookback"] = nv
            res_n = {"sl_mult": sl_val, "n": nv}
            ok = True
            for sym, a in assets.items():
                _, _, tr = run_config(a, sp_copy, spread_mult=1.0)
                ev = eval_split(a, tr, tf=sp_copy["tf"])
                res_n[sym + "_oos_pf"] = ev["OOS"]["pf"]
                res_n[sym + "_oos_r"] = ev["OOS"]["total_r"]
                if ev["OOS"]["pf"] < 1.10:
                    ok = False
            res_n["pass_110"] = ok
            neighbors.append(res_n)
    pass_cnt = sum(1 for x in neighbors if x["pass_110"])
    return {"total": len(neighbors), "pass_ge_110": pass_cnt, "pct": round(100.0 * pass_cnt / max(len(neighbors), 1), 1), "grid": neighbors}


def build_grid():
    specs = []

    # ---- FAMILY A: AGIL_PULLBACK_M15 ----
    a_exits = [
        ("FIX_H1_15_2R",  dict(atr_ref="H1",  sl_mult=1.5, tp_r=2.0,  be_r=0.0, trail_atr=0.0, max_bars=192)),
        ("FIX_H1_18_25R", dict(atr_ref="H1",  sl_mult=1.8, tp_r=2.5,  be_r=0.0, trail_atr=0.0, max_bars=288)),
        ("FIX_H1_20_3R",  dict(atr_ref="H1",  sl_mult=2.0, tp_r=3.0,  be_r=0.0, trail_atr=0.0, max_bars=384)),
        ("FIX_M15_25_2R", dict(atr_ref="M15", sl_mult=2.5, tp_r=2.0,  be_r=0.0, trail_atr=0.0, max_bars=192)),
        ("RUN_H1_15_45",  dict(atr_ref="H1",  sl_mult=1.5, tp_r=10.0, be_r=1.5, trail_atr=4.5, max_bars=192)),
        ("RUN_H1_20_55",  dict(atr_ref="H1",  sl_mult=2.0, tp_r=12.0, be_r=1.5, trail_atr=5.5, max_bars=384)),
        ("RUN_H1_22_60",  dict(atr_ref="H1",  sl_mult=2.2, tp_r=12.0, be_r=1.5, trail_atr=6.0, max_bars=384)),
    ]
    for gate in ["WITH_H4_LIVE", "WITH_H4_STRICT", "H1_ONLY", "H1_EMA50", "H1_EMA100", "H1_EMA20_50"]:
        for side in ["BOTH", "LONG"]:
            for xname, xcfg in a_exits:
                specs.append({
                    "id": f"A|{gate}|{side}|{xname}",
                    "fam": "A_AGIL_PB", "family_group": "A", "tf": "M15",
                    "ecfg": dict(gate=gate, side=side), "xcfg": xcfg,
                })

    # ---- FAMILY B: Short-Horizon H1 Breakouts ----
    b_exits = [
        ("FIX_18_25R", dict(sl_mult=1.8, tp_r=2.5,  be_r=0.0, trail_atr=0.0, max_bars=72)),
        ("FIX_20_30R", dict(sl_mult=2.0, tp_r=3.0,  be_r=0.0, trail_atr=0.0, max_bars=96)),
        ("RUN_18_50",  dict(sl_mult=1.8, tp_r=10.0, be_r=1.5, trail_atr=5.0, max_bars=120)),
        ("RUN_22_55",  dict(sl_mult=2.2, tp_r=12.0, be_r=1.5, trail_atr=5.5, max_bars=168)),
        ("RUN_25_60",  dict(sl_mult=2.5, tp_r=12.0, be_r=1.5, trail_atr=6.0, max_bars=168)),
    ]
    for dn in [6, 8, 10, 12, 15]:
        for trd in ["NONE", "EMA50", "EMA100", "EMA20_50"]:
            for side in ["BOTH", "LONG"]:
                for xname, xcfg in b_exits:
                    specs.append({
                        "id": f"B_DON|N{dn}|{trd}|{side}|{xname}",
                        "fam": "B_DON_SHORT", "family_group": "B", "tf": "H1",
                        "ecfg": dict(don_n=dn, trend=trd, max_chase=2.0, side=side), "xcfg": xcfg,
                    })
    for dn in [6, 8, 10, 12]:
        for cm in ["ATR_MED", "ATR_Q35", "BB_COMP", "NR6"]:
            for trd in ["NONE", "EMA50", "EMA100"]:
                for side in ["BOTH", "LONG"]:
                    for xname, xcfg in b_exits:
                        specs.append({
                            "id": f"B_SQZ|N{dn}|{cm}|{trd}|{side}|{xname}",
                            "fam": "B_SQUEEZE", "family_group": "B", "tf": "H1",
                            "ecfg": dict(don_n=dn, comp_mode=cm, trend=trd, side=side), "xcfg": xcfg,
                        })

    # ---- FAMILY C: Liquidity Sweep / False-Breakout Reversal ----
    c_exits_h1 = [
        ("FIX_15_2R", dict(sl_mult=1.5, tp_r=2.0,  be_r=0.0, trail_atr=0.0, max_bars=72)),
        ("FIX_15_3R", dict(sl_mult=1.5, tp_r=3.0,  be_r=0.0, trail_atr=0.0, max_bars=96)),
        ("RUN_15_50", dict(sl_mult=1.5, tp_r=10.0, be_r=1.5, trail_atr=5.0, max_bars=144)),
        ("RUN_20_55", dict(sl_mult=2.0, tp_r=10.0, be_r=1.5, trail_atr=5.5, max_bars=144)),
    ]
    for lb in [12, 20, 30]:
        for filt in ["NONE", "EMA100", "ADX_LT25"]:
            for side in ["BOTH", "LONG"]:
                for xname, xcfg in c_exits_h1:
                    specs.append({
                        "id": f"C_H1|LB{lb}|{filt}|{side}|{xname}",
                        "fam": "C_SWEEP", "family_group": "C", "tf": "H1",
                        "ecfg": dict(lookback=lb, filt=filt, sl_buf=0.40, side=side), "xcfg": xcfg,
                    })
    c_exits_m15 = [
        ("FIX_15_2R", dict(atr_ref="M15", sl_mult=1.5, tp_r=2.0,  be_r=0.0, trail_atr=0.0, max_bars=192)),
        ("FIX_20_3R", dict(atr_ref="M15", sl_mult=2.0, tp_r=3.0,  be_r=0.0, trail_atr=0.0, max_bars=288)),
        ("RUN_20_50", dict(atr_ref="M15", sl_mult=2.0, tp_r=10.0, be_r=1.5, trail_atr=5.0, max_bars=288)),
    ]
    for lb in [20, 40]:
        for filt in ["NONE", "EMA100", "ADX_LT25"]:
            for side in ["BOTH", "LONG"]:
                for xname, xcfg in c_exits_m15:
                    specs.append({
                        "id": f"C_M15|LB{lb}|{filt}|{side}|{xname}",
                        "fam": "C_SWEEP", "family_group": "C", "tf": "M15",
                        "ecfg": dict(lookback=lb, filt=filt, sl_buf=0.40, side=side), "xcfg": xcfg,
                    })

    # ---- FAMILY D: H1 Momentum Pullback (EMA9 / EMA20 H1) ----
    d_exits = [
        ("FIX_18_25R", dict(sl_mult=1.8, tp_r=2.5,  be_r=0.0, trail_atr=0.0, max_bars=72)),
        ("FIX_22_30R", dict(sl_mult=2.2, tp_r=3.0,  be_r=0.0, trail_atr=0.0, max_bars=96)),
        ("RUN_18_50",  dict(sl_mult=1.8, tp_r=10.0, be_r=1.5, trail_atr=5.0, max_bars=120)),
        ("RUN_22_55",  dict(sl_mult=2.2, tp_r=12.0, be_r=1.5, trail_atr=5.5, max_bars=168)),
        ("RUN_25_60",  dict(sl_mult=2.5, tp_r=12.0, be_r=1.5, trail_atr=6.0, max_bars=168)),
    ]
    for ema_t in ["EMA9", "EMA20"]:
        for trd in ["EMA20_50", "EMA100", "EMA20_50_100"]:
            for tb in [0.0, 0.20]:
                for side in ["BOTH", "LONG"]:
                    for xname, xcfg in d_exits:
                        specs.append({
                            "id": f"D_PB|{ema_t}|{trd}|B{int(tb*100)}|{side}|{xname}",
                            "fam": "D_H1_PB", "family_group": "D", "tf": "H1",
                            "ecfg": dict(ema_type=ema_t, trend=trd, touch_buf=tb, side=side), "xcfg": xcfg,
                        })

    return specs


def main():
    t0 = time.time()
    print("Loading BTCUSD & ETHUSD M15/H1 datasets...")
    btc_df = load_m15(os.path.join(DATA_DIR, "btcusd_m15_largo.csv"), spread_floor=30.0)
    eth_df = load_m15(os.path.join(OUT_DIR, "ethusd_m15_binance_xmspread.csv"), spread_floor=2.0)

    assets = {
        "BTCUSD": prepare_asset(btc_df, "BTCUSD"),
        "ETHUSD": prepare_asset(eth_df, "ETHUSD"),
    }
    for k, a in assets.items():
        print(f"  {k}: M15={a['n']}, H1={a['h1_n']} | IS={pd.Timestamp(a['times'][400]).date()}..{pd.Timestamp(a['split_time']).date()} | "
              f"OOS={pd.Timestamp(a['split_time']).date()}..{pd.Timestamp(a['times'][-1]).date()} | sp_med=${np.median(a['sp']):.2f}")

    # MOM_H1 reference baseline
    mom_tr = {}
    mom_iv = {}
    mom_oos_tr = {}
    mom_summary = {}
    for sym, a in assets.items():
        tr = simulate_mom_h1(a, spread_mult=1.0)
        ev = eval_split(a, tr, tf="H1")
        mom_tr[sym] = tr
        mom_iv[sym] = [(t[5], t[6]) for t in tr]
        mom_oos_tr[sym] = ev["oos_trades"]
        mom_summary[sym] = {"IS": ev["IS"], "OOS": ev["OOS"]}
    mom_comb_oos = portfolio_oos_stats(
        [mom_oos_tr["BTCUSD"], mom_oos_tr["ETHUSD"]],
        assets["BTCUSD"]["split_time"], assets["BTCUSD"]["times"][-1]
    )
    print(f"MOM_H1 Baseline OOS: BTC PF={mom_summary['BTCUSD']['OOS']['pf']} (n={mom_summary['BTCUSD']['OOS']['n']}, {mom_summary['BTCUSD']['OOS']['tpm']}/m, R={mom_summary['BTCUSD']['OOS']['total_r']}), "
          f"ETH PF={mom_summary['ETHUSD']['OOS']['pf']} (n={mom_summary['ETHUSD']['OOS']['n']}, {mom_summary['ETHUSD']['OOS']['tpm']}/m, R={mom_summary['ETHUSD']['OOS']['total_r']}), "
          f"COMB: {mom_comb_oos['tpm']}/m, PF={mom_comb_oos['pf']}, R={mom_comb_oos['total_r']}, DD={mom_comb_oos['max_dd']}, R/DD={mom_comb_oos['r_dd']}")

    specs = build_grid()
    print(f"Running grid of {len(specs)} configs across 4 families...")

    # Cache signals by (fam, tf, sorted ecfg)
    sig_cache = {sym: {} for sym in assets}
    rows = []

    for idx, sp in enumerate(specs):
        ecfg_key = (sp["fam"], sp["tf"], tuple(sorted(sp["ecfg"].items())))
        row = {"id": sp["id"], "fam": sp["fam"], "family_group": sp["family_group"], "tf": sp["tf"], "ecfg": sp["ecfg"], "xcfg": sp["xcfg"]}
        for sym, a in assets.items():
            if ecfg_key not in sig_cache[sym]:
                if sp["fam"] == "A_AGIL_PB":
                    s_arr, c_sl = sig_fam_a(a, **sp["ecfg"]), None
                elif sp["fam"] == "B_DON_SHORT":
                    s_arr, c_sl = sig_fam_b_don(a, **sp["ecfg"]), None
                elif sp["fam"] == "B_SQUEEZE":
                    s_arr, c_sl = sig_fam_b_squeeze(a, **sp["ecfg"]), None
                elif sp["fam"] == "C_SWEEP":
                    s_arr, c_sl = sig_fam_c_sweep(a, tf=sp["tf"], **sp["ecfg"])
                elif sp["fam"] == "D_H1_PB":
                    s_arr, c_sl = sig_fam_d_pb(a, **sp["ecfg"]), None
                sig_cache[sym][ecfg_key] = (s_arr, c_sl)
            s_arr, c_sl = sig_cache[sym][ecfg_key]
            xcfg = sp["xcfg"]
            if sp["tf"] == "M15":
                atr = a["atr_m15"] if xcfg.get("atr_ref", "H1") == "M15" else a["atr_h1_m15"]
                tr = simulate_arrays(a["o"], a["h"], a["l"], a["c"], a["sp"], atr, a["times"], s_arr,
                                     sl_mult=xcfg["sl_mult"], tp_r=xcfg["tp_r"], be_r=xcfg["be_r"], be_buf=0.10,
                                     trail_atr=xcfg["trail_atr"], max_bars=xcfg["max_bars"], spread_mult=1.0,
                                     start_idx=400, custom_sl_arr=c_sl)
            else:
                tr = simulate_arrays(a["h1_o"], a["h1_h"], a["h1_l"], a["h1_c"], a["h1_sp"], a["h1_atr"],
                                     a["h1_times"], s_arr,
                                     sl_mult=xcfg["sl_mult"], tp_r=xcfg["tp_r"], be_r=xcfg["be_r"], be_buf=0.10,
                                     trail_atr=xcfg["trail_atr"], max_bars=xcfg["max_bars"], spread_mult=1.0,
                                     start_idx=150, custom_sl_arr=c_sl)
            ev = eval_split(a, tr, tf=sp["tf"])
            row[sym] = {"IS": ev["IS"], "OOS": ev["OOS"]}

        b_is, b_oos = row["BTCUSD"]["IS"], row["BTCUSD"]["OOS"]
        e_is, e_oos = row["ETHUSD"]["IS"], row["ETHUSD"]["OOS"]
        comb_tpm = round(b_oos["tpm"] + e_oos["tpm"], 2)
        min_is_pf = min(b_is["pf"], e_is["pf"])
        min_oos_pf = min(b_oos["pf"], e_oos["pf"])
        min_oos_n = min(b_oos["n"], e_oos["n"])
        comb_oos_r = round(b_oos["total_r"] + e_oos["total_r"], 2)
        pass_gate = (min_is_pf >= 1.10) and (min_oos_pf >= 1.20) and (min_oos_n >= 40 or comb_tpm >= 25.0) and (min_oos_n >= 20)
        # Composite score for ranking
        score = min_oos_pf * 100.0 + min_is_pf * 30.0 + min(comb_oos_r, 80.0) * 0.5 + min(comb_tpm, 60.0) * 0.25
        row["comb_tpm"] = comb_tpm
        row["min_is_pf"] = min_is_pf
        row["min_oos_pf"] = min_oos_pf
        row["comb_oos_r"] = comb_oos_r
        row["pass_gate"] = pass_gate
        row["score"] = round(score, 3)
        rows.append(row)

    print(f"Grid finished in {time.time() - t0:.1f}s. Total configs: {len(rows)}")

    # Count passes per family
    for fg in ["A", "B", "C", "D"]:
        fg_rows = [r for r in rows if r["family_group"] == fg]
        p_cnt = sum(1 for r in fg_rows if r["pass_gate"])
        best = max(fg_rows, key=lambda r: (r["pass_gate"], r["min_oos_pf"] if r["min_is_pf"] >= 1.0 else 0, r["score"]))
        print(f"  Family {fg}: {p_cnt}/{len(fg_rows)} passed gate | Best: {best['id']} | "
              f"BTC IS/OOS PF={best['BTCUSD']['IS']['pf']}/{best['BTCUSD']['OOS']['pf']} (n={best['BTCUSD']['OOS']['n']}), "
              f"ETH IS/OOS PF={best['ETHUSD']['IS']['pf']}/{best['ETHUSD']['OOS']['pf']} (n={best['ETHUSD']['OOS']['n']}), "
              f"comb_tpm={best['comb_tpm']}, comb_R={best['comb_oos_r']}")

    # Select candidates for deep validation:
    # 1) Best of each of the 4 families
    # 2) Top 3 overall passing candidates (or top 3 overall if fewer pass)
    deep_ids = []
    for fg in ["A", "B", "C", "D"]:
        fg_rows = [r for r in rows if r["family_group"] == fg]
        fg_pass = [r for r in fg_rows if r["pass_gate"]]
        pool = fg_pass if fg_pass else [r for r in fg_rows if r["BTCUSD"]["OOS"]["n"] >= 20 and r["ETHUSD"]["OOS"]["n"] >= 20]
        if not pool:
            pool = fg_rows
        best = max(pool, key=lambda r: (r["pass_gate"], r["min_oos_pf"] + 0.3 * r["min_is_pf"], r["comb_oos_r"]))
        if best["id"] not in deep_ids:
            deep_ids.append(best["id"])

    # Also add Family A comparison: WITH_H4_LIVE vs H1_ONLY best
    a_h4 = [r for r in rows if r["fam"] == "A_AGIL_PB" and r["ecfg"]["gate"] == "WITH_H4_LIVE"]
    if a_h4:
        best_a_h4 = max(a_h4, key=lambda r: (r["min_oos_pf"], r["comb_oos_r"]))
        if best_a_h4["id"] not in deep_ids:
            deep_ids.append(best_a_h4["id"])

    passing_all = sorted([r for r in rows if r["pass_gate"]], key=lambda r: (r["min_oos_pf"] * 0.6 + min(r["comb_tpm"], 60)/60.0 * 0.4, r["comb_oos_r"]), reverse=True)
    for r in passing_all[:4]:
        if r["id"] not in deep_ids:
            deep_ids.append(r["id"])

    print(f"\nRunning deep validation (1.5x/0x spread, 300x perm, plateau, MOM_H1 overlap & portfolio) on {len(deep_ids)} candidates...")
    spec_by_id = {s["id"]: s for s in specs}
    row_by_id = {r["id"]: r for r in rows}

    deep_results = []
    for cid in deep_ids:
        sp = spec_by_id[cid]
        base_row = row_by_id[cid]
        d_out = {
            "id": cid, "fam": sp["fam"], "family_group": sp["family_group"], "tf": sp["tf"],
            "ecfg": sp["ecfg"], "xcfg": sp["xcfg"], "pass_gate": base_row["pass_gate"],
            "assets": {},
        }
        cand_oos_tr = {}
        for sym, a in assets.items():
            sig, c_sl, tr_10 = run_config(a, sp, spread_mult=1.0)
            ev_10 = eval_split(a, tr_10, tf=sp["tf"])
            _, _, tr_15 = run_config(a, sp, spread_mult=1.5)
            ev_15 = eval_split(a, tr_15, tf=sp["tf"])
            _, _, tr_00 = run_config(a, sp, spread_mult=0.0)
            ev_00 = eval_split(a, tr_00, tf=sp["tf"])

            ov_oos = overlap_stats(ev_10["oos_trades"], mom_iv[sym])
            perm = permutation_test(a, sp, sig, c_sl, ev_10["OOS"]["pf"], ev_10["OOS"]["total_r"], n_perm=300, seed=42)
            cand_oos_tr[sym] = ev_10["oos_trades"]

            d_out["assets"][sym] = {
                "IS": ev_10["IS"],
                "OOS": ev_10["OOS"],
                "OOS_15x": ev_15["OOS"],
                "OOS_00x": ev_00["OOS"],
                "overlap_mom_h1": ov_oos,
                "perm_oos": perm,
            }

        # Combined standalone & portfolio with MOM_H1
        cand_comb_oos = portfolio_oos_stats(
            [cand_oos_tr["BTCUSD"], cand_oos_tr["ETHUSD"]],
            assets["BTCUSD"]["split_time"], assets["BTCUSD"]["times"][-1]
        )
        port_comb_oos = portfolio_oos_stats(
            [mom_oos_tr["BTCUSD"], mom_oos_tr["ETHUSD"], cand_oos_tr["BTCUSD"], cand_oos_tr["ETHUSD"]],
            assets["BTCUSD"]["split_time"], assets["BTCUSD"]["times"][-1]
        )
        plateau = neighbor_plateau_check(assets, sp)

        d_out["standalone_comb_oos"] = cand_comb_oos
        d_out["portfolio_mom_plus_cand_oos"] = port_comb_oos
        d_out["plateau"] = plateau
        deep_results.append(d_out)

        b = d_out["assets"]["BTCUSD"]; e = d_out["assets"]["ETHUSD"]
        print(f"  [DEEP] {cid} | pass={d_out['pass_gate']} | "
              f"BTC OOS PF={b['OOS']['pf']} (1.5x={b['OOS_15x']['pf']}, p={b['perm_oos']['p_pf']}, flat={b['overlap_mom_h1']['when_flat_pct']}%) | "
              f"ETH OOS PF={e['OOS']['pf']} (1.5x={e['OOS_15x']['pf']}, p={e['perm_oos']['p_pf']}, flat={e['overlap_mom_h1']['when_flat_pct']}%) | "
              f"Standalone={cand_comb_oos['tpm']}/m PF={cand_comb_oos['pf']} R={cand_comb_oos['total_r']} DD={cand_comb_oos['max_dd']} | "
              f"MOM+Cand={port_comb_oos['tpm']}/m PF={port_comb_oos['pf']} R={port_comb_oos['total_r']} DD={port_comb_oos['max_dd']} R/DD={port_comb_oos['r_dd']} | "
              f"Plateau={plateau['pass_ge_110']}/{plateau['total']}")

    out_path = os.path.join(OUT_DIR, "intradia_4fam_results.json")
    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_s": round(time.time() - t0, 1),
        "total_configs": len(rows),
        "passing_configs": len(passing_all),
        "mom_h1_baseline": {"assets": mom_summary, "combined_oos": mom_comb_oos},
        "family_counts": {
            fg: {
                "total": sum(1 for r in rows if r["family_group"] == fg),
                "passed": sum(1 for r in rows if r["family_group"] == fg and r["pass_gate"]),
            }
            for fg in ["A", "B", "C", "D"]
        },
        "top_25_overall": sorted(rows, key=lambda r: (r["pass_gate"], r["min_oos_pf"], r["comb_oos_r"]), reverse=True)[:25],
        "deep_validation": deep_results,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
    print(f"\nSaved results to {out_path} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
