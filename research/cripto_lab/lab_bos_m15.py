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


def detect_bos_choch_zero_lookahead(h, l, c, atr, pivot_len=3, min_atr_mult=0.35):
    """Exact zero-lookahead replica of mesa/estructura_grafico.py detectar_swings + detectar_bos_choch."""
    n = len(c)
    L = max(2, int(pivot_len))
    ev_dir = np.zeros(n, dtype=np.int8)
    ev_type = np.zeros(n, dtype=np.int8)
    ev_level = np.full(n, np.nan, dtype=np.float64)
    trend_arr = np.zeros(n, dtype=np.int8)

    is_sh = np.ones(n, dtype=bool)
    is_sl = np.ones(n, dtype=bool)
    is_sh[:L] = False; is_sh[n - L:] = False
    is_sl[:L] = False; is_sl[n - L:] = False
    for j in range(1, L + 1):
        is_sh[L:n - L] &= (h[L:n - L] > h[L - j:n - L - j]) & (h[L:n - L] >= h[L + j:n - L + j])
        is_sl[L:n - L] &= (l[L:n - L] < l[L - j:n - L - j]) & (l[L:n - L] <= l[L + j:n - L + j])

    last_sw_kind = 0
    last_sw_px = 0.0
    hi_px = np.nan
    lo_px = np.nan
    hi_broken = True
    lo_broken = True
    trend = 0

    for k in range(2 * L, n):
        pv = k - L
        if is_sh[pv]:
            px = h[pv]
            min_move = atr[pv] * min_atr_mult
            accepted = False
            if last_sw_kind == 0:
                last_sw_kind = 1; last_sw_px = px; accepted = True
            elif last_sw_kind == 1:
                if px >= last_sw_px:
                    last_sw_px = px; accepted = True
            else:
                if abs(px - last_sw_px) >= min_move:
                    last_sw_kind = 1; last_sw_px = px; accepted = True
            if accepted:
                hi_px = px
                hi_broken = False

        if is_sl[pv]:
            px = l[pv]
            min_move = atr[pv] * min_atr_mult
            accepted = False
            if last_sw_kind == 0:
                last_sw_kind = -1; last_sw_px = px; accepted = True
            elif last_sw_kind == -1:
                if px <= last_sw_px:
                    last_sw_px = px; accepted = True
            else:
                if abs(px - last_sw_px) >= min_move:
                    last_sw_kind = -1; last_sw_px = px; accepted = True
            if accepted:
                lo_px = px
                lo_broken = False

        ck = c[k]
        if (not hi_broken) and ck > hi_px:
            hi_broken = True
            ev_dir[k] = 1
            ev_type[k] = 2 if trend < 0 else 1
            ev_level[k] = hi_px
            trend = 1
        elif (not lo_broken) and ck < lo_px:
            lo_broken = True
            ev_dir[k] = -1
            ev_type[k] = 2 if trend > 0 else 1
            ev_level[k] = lo_px
            trend = -1

        trend_arr[k] = trend

    return ev_dir, ev_type, ev_level, trend_arr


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
    ema20_m15 = sc.ewm(span=20, adjust=False).mean().values
    ema50_m15 = sc.ewm(span=50, adjust=False).mean().values
    sesgo_m15 = np.where((c > ema20_m15) & (ema20_m15 > ema50_m15), 1,
                np.where((c < ema20_m15) & (ema20_m15 < ema50_m15), -1, 0)).astype(np.int8)

    df_idx = df[["time", "open", "high", "low", "close"]].set_index("time")
    m15_close_ts = df_idx.index + pd.Timedelta(minutes=15)

    h1 = df_idx.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    h1_c = h1["close"].values.astype(np.float64)
    h1_h = h1["high"].values.astype(np.float64)
    h1_l = h1["low"].values.astype(np.float64)
    h1["atr14"] = calc_atr(h1_h, h1_l, h1_c, 14)
    h1["ema20"] = h1["close"].ewm(span=20, adjust=False).mean()
    h1["ema50"] = h1["close"].ewm(span=50, adjust=False).mean()
    h1["ema100"] = h1["close"].ewm(span=100, adjust=False).mean()
    _, _, _, h1_smc_tr = detect_bos_choch_zero_lookahead(h1_h, h1_l, h1_c, h1["atr14"].values, pivot_len=3, min_atr_mult=0.35)
    h1["smc_trend"] = h1_smc_tr
    h1["sesgo_rapido"] = np.where((h1["close"] > h1["ema20"]) & (h1["ema20"] > h1["ema50"]), 1,
                         np.where((h1["close"] < h1["ema20"]) & (h1["ema20"] < h1["ema50"]), -1, 0))
    h1["sesgo_ema50_100"] = np.where((h1["close"] > h1["ema50"]) & (h1["ema50"] > h1["ema100"]), 1,
                            np.where((h1["close"] < h1["ema50"]) & (h1["ema50"] < h1["ema100"]), -1, 0))
    h1["sesgo_ema100"] = np.where(h1["close"] > h1["ema100"], 1, np.where(h1["close"] < h1["ema100"], -1, 0))

    h1_by_close = h1[["atr14", "sesgo_rapido", "sesgo_ema50_100", "sesgo_ema100", "smc_trend"]].copy()
    h1_by_close.index = h1_by_close.index + pd.Timedelta(hours=1)
    h1_aligned = h1_by_close.reindex(m15_close_ts, method="ffill")

    h4 = df_idx.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    h4_c = h4["close"].values.astype(np.float64)
    h4_h = h4["high"].values.astype(np.float64)
    h4_l = h4["low"].values.astype(np.float64)
    h4["ema20"] = h4["close"].ewm(span=20, adjust=False).mean()
    h4["ema50"] = h4["close"].ewm(span=50, adjust=False).mean()
    h4["adx14"] = calc_adx(h4_h, h4_l, h4_c, 14)
    h4["h4_dir"] = np.where((h4["adx14"] >= 20.0) & (h4["ema20"] > h4["ema50"]), 1,
                   np.where((h4["adx14"] >= 20.0) & (h4["ema20"] < h4["ema50"]), -1, 0))
    h4_by_close = h4[["h4_dir"]].copy()
    h4_by_close.index = h4_by_close.index + pd.Timedelta(hours=4)
    h4_aligned = h4_by_close.reindex(m15_close_ts, method="ffill")

    bos_cache = {}
    for pl in [2, 3, 4]:
        bos_cache[pl] = detect_bos_choch_zero_lookahead(h, l, c, atr_m15, pivot_len=pl, min_atr_mult=0.35)

    split_idx = int(n * 0.60)
    split_time = times[split_idx]

    return {
        "name": name, "n": n, "h1_bars": len(h1), "times": times,
        "split_idx": split_idx, "split_time": split_time,
        "o": o, "h": h, "l": l, "c": c, "sp": sp,
        "atr_m15": atr_m15,
        "atr_h1": h1_aligned["atr14"].fillna(0.0).values.astype(np.float64),
        "sesgo_m15": sesgo_m15,
        "h1_rapido": h1_aligned["sesgo_rapido"].fillna(0).values.astype(np.int8),
        "h1_ema50_100": h1_aligned["sesgo_ema50_100"].fillna(0).values.astype(np.int8),
        "h1_ema100": h1_aligned["sesgo_ema100"].fillna(0).values.astype(np.int8),
        "h1_smc": h1_aligned["smc_trend"].fillna(0).values.astype(np.int8),
        "h4_dir": h4_aligned["h4_dir"].fillna(0).values.astype(np.int8),
        "bos_cache": bos_cache, "h1_df": h1,
    }


def build_signals_direct(asset, pivot_len=3, allow_choch=True, h1_bias_key="h1_rapido",
                         req_m15_sesgo=False, req_h4=False, max_chase_atr=2.0, side_mode="BOTH"):
    ev_dir, ev_type, ev_level, _ = asset["bos_cache"][pivot_len]
    h1_b = asset[h1_bias_key]
    m15_b = asset["sesgo_m15"]
    h4_b = asset["h4_dir"]
    c = asset["c"]
    atr = asset["atr_m15"]

    sig = np.zeros(asset["n"], dtype=np.int8)
    valid = (ev_dir != 0)
    if not allow_choch:
        valid &= (ev_type == 1)
    valid &= (ev_dir == h1_b)
    if req_m15_sesgo:
        valid &= (ev_dir == m15_b)
    if req_h4:
        valid &= (ev_dir == h4_b)
    if max_chase_atr is not None and max_chase_atr > 0:
        chase = ((c - ev_level) * ev_dir) / np.where(atr > 0, atr, 1e-9)
        valid &= np.isfinite(chase) & (chase <= max_chase_atr)
    if side_mode == "LONG":
        valid &= (ev_dir == 1)
    elif side_mode == "SHORT":
        valid &= (ev_dir == -1)

    sig[valid] = ev_dir[valid]
    return sig


def build_signals_retest(asset, pivot_len=3, allow_choch=True, h1_bias_key="h1_rapido",
                         req_h4=False, wait_bars=16, zone_atr=0.35, side_mode="BOTH"):
    ev_dir, ev_type, ev_level, _ = asset["bos_cache"][pivot_len]
    h1_b = asset[h1_bias_key]
    h4_b = asset["h4_dir"]
    o, h, l, c, atr = asset["o"], asset["h"], asset["l"], asset["c"], asset["atr_m15"]
    n = asset["n"]

    sig = np.zeros(n, dtype=np.int8)
    pend_dir = 0
    pend_lvl = 0.0
    pend_exp = -1

    for k in range(300, n):
        d = ev_dir[k]
        if d != 0 and (allow_choch or ev_type[k] == 1):
            if d == h1_b[k] and ((not req_h4) or d == h4_b[k]):
                if side_mode == "BOTH" or (side_mode == "LONG" and d == 1) or (side_mode == "SHORT" and d == -1):
                    pend_dir = int(d)
                    pend_lvl = ev_level[k]
                    pend_exp = k + wait_bars
                    continue

        if pend_dir != 0:
            if k > pend_exp or h1_b[k] != pend_dir:
                pend_dir = 0
                continue
            if req_h4 and h4_b[k] != pend_dir:
                continue
            a = atr[k]
            if a <= 0:
                continue
            tol = zone_atr * a
            if pend_dir == 1:
                if l[k] <= pend_lvl + tol and l[k] >= pend_lvl - 1.5 * a and c[k] > pend_lvl and c[k] > o[k]:
                    sig[k] = 1
                    pend_dir = 0
            else:
                if h[k] >= pend_lvl - tol and h[k] <= pend_lvl + 1.5 * a and c[k] < pend_lvl and c[k] < o[k]:
                    sig[k] = -1
                    pend_dir = 0
    return sig


def simulate(asset, sig_arr, atr_ref="M15", sl_mult=2.0, tp_r=2.0, be_r=0.0, be_buf=0.10,
             trail_atr=0.0, max_bars=192, spread_mult=1.0, start_idx=400):
    o, h, l, c, sp = asset["o"], asset["h"], asset["l"], asset["c"], asset["sp"]
    atr = asset["atr_m15"] if atr_ref == "M15" else asset["atr_h1"]
    times = asset["times"]
    n = asset["n"]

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
            sl = entry - sl_mult * a
            risk = entry - sl
        else:
            entry = o[ent_idx]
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
        "n": int(n), "tpm": round(n / months, 2),
        "wr": round(float((rs > 0).mean() * 100.0), 2),
        "pf": round(pf, 3), "total_r": round(tot_r, 2),
        "avg_r": round(float(rs.mean()), 4), "max_dd": round(max_dd, 2),
        "r_dd": round(tot_r / max_dd, 2) if max_dd > 1e-9 else 0.0,
        "golazos_3r": int((rs >= 3.0).sum()),
    }


def eval_split(asset, trades):
    sp_t = asset["split_time"]
    is_tr = [t for t in trades if t[5] < sp_t]
    oos_tr = [t for t in trades if t[5] >= sp_t]
    return {
        "IS": summarize_trades(is_tr, asset["times"][400], sp_t),
        "OOS": summarize_trades(oos_tr, sp_t, asset["times"][-1]),
        "ALL": summarize_trades(trades, asset["times"][400], asset["times"][-1]),
        "is_trades": is_tr, "oos_trades": oos_tr,
    }


def simulate_mom_h1_intervals(asset):
    h1 = asset["h1_df"].copy()
    df_m15_sp = pd.Series(asset["sp"], index=pd.DatetimeIndex(asset["times"])).resample("1h").median().reindex(h1.index).ffill().bfill()
    o = h1["open"].values.astype(np.float64)
    h = h1["high"].values.astype(np.float64)
    l = h1["low"].values.astype(np.float64)
    c = h1["close"].values.astype(np.float64)
    sp = df_m15_sp.values.astype(np.float64)
    atr = h1["atr14"].values.astype(np.float64)
    ema100 = h1["ema100"].values.astype(np.float64)
    don_h = pd.Series(h).rolling(30).max().shift(1).values
    don_l = pd.Series(l).rolling(30).min().shift(1).values
    times = h1.index.values
    n = len(c)

    sig = np.zeros(n, dtype=np.int8)
    for i in range(120, n):
        a = atr[i]
        if not np.isfinite(a) or a <= 0 or not np.isfinite(don_h[i]):
            continue
        if c[i] > don_h[i] and c[i] > ema100[i] and (c[i] - don_h[i]) / a <= 2.0:
            sig[i] = 1
        elif c[i] < don_l[i] and c[i] < ema100[i] and (don_l[i] - c[i]) / a <= 2.0:
            sig[i] = -1

    intervals = []
    i = 120
    while i < n - 2:
        s = int(sig[i])
        if s == 0: i += 1; continue
        ent_idx = i + 1; a = atr[i]; sp_ent = sp[ent_idx]
        entry = o[ent_idx] + sp_ent if s == 1 else o[ent_idx]
        risk = 2.2 * a
        if risk < 4.0 * sp_ent: i += 1; continue
        cur_sl = entry - risk if s == 1 else entry + risk
        tp = entry + 12.0 * risk if s == 1 else entry - 12.0 * risk
        be_done = False; best_fav = entry
        exit_idx = min(ent_idx + 168, n - 1)
        for j in range(ent_idx, min(ent_idx + 169, n)):
            if s == 1:
                if l[j] <= cur_sl or h[j] >= tp: exit_idx = j; break
                if h[j] > best_fav: best_fav = h[j]
                if (not be_done) and (best_fav - entry) / risk >= 1.5:
                    cur_sl = max(cur_sl, entry + 0.10 * risk); be_done = True
                tr_sl = best_fav - 6.0 * a
                if tr_sl > cur_sl: cur_sl = tr_sl
            else:
                ask_h = h[j] + sp[j]; ask_l = l[j] + sp[j]
                if ask_h >= cur_sl or ask_l <= tp: exit_idx = j; break
                if ask_l < best_fav: best_fav = ask_l
                if (not be_done) and (entry - best_fav) / risk >= 1.5:
                    cur_sl = min(cur_sl, entry - 0.10 * risk); be_done = True
                tr_sl = best_fav + 6.0 * a
                if tr_sl < cur_sl: cur_sl = tr_sl
        intervals.append((times[ent_idx], times[exit_idx]))
        i = exit_idx + 1
    return intervals


def simulate_agil_intervals(asset):
    h, l, c, atr = asset["h"], asset["l"], asset["c"], asset["atr_m15"]
    h4 = asset["h4_dir"]
    don_h = pd.Series(h).rolling(20).max().shift(1).values
    don_l = pd.Series(l).rolling(20).min().shift(1).values
    sig = np.zeros(asset["n"], dtype=np.int8)
    buy = (c > don_h) & (h4 == 1) & ((c - don_h) <= 2.0 * atr)
    sell = (c < don_l) & (h4 == -1) & ((don_l - c) <= 2.0 * atr)
    sig[buy] = 1; sig[sell] = -1
    tr = simulate(asset, sig, atr_ref="M15", sl_mult=2.0, tp_r=8.0, be_r=1.5, be_buf=0.10, trail_atr=4.0, max_bars=192)
    return [(t[5], t[6]) for t in tr]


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


def permutation_test(asset, sig_arr, exit_cfg, obs_oos_pf, obs_oos_r, n_perm=300, seed=42):
    rng = np.random.default_rng(seed)
    sp_idx = asset["split_idx"]
    oos_sig = sig_arr[sp_idx:]
    n_buy = int((oos_sig == 1).sum())
    n_sell = int((oos_sig == -1).sum())
    n_oos = asset["n"] - sp_idx - 2
    if n_buy + n_sell < 10 or n_oos <= n_buy + n_sell:
        return {"p_pf": 1.0, "p_r": 1.0, "n_perm": 0}
    ge_pf = 0; ge_r = 0; pfs = []; tot_rs = []
    for _ in range(n_perm):
        perm_sig = np.zeros(asset["n"], dtype=np.int8)
        idxs = rng.choice(n_oos, size=n_buy + n_sell, replace=False) + sp_idx
        perm_sig[idxs[:n_buy]] = 1
        perm_sig[idxs[n_buy:]] = -1
        tr = simulate(asset, perm_sig, start_idx=sp_idx, **exit_cfg)
        st = summarize_trades(tr, asset["split_time"], asset["times"][-1])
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


def main():
    t0 = time.time()
    print("Loading datasets...")
    btc_df = load_m15(os.path.join(DATA_DIR, "btcusd_m15_largo.csv"), spread_floor=30.0)
    eth_df = load_m15(os.path.join(OUT_DIR, "ethusd_m15_binance_xmspread.csv"), spread_floor=2.0)

    assets = {
        "BTCUSD": prepare_asset(btc_df, "BTCUSD"),
        "ETHUSD": prepare_asset(eth_df, "ETHUSD"),
    }

    for k, a in assets.items():
        sp_med = float(np.median(a["sp"]))
        print(f"  {k}: M15={a['n']} bars, H1={a['h1_bars']} bars | "
              f"IS={pd.Timestamp(a['times'][400])}..{pd.Timestamp(a['split_time'])} | "
              f"OOS={pd.Timestamp(a['split_time'])}..{pd.Timestamp(a['times'][-1])} | "
              f"spread_med=USD {sp_med:.2f}")

    entry_specs = [
        ("BASE_DIRECT_H1RAP_BOSCH",   dict(kind="direct", pivot_len=3, allow_choch=True,  h1_bias_key="h1_rapido",    req_m15_sesgo=False, req_h4=False, max_chase_atr=2.0, side_mode="BOTH")),
        ("BASE_DIRECT_H1RAP_BOSONLY", dict(kind="direct", pivot_len=3, allow_choch=False, h1_bias_key="h1_rapido",    req_m15_sesgo=False, req_h4=False, max_chase_atr=2.0, side_mode="BOTH")),
        ("PLAN_EXACT_H1RAP_M15SESGO", dict(kind="direct", pivot_len=3, allow_choch=True,  h1_bias_key="h1_rapido",    req_m15_sesgo=True,  req_h4=False, max_chase_atr=2.0, side_mode="BOTH")),
        ("DIRECT_H1RAP_CHASE_25",     dict(kind="direct", pivot_len=3, allow_choch=True,  h1_bias_key="h1_rapido",    req_m15_sesgo=False, req_h4=False, max_chase_atr=2.5, side_mode="BOTH")),
        ("DIRECT_H1RAP_WITH_H4",      dict(kind="direct", pivot_len=3, allow_choch=True,  h1_bias_key="h1_rapido",    req_m15_sesgo=False, req_h4=True,  max_chase_atr=2.0, side_mode="BOTH")),
        ("DIRECT_H1_EMA50_100",       dict(kind="direct", pivot_len=3, allow_choch=True,  h1_bias_key="h1_ema50_100", req_m15_sesgo=False, req_h4=False, max_chase_atr=2.0, side_mode="BOTH")),
        ("DIRECT_H1_EMA100",          dict(kind="direct", pivot_len=3, allow_choch=True,  h1_bias_key="h1_ema100",    req_m15_sesgo=False, req_h4=False, max_chase_atr=2.0, side_mode="BOTH")),
        ("DIRECT_H1_SMC",             dict(kind="direct", pivot_len=3, allow_choch=True,  h1_bias_key="h1_smc",       req_m15_sesgo=False, req_h4=False, max_chase_atr=2.0, side_mode="BOTH")),
        ("DIRECT_H1RAP_LONG_ONLY",    dict(kind="direct", pivot_len=3, allow_choch=True,  h1_bias_key="h1_rapido",    req_m15_sesgo=False, req_h4=False, max_chase_atr=2.0, side_mode="LONG")),
        ("DIRECT_H1EMA100_LONG_ONLY", dict(kind="direct", pivot_len=3, allow_choch=True,  h1_bias_key="h1_ema100",    req_m15_sesgo=False, req_h4=False, max_chase_atr=2.0, side_mode="LONG")),
        ("RETEST_H1RAP_W16",          dict(kind="retest", pivot_len=3, allow_choch=True,  h1_bias_key="h1_rapido",    req_h4=False, wait_bars=16, zone_atr=0.35, side_mode="BOTH")),
        ("RETEST_H1RAP_WITH_H4",      dict(kind="retest", pivot_len=3, allow_choch=True,  h1_bias_key="h1_rapido",    req_h4=True,  wait_bars=16, zone_atr=0.35, side_mode="BOTH")),
        ("RETEST_H1EMA50_100",        dict(kind="retest", pivot_len=3, allow_choch=True,  h1_bias_key="h1_ema50_100", req_h4=False, wait_bars=16, zone_atr=0.35, side_mode="BOTH")),
        ("RETEST_H1SMC",              dict(kind="retest", pivot_len=3, allow_choch=True,  h1_bias_key="h1_smc",       req_h4=False, wait_bars=16, zone_atr=0.35, side_mode="BOTH")),
        ("RETEST_H1RAP_LONG_ONLY",    dict(kind="retest", pivot_len=3, allow_choch=True,  h1_bias_key="h1_rapido",    req_h4=False, wait_bars=16, zone_atr=0.35, side_mode="LONG")),
    ]

    exit_specs = [
        ("FIX_M15_2R",  dict(atr_ref="M15", sl_mult=2.0, tp_r=2.0,  be_r=0.0, be_buf=0.10, trail_atr=0.0, max_bars=192)),
        ("FIX_M15_3R",  dict(atr_ref="M15", sl_mult=2.0, tp_r=3.0,  be_r=0.0, be_buf=0.10, trail_atr=0.0, max_bars=288)),
        ("FIX_H1_2R",   dict(atr_ref="H1",  sl_mult=1.5, tp_r=2.0,  be_r=0.0, be_buf=0.10, trail_atr=0.0, max_bars=192)),
        ("FIX_H1_3R",   dict(atr_ref="H1",  sl_mult=1.5, tp_r=3.0,  be_r=0.0, be_buf=0.10, trail_atr=0.0, max_bars=288)),
        ("RUN_M15_20",  dict(atr_ref="M15", sl_mult=2.0, tp_r=10.0, be_r=1.5, be_buf=0.10, trail_atr=4.5, max_bars=288)),
        ("RUN_H1_10",   dict(atr_ref="H1",  sl_mult=1.0, tp_r=10.0, be_r=1.5, be_buf=0.10, trail_atr=3.0, max_bars=288)),
        ("RUN_H1_15",   dict(atr_ref="H1",  sl_mult=1.5, tp_r=10.0, be_r=1.5, be_buf=0.10, trail_atr=4.5, max_bars=288)),
        ("RUN_H1_20",   dict(atr_ref="H1",  sl_mult=2.0, tp_r=12.0, be_r=1.5, be_buf=0.10, trail_atr=6.0, max_bars=288)),
    ]

    results = []
    print(f"Running grid: {len(entry_specs)} entries x {len(exit_specs)} exits = {len(entry_specs)*len(exit_specs)} configs per asset...")

    sig_cache = {sym: {} for sym in assets}
    for ename, ecfg in entry_specs:
        cfg_copy = dict(ecfg)
        kind = cfg_copy.pop("kind")
        for sym, asset in assets.items():
            if kind == "direct":
                sig_cache[sym][ename] = build_signals_direct(asset, **cfg_copy)
            else:
                sig_cache[sym][ename] = build_signals_retest(asset, **cfg_copy)

    for ename, ecfg in entry_specs:
        for xname, xcfg in exit_specs:
            row = {"entry": ename, "exit": xname, "ecfg": ecfg, "xcfg": xcfg}
            for sym, asset in assets.items():
                sig = sig_cache[sym][ename]
                tr_base = simulate(asset, sig, spread_mult=1.0, **xcfg)
                ev_base = eval_split(asset, tr_base)
                tr_15 = simulate(asset, sig, spread_mult=1.5, **xcfg)
                ev_15 = eval_split(asset, tr_15)
                row[sym] = {
                    "IS": ev_base["IS"], "OOS": ev_base["OOS"], "ALL": ev_base["ALL"],
                    "OOS_15x": ev_15["OOS"], "IS_15x": ev_15["IS"],
                }
            row["min_oos_pf"] = min(row["BTCUSD"]["OOS"]["pf"], row["ETHUSD"]["OOS"]["pf"])
            row["avg_oos_pf"] = round(0.5 * (row["BTCUSD"]["OOS"]["pf"] + row["ETHUSD"]["OOS"]["pf"]), 3)
            row["both_pass"] = (
                row["BTCUSD"]["OOS"]["pf"] >= 1.25 and row["BTCUSD"]["OOS"]["n"] >= 40 and
                row["ETHUSD"]["OOS"]["pf"] >= 1.25 and row["ETHUSD"]["OOS"]["n"] >= 40
            )
            results.append(row)

    results_sorted = sorted(results, key=lambda r: (r["min_oos_pf"], r["avg_oos_pf"]), reverse=True)

    print("\n=== TOP 15 CONFIGS BY MIN(BTC OOS PF, ETH OOS PF) ===")
    for r in results_sorted[:15]:
        b, e = r["BTCUSD"], r["ETHUSD"]
        print(f"{r['entry']:26s} | {r['exit']:10s} | "
              f"BTC IS:{b['IS']['pf']:.3f}({b['IS']['n']}) OOS:{b['OOS']['pf']:.3f}({b['OOS']['n']}, {b['OOS']['total_r']:+.1f}R, 1.5x:{b['OOS_15x']['pf']:.3f}) | "
              f"ETH IS:{e['IS']['pf']:.3f}({e['IS']['n']}) OOS:{e['OOS']['pf']:.3f}({e['OOS']['n']}, {e['OOS']['total_r']:+.1f}R, 1.5x:{e['OOS_15x']['pf']:.3f})")

    for sym in ["BTCUSD", "ETHUSD"]:
        top_sym = sorted([r for r in results if r[sym]["OOS"]["n"] >= 40], key=lambda r: r[sym]["OOS"]["pf"], reverse=True)[:5]
        print(f"\n=== TOP 5 FOR {sym} (OOS n >= 40) ===")
        for r in top_sym:
            s = r[sym]
            print(f"{r['entry']:26s} | {r['exit']:10s} | IS PF={s['IS']['pf']:.3f} ({s['IS']['n']}t, {s['IS']['total_r']:+.1f}R) | "
                  f"OOS PF={s['OOS']['pf']:.3f} ({s['OOS']['n']}t, {s['OOS']['tpm']}/m, WR={s['OOS']['wr']}%, {s['OOS']['total_r']:+.1f}R, DD={s['OOS']['max_dd']}R, G3R={s['OOS']['golazos_3r']}, 1.5x PF={s['OOS_15x']['pf']:.3f})")

    print("\n=== DIAGNOSTIC: SPREAD SENSITIVITY ON BASELINE (BASE_DIRECT_H1RAP_BOSCH) ===")
    base_diag = {}
    for xname in ["FIX_H1_2R", "RUN_M15_20", "RUN_H1_15"]:
        xcfg = dict([x for x in exit_specs if x[0] == xname][0][1])
        base_diag[xname] = {}
        for sym, asset in assets.items():
            sig = sig_cache[sym]["BASE_DIRECT_H1RAP_BOSCH"]
            row_d = {}
            for sm_lbl, sm in [("0.0x", 0.0), ("0.5x", 0.5), ("1.0x", 1.0), ("1.5x", 1.5)]:
                tr = simulate(asset, sig, spread_mult=sm, **xcfg)
                ev = eval_split(asset, tr)
                row_d[sm_lbl] = {"IS_pf": ev["IS"]["pf"], "OOS_pf": ev["OOS"]["pf"], "OOS_r": ev["OOS"]["total_r"], "OOS_n": ev["OOS"]["n"]}
            base_diag[xname][sym] = row_d
            print(f"  {sym} {xname}: " + " | ".join(f"{k}: IS={v['IS_pf']:.3f} OOS={v['OOS_pf']:.3f} ({v['OOS_r']:+.1f}R)" for k, v in row_d.items()))

    mom_ints = {sym: simulate_mom_h1_intervals(a) for sym, a in assets.items()}
    agil_ints = {sym: simulate_agil_intervals(a) for sym, a in assets.items()}

    top_cand = results_sorted[0]
    print(f"\n=== DEEP VALIDATION ON BEST JOINT CANDIDATE: {top_cand['entry']} + {top_cand['exit']} ===")
    val_out = {"candidate": f"{top_cand['entry']} + {top_cand['exit']}", "overlap": {}, "permutation": {}, "plateau": {}}

    for sym, asset in assets.items():
        sig = sig_cache[sym][top_cand["entry"]]
        tr = simulate(asset, sig, spread_mult=1.0, **top_cand["xcfg"])
        ev = eval_split(asset, tr)
        ov_mom = overlap_stats(ev["oos_trades"], mom_ints[sym])
        ov_agil = overlap_stats(ev["oos_trades"], agil_ints[sym])
        perm = permutation_test(asset, sig, top_cand["xcfg"], ev["OOS"]["pf"], ev["OOS"]["total_r"], n_perm=300)
        val_out["overlap"][sym] = {"vs_MOM_H1": ov_mom, "vs_AGIL": ov_agil}
        val_out["permutation"][sym] = perm
        print(f"  {sym} Overlap OOS: flat vs MOM_H1={ov_mom['when_flat_pct']}% | flat vs AGIL={ov_agil['when_flat_pct']}%")
        print(f"  {sym} Permutation OOS (300x): obs PF={ev['OOS']['pf']} (rand med={perm['rand_pf_med']}, p={perm['p_pf']}) | obs R={ev['OOS']['total_r']} (rand med={perm['rand_r_med']}, p={perm['p_r']})")

    ecfg_base = dict(top_cand["ecfg"])
    kind_base = ecfg_base.pop("kind")
    xcfg_base = dict(top_cand["xcfg"])
    sl0 = xcfg_base["sl_mult"]
    sl_grid = sorted(set([round(sl0 * 0.85, 2), sl0, round(sl0 * 1.15, 2)]))
    pl_grid = [2, 3, 4]
    plat_total = 0; plat_btc_pos = 0; plat_eth_pos = 0; plat_both_pos = 0; plat_rows = []
    for pl in pl_grid:
        for slm in sl_grid:
            ec = dict(ecfg_base); ec["pivot_len"] = pl
            xc = dict(xcfg_base); xc["sl_mult"] = slm
            pfs = {}
            for sym, asset in assets.items():
                sig = build_signals_direct(asset, **ec) if kind_base == "direct" else build_signals_retest(asset, **ec)
                tr = simulate(asset, sig, spread_mult=1.0, **xc)
                ev = eval_split(asset, tr)
                pfs[sym] = (ev["IS"]["pf"], ev["OOS"]["pf"], ev["OOS"]["n"], ev["OOS"]["total_r"])
            plat_total += 1
            if pfs["BTCUSD"][1] > 1.0: plat_btc_pos += 1
            if pfs["ETHUSD"][1] > 1.0: plat_eth_pos += 1
            if pfs["BTCUSD"][1] > 1.0 and pfs["ETHUSD"][1] > 1.0: plat_both_pos += 1
            plat_rows.append({"pivot_len": pl, "sl_mult": slm, "BTC": pfs["BTCUSD"], "ETH": pfs["ETHUSD"]})

    val_out["plateau"] = {
        "total": plat_total, "btc_oos_pf_gt1": plat_btc_pos, "eth_oos_pf_gt1": plat_eth_pos,
        "both_oos_pf_gt1": plat_both_pos, "both_pct": round(plat_both_pos / plat_total * 100.0, 1), "rows": plat_rows,
    }
    print(f"  Plateau ({plat_total} neighbors): BTC OOS PF>1: {plat_btc_pos}/{plat_total} | ETH OOS PF>1: {plat_eth_pos}/{plat_total} | Both: {plat_both_pos}/{plat_total} ({val_out['plateau']['both_pct']}%)")

    n_grid = len(results)
    n_btc_oos_pos = sum(1 for r in results if r["BTCUSD"]["OOS"]["pf"] > 1.0 and r["BTCUSD"]["OOS"]["n"] >= 40)
    n_eth_oos_pos = sum(1 for r in results if r["ETHUSD"]["OOS"]["pf"] > 1.0 and r["ETHUSD"]["OOS"]["n"] >= 40)
    n_both_pos = sum(1 for r in results if r["BTCUSD"]["OOS"]["pf"] > 1.0 and r["ETHUSD"]["OOS"]["pf"] > 1.0 and r["BTCUSD"]["OOS"]["n"] >= 40 and r["ETHUSD"]["OOS"]["n"] >= 40)
    n_both_125 = sum(1 for r in results if r["both_pass"])
    print(f"\n=== GRID SUMMARY ({n_grid} configs) ===")
    print(f"  BTC OOS PF>1 (n>=40): {n_btc_oos_pos}/{n_grid}")
    print(f"  ETH OOS PF>1 (n>=40): {n_eth_oos_pos}/{n_grid}")
    print(f"  BOTH OOS PF>1 (n>=40): {n_both_pos}/{n_grid}")
    print(f"  BOTH OOS PF>=1.25 (n>=40): {n_both_125}/{n_grid}")

    payload = {
        "meta": {
            "elapsed_sec": round(time.time() - t0, 1),
            "datasets": {
                k: {
                    "m15_bars": a["n"], "h1_bars": a["h1_bars"],
                    "start": str(pd.Timestamp(a["times"][0])),
                    "split": str(pd.Timestamp(a["split_time"])),
                    "end": str(pd.Timestamp(a["times"][-1])),
                    "spread_med_usd": round(float(np.median(a["sp"])), 2),
                    "spread_min_usd": round(float(np.min(a["sp"])), 2),
                } for k, a in assets.items()
            },
            "grid_summary": {
                "total_configs": n_grid, "btc_oos_pf_gt1": n_btc_oos_pos,
                "eth_oos_pf_gt1": n_eth_oos_pos, "both_oos_pf_gt1": n_both_pos, "both_oos_pf_ge125": n_both_125,
            },
        },
        "baseline_spread_diagnostic": base_diag,
        "deep_validation": val_out,
        "top20_joint": results_sorted[:20],
        "all_results": results,
    }
    out_json = os.path.join(OUT_DIR, "bos_m15_results.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
    print(f"\nSaved {out_json} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()