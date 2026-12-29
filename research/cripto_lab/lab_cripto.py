
import os, json, math
import numpy as np
import pandas as pd

REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
DATA_DIR = os.path.join(REPO, "data")
OUT_DIR = os.path.join(REPO, "research", "cripto_lab")
os.makedirs(OUT_DIR, exist_ok=True)

def load_data(fn, start_date="2021-01-01", end_date="2026-12-06", spread_floor=30.0):
    df = pd.read_csv(os.path.join(DATA_DIR, fn))
    df["time"] = pd.to_datetime(df["time"])
    df = df[(df["time"] >= start_date) & (df["time"] <= end_date)].reset_index(drop=True)
    df["spread_usd"] = np.maximum(df["spread"].values * 0.01, spread_floor)
    return df

def calc_indicators(df):
    o = df["open"].values.astype(np.float64)
    h = df["high"].values.astype(np.float64)
    l = df["low"].values.astype(np.float64)
    c = df["close"].values.astype(np.float64)
    sp = df["spread_usd"].values.astype(np.float64)
    n = len(c)

    # True Range & ATR(14), ATR(50)
    prev_c = np.roll(c, 1); prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    atr14 = pd.Series(tr).ewm(alpha=1/14, adjust=False).mean().values
    atr50 = pd.Series(tr).ewm(alpha=1/50, adjust=False).mean().values

    # EMAs
    s_c = pd.Series(c)
    ema20 = s_c.ewm(span=20, adjust=False).mean().values
    ema50 = s_c.ewm(span=50, adjust=False).mean().values
    ema100 = s_c.ewm(span=100, adjust=False).mean().values
    ema200 = s_c.ewm(span=200, adjust=False).mean().values

    # ADX(14)
    up_move = h - np.roll(h, 1); up_move[0] = 0.0
    dn_move = np.roll(l, 1) - l; dn_move[0] = 0.0
    plus_dm = np.where((up_move > dn_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((dn_move > up_move) & (dn_move > 0), dn_move, 0.0)
    sm_tr = pd.Series(tr).ewm(alpha=1/14, adjust=False).mean().values
    sm_pdm = pd.Series(plus_dm).ewm(alpha=1/14, adjust=False).mean().values
    sm_mdm = pd.Series(minus_dm).ewm(alpha=1/14, adjust=False).mean().values
    pdi = 100.0 * sm_pdm / np.where(sm_tr > 0, sm_tr, 1e-9)
    mdi = 100.0 * sm_mdm / np.where(sm_tr > 0, sm_tr, 1e-9)
    dx = 100.0 * np.abs(pdi - mdi) / np.where((pdi + mdi) > 0, pdi + mdi, 1e-9)
    adx14 = pd.Series(dx).ewm(alpha=1/14, adjust=False).mean().values

    # BB(20, 2.0)
    bb_mid = s_c.rolling(20).mean().values
    bb_std = s_c.rolling(20).std(ddof=0).values
    bb_up = bb_mid + 2.0 * bb_std
    bb_dn = bb_mid - 2.0 * bb_std
    bb_width = (bb_up - bb_dn) / np.where(bb_mid > 0, bb_mid, 1e-9)
    bb_w_pct = pd.Series(bb_width).rolling(100).rank(pct=True).values

    # Donchian highs/lows (shifted by 1 so bar i compares against prior N bars!)
    s_h = pd.Series(h)
    s_l = pd.Series(l)
    don_h = {}
    don_l = {}
    for w in [10, 12, 15, 20, 25, 30, 40, 50, 55, 75, 100, 150, 200]:
        don_h[w] = s_h.rolling(w).max().shift(1).values
        don_l[w] = s_l.rolling(w).min().shift(1).values

    return {
        "time": df["time"].values,
        "o": o, "h": h, "l": l, "c": c, "sp": sp, "n": n,
        "atr14": atr14, "atr50": atr50,
        "ema20": ema20, "ema50": ema50, "ema100": ema100, "ema200": ema200,
        "adx14": adx14, "pdi": pdi, "mdi": mdi,
        "bb_mid": bb_mid, "bb_up": bb_up, "bb_dn": bb_dn, "bb_w_pct": bb_w_pct,
        "don_h": don_h, "don_l": don_l,
    }

def simulate_signals(ind, sig_arr, sl_mode="atr", sl_mult=1.5, tp_r=12.0, be_r=2.0, be_buf=0.10,
                     trail_atr=4.5, max_bars=168, spread_mult=1.0, custom_sl=None, start_idx=250):
    """
    sig_arr: int8 array (+1 buy, -1 sell, 0 none) at bar i -> enters at open[i+1].
    Conservative intrabar: SL checked before TP; trailing/BE updated after bar's SL check.
    Returns list of trade dicts.
    """
    o, h, l, c, sp = ind["o"], ind["h"], ind["l"], ind["c"], ind["sp"]
    atr = ind["atr14"]
    times = ind["time"]
    n = ind["n"]
    trades = []
    i = start_idx
    while i < n - 2:
        s = sig_arr[i]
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
            if sl_mode == "custom" and custom_sl is not None and np.isfinite(custom_sl[i]):
                sl = custom_sl[i]
            else:
                sl = entry - sl_mult * a
            risk = entry - sl
        else:
            entry = o[ent_idx]
            if sl_mode == "custom" and custom_sl is not None and np.isfinite(custom_sl[i]):
                sl = custom_sl[i]
            else:
                sl = entry + sl_mult * a
            risk = sl - entry

        if risk <= 0 or risk < 4.0 * sp_ent or risk > 5.0 * a:
            i += 1
            continue

        tp = entry + tp_r * risk if s == 1 else entry - tp_r * risk
        cur_sl = sl
        be_done = False
        best_fav = entry
        exit_idx = min(ent_idx + max_bars, n - 1)
        exit_px = c[exit_idx] if s == 1 else (c[exit_idx] + sp[exit_idx] * spread_mult)
        reason = "TIME"

        for j in range(ent_idx, min(ent_idx + max_bars + 1, n)):
            sp_j = sp[j] * spread_mult
            if s == 1:
                # Check SL first (conservative)
                if l[j] <= cur_sl:
                    exit_px = cur_sl
                    exit_idx = j
                    reason = "SL" if cur_sl <= entry else "TRAIL"
                    break
                if h[j] >= tp:
                    exit_px = tp
                    exit_idx = j
                    reason = "TP"
                    break
                if h[j] > best_fav:
                    best_fav = h[j]
                # Update BE and trailing for NEXT bar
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
                    exit_px = cur_sl
                    exit_idx = j
                    reason = "SL" if cur_sl >= entry else "TRAIL"
                    break
                if ask_l <= tp:
                    exit_px = tp
                    exit_idx = j
                    reason = "TP"
                    break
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
        trades.append({
            "ent_idx": ent_idx,
            "exit_idx": exit_idx,
            "ent_time": times[ent_idx],
            "exit_time": times[exit_idx],
            "side": int(s),
            "r": float(pnl_r),
            "reason": reason,
        })
        i = exit_idx + 1
    return trades

def summarize_trades(trades, split_idx, n_bars, bars_per_month=720):
    def calc(tlist, nb):
        if not tlist:
            return {"n": 0, "tpm": 0.0, "wr": 0.0, "pf": 0.0, "tot_r": 0.0, "avg_r": 0.0, "dd": 0.0, "g3": 0, "pw": 0.0, "pd": 0.0}
        rs = np.array([t["r"] for t in tlist], dtype=np.float64)
        wins = rs[rs > 0].sum()
        losses = -rs[rs < 0].sum()
        pf = wins / losses if losses > 0 else (99.0 if wins > 0 else 0.0)
        eq = np.cumsum(rs)
        peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
        dd = float(np.max(peak - eq)) if len(eq) else 0.0
        g3 = int(np.sum(rs >= 3.0))
        # Positive active weeks & days
        df_t = pd.DataFrame({"t": [t["exit_time"] for t in tlist], "r": rs})
        df_t["t"] = pd.to_datetime(df_t["t"])
        wk = df_t.groupby(df_t["t"].dt.to_period("W"))["r"].sum()
        dy = df_t.groupby(df_t["t"].dt.date)["r"].sum()
        months = max(nb / bars_per_month, 1e-6)
        return {
            "n": len(tlist),
            "tpm": round(len(tlist) / months, 2),
            "wr": round(100.0 * np.mean(rs > 0), 1),
            "pf": round(float(pf), 3),
            "tot_r": round(float(rs.sum()), 2),
            "avg_r": round(float(rs.mean()), 3),
            "dd": round(dd, 2),
            "g3": g3,
            "pw": round(100.0 * (wk > 0).mean(), 1) if len(wk) else 0.0,
            "pd": round(100.0 * (dy > 0).mean(), 1) if len(dy) else 0.0,
        }
    is_t = [t for t in trades if t["ent_idx"] < split_idx]
    oos_t = [t for t in trades if t["ent_idx"] >= split_idx]
    return {
        "IS": calc(is_t, split_idx - 250),
        "OOS": calc(oos_t, n_bars - split_idx),
        "ALL": calc(trades, n_bars - 250),
    }

# --- SIGNAL GENERATORS FOR THE 4 FAMILIES ---

def gen_squeeze(ind, comp_mode="bb_kc", comp_thr=1.5, min_bars=3, brk_n=15, ema_filter=0, max_bar_atr=2.5):
    c, h, l, atr, atr50 = ind["c"], ind["h"], ind["l"], ind["atr14"], ind["atr50"]
    bb_up, bb_dn, bb_mid = ind["bb_up"], ind["bb_dn"], ind["bb_mid"]
    if comp_mode == "bb_kc":
        kc_up = bb_mid + comp_thr * atr
        kc_dn = bb_mid - comp_thr * atr
        in_sq = (bb_up < kc_up) & (bb_dn > kc_dn)
    elif comp_mode == "atr_ratio":
        in_sq = (atr / np.where(atr50 > 0, atr50, 1e-9)) < comp_thr
    else:
        in_sq = ind["bb_w_pct"] < comp_thr
    # Recent squeeze: at least min_bars compressed in the previous 10 bars (excluding bar i)
    sq_cnt = pd.Series(in_sq.astype(np.int32)).rolling(10).sum().shift(1).values >= min_bars
    rng = h - l
    ok_bar = (rng >= 0.7 * atr) & (rng <= max_bar_atr * atr)
    dh = ind["don_h"][brk_n]
    dl = ind["don_l"][brk_n]
    buy = sq_cnt & ok_bar & (c > dh) & (c > bb_up)
    sell = sq_cnt & ok_bar & (c < dl) & (c < bb_dn)
    if ema_filter == 50:
        buy &= (c > ind["ema50"])
        sell &= (c < ind["ema50"])
    elif ema_filter == 100:
        buy &= (c > ind["ema100"])
        sell &= (c < ind["ema100"])
    elif ema_filter == 200:
        buy &= (c > ind["ema200"])
        sell &= (c < ind["ema200"])
    sig = np.zeros(ind["n"], dtype=np.int8)
    sig[buy] = 1
    sig[sell] = -1
    return sig

def gen_sweep(ind, lookback=20, wick_min=0.35, ema_filter=0, adx_max=100, sl_buf_atr=0.35):
    o, h, l, c, atr = ind["o"], ind["h"], ind["l"], ind["c"], ind["atr14"]
    dh = ind["don_h"][lookback]
    dl = ind["don_l"][lookback]
    rng = np.where((h - l) > 0, h - l, 1e-9)
    low_wick = (np.minimum(o, c) - l) / rng
    up_wick = (h - np.maximum(o, c)) / rng
    ok_rng = (rng >= 0.6 * atr) & (rng <= 2.8 * atr)
    buy = (l < dl) & (c > dl) & (low_wick >= wick_min) & (c >= o) & ok_rng & (ind["adx14"] <= adx_max)
    sell = (h > dh) & (c < dh) & (up_wick >= wick_min) & (c <= o) & ok_rng & (ind["adx14"] <= adx_max)
    if ema_filter == 100:
        buy &= (c > ind["ema100"])
        sell &= (c < ind["ema100"])
    elif ema_filter == 200:
        buy &= (c > ind["ema200"])
        sell &= (c < ind["ema200"])
    sig = np.zeros(ind["n"], dtype=np.int8)
    sig[buy] = 1
    sig[sell] = -1
    custom_sl = np.full(ind["n"], np.nan)
    custom_sl[buy] = l[buy] - sl_buf_atr * atr[buy]
    custom_sl[sell] = h[sell] + sl_buf_atr * atr[sell]
    return sig, custom_sl

def gen_don_rapido(ind, n_don=30, ema_filter=100, adx_min=0, max_chase_atr=2.0, dir_mode="both"):
    c, h, l, atr = ind["c"], ind["h"], ind["l"], ind["atr14"]
    dh = ind["don_h"][n_don]
    dl = ind["don_l"][n_don]
    buy = (c > dh) & ((c - dh) <= max_chase_atr * atr) & (ind["adx14"] >= adx_min)
    sell = (c < dl) & ((dl - c) <= max_chase_atr * atr) & (ind["adx14"] >= adx_min)
    if ema_filter == 50:
        buy &= (c > ind["ema50"])
        sell &= (c < ind["ema50"])
    elif ema_filter == 100:
        buy &= (c > ind["ema100"])
        sell &= (c < ind["ema100"])
    elif ema_filter == 200:
        buy &= (c > ind["ema200"])
        sell &= (c < ind["ema200"])
    sig = np.zeros(ind["n"], dtype=np.int8)
    if dir_mode in ("both", "long"):
        sig[buy] = 1
    if dir_mode in ("both", "short"):
        sig[sell] = -1
    return sig

def gen_pullback_h1(ind, adx_min=20, pb_bars=3, ema_slow=50, max_bar_atr=2.2, dir_mode="both"):
    o, h, l, c, atr = ind["o"], ind["h"], ind["l"], ind["c"], ind["atr14"]
    e20 = ind["ema20"]
    es = ind["ema50"] if ema_slow == 50 else ind["ema100"]
    es_prev = np.roll(es, 8); es_prev[:8] = es[:8]
    up_tr = (e20 > es) & (es > es_prev) & (ind["adx14"] >= adx_min)
    dn_tr = (e20 < es) & (es < es_prev) & (ind["adx14"] >= adx_min)
    # Pullback touched zone in last pb_bars (including current bar)
    touched_buy = pd.Series((l <= e20 + 0.15 * atr) & (l >= es - 0.5 * atr)).rolling(pb_bars).max().values > 0
    touched_sell = pd.Series((h >= e20 - 0.15 * atr) & (h <= es + 0.5 * atr)).rolling(pb_bars).max().values > 0
    rng = h - l
    ok_rng = (rng >= 0.5 * atr) & (rng <= max_bar_atr * atr)
    up_wick = (h - np.maximum(o, c)) / np.where(rng > 0, rng, 1e-9)
    dn_wick = (np.minimum(o, c) - l) / np.where(rng > 0, rng, 1e-9)
    buy = up_tr & touched_buy & (c > e20) & (c > o) & (up_wick <= 0.35) & ok_rng
    sell = dn_tr & touched_sell & (c < e20) & (c < o) & (dn_wick <= 0.35) & ok_rng
    sig = np.zeros(ind["n"], dtype=np.int8)
    if dir_mode in ("both", "long"):
        sig[buy] = 1
    if dir_mode in ("both", "short"):
        sig[sell] = -1
    return sig

# Load BTC and ETH H1
print("Loading H1 datasets (2021-01-01 -> 2026-12-06)...")
btc_df = load_data("btcusd_h1_multi.csv", "2021-01-01", "2026-12-06", spread_floor=30.0)
eth_df = load_data("ethusd_h1_multi.csv", "2021-01-01", "2026-12-06", spread_floor=2.0)
btc_ind = calc_indicators(btc_df)
eth_ind = calc_indicators(eth_df)
btc_split = int(btc_ind["n"] * 0.60)
eth_split = int(eth_ind["n"] * 0.60)
print(f"BTC_H1: {btc_ind['n']} bars | IS < {btc_df['time'].iloc[btc_split]} ({btc_split}) | OOS >= ({btc_ind['n']-btc_split})")
print(f"ETH_H1: {eth_ind['n']} bars | IS < {eth_df['time'].iloc[eth_split]} ({eth_split}) | OOS >= ({eth_ind['n']-eth_split})")

# Build grids for all 4 families
results = {"A_SQUEEZE": [], "B_SWEEP": [], "C_DON_RAPIDO": [], "D_PULLBACK_H1": []}

# Family A: SQUEEZE
for comp_mode, comp_thr in [("bb_kc", 1.4), ("bb_kc", 1.6), ("atr_ratio", 0.78), ("atr_ratio", 0.85), ("bb_pct", 0.25)]:
    for brk_n in [10, 15, 20]:
        for ema_f in [0, 50, 100]:
            for sl_m, be_r, tr_m in [(1.5, 1.5, 4.0), (1.5, 2.0, 5.0), (1.8, 2.0, 4.5)]:
                sb = gen_squeeze(btc_ind, comp_mode, comp_thr, 3, brk_n, ema_f)
                se = gen_squeeze(eth_ind, comp_mode, comp_thr, 3, brk_n, ema_f)
                tb = simulate_signals(btc_ind, sb, "atr", sl_m, 12.0, be_r, 0.1, tr_m, 168)
                te = simulate_signals(eth_ind, se, "atr", sl_m, 12.0, be_r, 0.1, tr_m, 168)
                rb = summarize_trades(tb, btc_split, btc_ind["n"])
                re = summarize_trades(te, eth_split, eth_ind["n"])
                results["A_SQUEEZE"].append({
                    "params": {"comp": f"{comp_mode}_{comp_thr}", "brk": brk_n, "ema": ema_f, "sl": sl_m, "be": be_r, "tr": tr_m},
                    "BTC": rb, "ETH": re
                })

# Family B: SWEEP
for lb in [12, 20, 30]:
    for wick in [0.35, 0.45]:
        for ema_f in [0, 100, 200]:
            for sl_mode, tp_r, be_r, tr_m in [("custom", 4.0, 1.5, 0.0), ("custom", 8.0, 1.5, 3.5), ("atr", 10.0, 1.5, 4.0)]:
                sb, csl_b = gen_sweep(btc_ind, lb, wick, ema_f)
                se, csl_e = gen_sweep(eth_ind, lb, wick, ema_f)
                tb = simulate_signals(btc_ind, sb, sl_mode, 1.5, tp_r, be_r, 0.1, tr_m, 120, custom_sl=csl_b)
                te = simulate_signals(eth_ind, se, sl_mode, 1.5, tp_r, be_r, 0.1, tr_m, 120, custom_sl=csl_e)
                rb = summarize_trades(tb, btc_split, btc_ind["n"])
                re = summarize_trades(te, eth_split, eth_ind["n"])
                results["B_SWEEP"].append({
                    "params": {"lb": lb, "wick": wick, "ema": ema_f, "slm": sl_mode, "tp": tp_r, "be": be_r, "tr": tr_m},
                    "BTC": rb, "ETH": re
                })

# Family C: DON_RAPIDO / MOM_H1
for n_don in [20, 30, 40, 55]:
    for ema_f in [0, 50, 100, 200]:
        for adx_m in [0, 20]:
            for sl_m, be_r, tr_m in [(1.5, 0.0, 5.0), (1.5, 2.0, 5.0), (1.8, 2.0, 4.5), (1.5, 1.5, 4.0)]:
                sb = gen_don_rapido(btc_ind, n_don, ema_f, adx_m)
                se = gen_don_rapido(eth_ind, n_don, ema_f, adx_m)
                tb = simulate_signals(btc_ind, sb, "atr", sl_m, 12.0, be_r, 0.1, tr_m, 168)
                te = simulate_signals(eth_ind, se, "atr", sl_m, 12.0, be_r, 0.1, tr_m, 168)
                rb = summarize_trades(tb, btc_split, btc_ind["n"])
                re = summarize_trades(te, eth_split, eth_ind["n"])
                results["C_DON_RAPIDO"].append({
                    "params": {"n": n_don, "ema": ema_f, "adx": adx_m, "sl": sl_m, "be": be_r, "tr": tr_m},
                    "BTC": rb, "ETH": re
                })

# Family D: PULLBACK_H1
for adx_m in [18, 22, 26]:
    for pb_b in [2, 3]:
        for ema_s in [50, 100]:
            for sl_m, be_r, tr_m in [(1.3, 1.5, 4.0), (1.5, 2.0, 5.0), (1.6, 1.5, 4.5)]:
                sb = gen_pullback_h1(btc_ind, adx_m, pb_b, ema_s)
                se = gen_pullback_h1(eth_ind, adx_m, pb_b, ema_s)
                tb = simulate_signals(btc_ind, sb, "atr", sl_m, 12.0, be_r, 0.1, tr_m, 168)
                te = simulate_signals(eth_ind, se, "atr", sl_m, 12.0, be_r, 0.1, tr_m, 168)
                rb = summarize_trades(tb, btc_split, btc_ind["n"])
                re = summarize_trades(te, eth_split, eth_ind["n"])
                results["D_PULLBACK_H1"].append({
                    "params": {"adx": adx_m, "pb": pb_b, "es": ema_s, "sl": sl_m, "be": be_r, "tr": tr_m},
                    "BTC": rb, "ETH": re
                })

# Score & print top 3 per family + % of grid positive in BOTH IS & OOS (plateau indicator!)
summary_out = {}
for fam, items in results.items():
    both_pos_btc = sum(1 for x in items if x["BTC"]["IS"]["pf"] > 1.0 and x["BTC"]["OOS"]["pf"] > 1.0 and x["BTC"]["ALL"]["n"] >= 60)
    both_pos_eth = sum(1 for x in items if x["ETH"]["IS"]["pf"] > 1.0 and x["ETH"]["OOS"]["pf"] > 1.0 and x["ETH"]["ALL"]["n"] >= 60)
    both_pos_all = sum(1 for x in items if x["BTC"]["IS"]["pf"] > 1.0 and x["BTC"]["OOS"]["pf"] > 1.0 and x["ETH"]["IS"]["pf"] > 1.0 and x["ETH"]["OOS"]["pf"] > 1.0)
    # Sort by minimum PF across BTC_IS, BTC_OOS, ETH_IS, ETH_OOS (robustness-first ranking!)
    def score(x):
        pfs = [x["BTC"]["IS"]["pf"], x["BTC"]["OOS"]["pf"], x["ETH"]["IS"]["pf"], x["ETH"]["OOS"]["pf"]]
        n_ok = (x["BTC"]["ALL"]["n"] >= 80) and (x["ETH"]["ALL"]["n"] >= 80)
        return (1 if n_ok else 0, min(pfs), sum(pfs)/4.0, x["BTC"]["ALL"]["tot_r"] + x["ETH"]["ALL"]["tot_r"])
    ranked = sorted(items, key=score, reverse=True)
    print(f"\n=== {fam} (grid={len(items)} | BTC IS&OOS>1: {both_pos_btc}/{len(items)} | ETH IS&OOS>1: {both_pos_eth}/{len(items)} | BOTH 4/4>1: {both_pos_all}/{len(items)}) ===")
    for k, x in enumerate(ranked[:4]):
        b, e = x["BTC"], x["ETH"]
        print(f"  #{k+1} {x['params']}")
        print(f"     BTC: n={b['ALL']['n']} ({b['ALL']['tpm']}/m) WR={b['ALL']['wr']}% PF_IS={b['IS']['pf']} PF_OOS={b['OOS']['pf']} R={b['ALL']['tot_r']} DD={b['ALL']['dd']} G3={b['ALL']['g3']} PW={b['ALL']['pw']}%")
        print(f"     ETH: n={e['ALL']['n']} ({e['ALL']['tpm']}/m) WR={e['ALL']['wr']}% PF_IS={e['IS']['pf']} PF_OOS={e['OOS']['pf']} R={e['ALL']['tot_r']} DD={e['ALL']['dd']} G3={e['ALL']['g3']} PW={e['ALL']['pw']}%")
    summary_out[fam] = {
        "grid_size": len(items),
        "btc_pos": both_pos_btc,
        "eth_pos": both_pos_eth,
        "all4_pos": both_pos_all,
        "top5": ranked[:5],
    }

with open(os.path.join(OUT_DIR, "stage1_scan.json"), "w", encoding="utf-8") as fh:
    json.dump(summary_out, fh, indent=2, default=str)
print("\nSaved stage1_scan.json")
