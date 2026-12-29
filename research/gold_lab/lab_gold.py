import os, json, math, time
import numpy as np
import pandas as pd

REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
OUT_DIR = os.path.join(REPO, "research", "gold_lab")
os.makedirs(OUT_DIR, exist_ok=True)

t0 = time.time()

# ---------------------------------------------------------
# 1. Load Data
# ---------------------------------------------------------
df_h1 = pd.read_csv(os.path.join(REPO, "data", "gold_h1_multi.csv"))
df_h1["time"] = pd.to_datetime(df_h1["time"])
df_h1 = df_h1.sort_values("time").reset_index(drop=True)

N_H1 = len(df_h1)
SPLIT_H1 = int(N_H1 * 0.60)  # 36,000 IS / 24,000 OOS
split_time = df_h1["time"].iloc[SPLIT_H1]
print(f"H1 loaded: {N_H1} bars | {df_h1['time'].iloc[0]} -> {df_h1['time'].iloc[-1]}")
print(f"  IS 60%: [0:{SPLIT_H1}] ({df_h1['time'].iloc[0]} -> {split_time})")
print(f"  OOS 40%: [{SPLIT_H1}:{N_H1}] ({split_time} -> {df_h1['time'].iloc[-1]})")

# Arrays
ts_h1 = df_h1["time"].values
hours_h1 = df_h1["time"].dt.hour.values
dates_h1 = df_h1["time"].dt.date.values
O = df_h1["open"].values.astype(np.float64)
H = df_h1["high"].values.astype(np.float64)
L = df_h1["low"].values.astype(np.float64)
C = df_h1["close"].values.astype(np.float64)
SP_RAW = np.maximum(df_h1["spread"].values.astype(np.float64) * 0.01, 0.35)

# Indicators (strictly causal)
def ema_np(arr, n):
    out = np.empty_like(arr)
    alpha = 2.0 / (n + 1.0)
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = alpha * arr[i] + (1.0 - alpha) * out[i - 1]
    return out

def atr_np(h, l, c, n=14):
    tr = np.empty_like(c)
    tr[0] = h[0] - l[0]
    prev_c = c[:-1]
    tr[1:] = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - prev_c), np.abs(l[1:] - prev_c)))
    out = np.empty_like(c)
    out[:n] = np.nan
    out[n - 1] = np.mean(tr[:n])
    for i in range(n, len(c)):
        out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return out

def adx_np(h, l, c, n=14):
    up = np.diff(h, prepend=h[0])
    dn = -np.diff(l, prepend=l[0])
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = np.empty_like(c)
    tr[0] = h[0] - l[0]
    tr[1:] = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
    atr_s = np.zeros_like(c)
    pdi_s = np.zeros_like(c)
    mdi_s = np.zeros_like(c)
    atr_s[n] = np.sum(tr[1:n+1])
    pdi_s[n] = np.sum(pdm[1:n+1])
    mdi_s[n] = np.sum(mdm[1:n+1])
    for i in range(n + 1, len(c)):
        atr_s[i] = atr_s[i-1] - atr_s[i-1]/n + tr[i]
        pdi_s[i] = pdi_s[i-1] - pdi_s[i-1]/n + pdm[i]
        mdi_s[i] = mdi_s[i-1] - mdi_s[i-1]/n + mdm[i]
    pdi = np.where(atr_s > 0, 100.0 * pdi_s / atr_s, 0.0)
    mdi = np.where(atr_s > 0, 100.0 * mdi_s / atr_s, 0.0)
    dx = np.where((pdi + mdi) > 0, 100.0 * np.abs(pdi - mdi) / (pdi + mdi), 0.0)
    adx = np.zeros_like(c)
    adx[2*n] = np.mean(dx[n:2*n+1])
    for i in range(2*n + 1, len(c)):
        adx[i] = (adx[i-1] * (n - 1) + dx[i]) / n
    return adx

ATR14 = atr_np(H, L, C, 14)
ADX14 = adx_np(H, L, C, 14)
EMA20 = ema_np(C, 20)
EMA50 = ema_np(C, 50)
EMA100 = ema_np(C, 100)
EMA150 = ema_np(C, 150)
EMA200 = ema_np(C, 200)

# Daily EMA200 (strictly causal: previous completed day's EMA200!)
df_d1 = df_h1.set_index("time")["close"].resample("1D").last().dropna()
ema200_d1 = df_d1.ewm(span=200, adjust=False).mean().shift(1)  # previous completed day!
ema200_d1_h1 = ema200_d1.reindex(df_h1["time"].dt.floor("1D")).values

# Precompute rolling Donchian highs/lows (previous N bars, strictly excluding bar i)
def rolling_max_prev(arr, n):
    s = pd.Series(arr)
    return s.shift(1).rolling(n).max().values

def rolling_min_prev(arr, n):
    s = pd.Series(arr)
    return s.shift(1).rolling(n).min().values

DON_HI = {n: rolling_max_prev(H, n) for n in [15, 20, 30, 40, 50, 100, 150, 200]}
DON_LO = {n: rolling_min_prev(L, n) for n in [15, 20, 30, 40, 50, 100, 150, 200]}

# Asian range (00:00 - 06:59 UTC) per date, strictly causal for hours >= 7
asia_hi = np.full(N_H1, np.nan)
asia_lo = np.full(N_H1, np.nan)
cur_date = None
ah = -1e18
al = 1e18
asia_bars = 0
for i in range(N_H1):
    d = dates_h1[i]
    hr = hours_h1[i]
    if d != cur_date:
        cur_date = d
        ah = -1e18
        al = 1e18
        asia_bars = 0
    if hr <= 6:
        if H[i] > ah: ah = H[i]
        if L[i] < al: al = L[i]
        asia_bars += 1
    elif asia_bars >= 4:
        asia_hi[i] = ah
        asia_lo[i] = al

# ---------------------------------------------------------
# 2. Core Zero-Lookahead Trade Simulator
# ---------------------------------------------------------
def simulate(sig_side, sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=0.0, be_buf=0.10,
             max_hold=120, spread_mult=1.0, fixed_spread=None, start_idx=250):
    """
    sig_side[i] in {-1, 0, +1}: signal at close of bar i -> enters at open[i+1].
    Returns list of trade dicts: (entry_idx, exit_idx, side, r, entry_hour, entry_year)
    """
    trades = []
    n = len(C)
    sp = np.full(n, fixed_spread) if fixed_spread is not None else (SP_RAW * spread_mult)
    i = start_idx
    while i < n - 2:
        side = sig_side[i]
        if side == 0:
            i += 1
            continue
        atr_val = ATR14[i]
        if np.isnan(atr_val) or atr_val <= 0:
            i += 1
            continue
        ent_idx = i + 1
        s_ent = sp[ent_idx]
        dist_sl = sl_atr * atr_val
        if dist_sl <= 2.0 * s_ent:
            i += 1
            continue
        if side == 1:
            entry = O[ent_idx] + s_ent  # Ask
            sl = entry - dist_sl
            tp = entry + tp_r * dist_sl
        else:
            entry = O[ent_idx]          # Bid
            sl = entry + dist_sl
            tp = entry - tp_r * dist_sl

        best_fav = entry
        be_done = False
        exit_idx = ent_idx
        exit_px = entry
        reason = "TIME"

        max_j = min(n - 1, ent_idx + max_hold - 1)
        for j in range(ent_idx, max_j + 1):
            s_j = sp[j]
            if side == 1:
                # Check SL first (worst-case intrabar)
                if L[j] <= sl:
                    exit_idx = j
                    exit_px = min(O[j], sl) if j > ent_idx and O[j] < sl else sl
                    reason = "SL"
                    break
                if H[j] >= tp:
                    exit_idx = j
                    exit_px = tp
                    reason = "TP"
                    break
                # Update favorable excursion AFTER SL check (no lookahead)
                if H[j] > best_fav:
                    best_fav = H[j]
                if be_r > 0 and not be_done and (best_fav - entry) >= be_r * dist_sl:
                    new_sl = entry + be_buf * dist_sl
                    if new_sl > sl:
                        sl = new_sl
                    be_done = True
                if trail_atr > 0:
                    tr_sl = best_fav - trail_atr * atr_val
                    if tr_sl > sl:
                        sl = tr_sl
            else:
                # Short exits at Ask = price + s_j
                if H[j] + s_j >= sl:
                    exit_idx = j
                    exit_px = max(O[j] + s_j, sl) if j > ent_idx and (O[j] + s_j) > sl else sl
                    reason = "SL"
                    break
                if L[j] + s_j <= tp:
                    exit_idx = j
                    exit_px = tp
                    reason = "TP"
                    break
                ask_lo = L[j] + s_j
                if ask_lo < best_fav:
                    best_fav = ask_lo
                if be_r > 0 and not be_done and (entry - best_fav) >= be_r * dist_sl:
                    new_sl = entry - be_buf * dist_sl
                    if new_sl < sl:
                        sl = new_sl
                    be_done = True
                if trail_atr > 0:
                    tr_sl = best_fav + trail_atr * atr_val
                    if tr_sl < sl:
                        sl = tr_sl
        else:
            exit_idx = max_j
            exit_px = C[max_j] if side == 1 else (C[max_j] + sp[max_j])
            reason = "TIME"

        r = ((exit_px - entry) / dist_sl) if side == 1 else ((entry - exit_px) / dist_sl)
        trades.append((ent_idx, exit_idx, int(side), float(r), int(hours_h1[ent_idx]), reason))
        i = exit_idx + 1
    return trades

def calc_metrics(trades, split_idx=SPLIT_H1, total_months=122.0):
    if not trades:
        return {"n": 0, "tpm": 0.0, "wr": 0.0, "pf": 0.0, "pf_is": 0.0, "pf_oos": 0.0,
                "r_tot": 0.0, "r_is": 0.0, "r_oos": 0.0, "dd": 0.0, "r_dd": 0.0, "golazos": 0, "n_is": 0, "n_oos": 0}
    rs = np.array([t[3] for t in trades], dtype=np.float64)
    idxs = np.array([t[0] for t in trades], dtype=np.int64)
    is_r = rs[idxs < split_idx]
    oos_r = rs[idxs >= split_idx]

    def pf_fn(arr):
        if len(arr) == 0: return 0.0
        gp = float(np.sum(arr[arr > 0]))
        gl = float(-np.sum(arr[arr < 0]))
        if gl <= 1e-9: return 9.99 if gp > 0 else 0.0
        return gp / gl

    eq = np.cumsum(rs)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    dd = float(np.max(peak - eq)) if len(eq) else 0.0
    r_tot = float(np.sum(rs))
    return {
        "n": int(len(rs)),
        "n_is": int(len(is_r)),
        "n_oos": int(len(oos_r)),
        "tpm": round(len(rs) / total_months, 2),
        "wr": round(float(np.mean(rs > 0) * 100.0), 1),
        "pf": round(pf_fn(rs), 3),
        "pf_is": round(pf_fn(is_r), 3),
        "pf_oos": round(pf_fn(oos_r), 3),
        "r_tot": round(r_tot, 2),
        "r_is": round(float(np.sum(is_r)), 2),
        "r_oos": round(float(np.sum(oos_r)), 2),
        "dd": round(dd, 2),
        "r_dd": round(r_tot / dd, 2) if dd > 0 else 0.0,
        "golazos": int(np.sum(rs >= 3.0)),
    }

# ---------------------------------------------------------
# 3. Signal Generators
# ---------------------------------------------------------
def sig_don(n_don=200, ema_mode="D1_200", bidir=False, sess=None):
    hi = DON_HI[n_don]
    lo = DON_LO[n_don]
    if ema_mode == "D1_200":
        ema = ema200_d1_h1
    elif ema_mode == "H1_200":
        ema = EMA200
    elif ema_mode == "H1_100":
        ema = EMA100
    elif ema_mode == "H1_150":
        ema = EMA150
    else:
        ema = None
    sig = np.zeros(N_H1, dtype=np.int8)
    long_cond = (C > hi) & (~np.isnan(hi))
    if ema is not None:
        long_cond &= (C > ema) & (~np.isnan(ema))
    if sess is not None:
        long_cond &= np.isin(hours_h1, sess)
    sig[long_cond] = 1
    if bidir:
        short_cond = (C < lo) & (~np.isnan(lo))
        if ema is not None:
            short_cond &= (C < ema) & (~np.isnan(ema))
        if sess is not None:
            short_cond &= np.isin(hours_h1, sess)
        sig[short_cond] = -1
    return sig

def sig_orb(window_hours, ema_mode="H1_100", bidir=True, max_asia_atr=4.0, min_asia_atr=0.5):
    sig = np.zeros(N_H1, dtype=np.int8)
    if ema_mode == "H1_100": ema = EMA100
    elif ema_mode == "H1_200": ema = EMA200
    elif ema_mode == "D1_200": ema = ema200_d1_h1
    else: ema = None

    arng = asia_hi - asia_lo
    valid = (~np.isnan(asia_hi)) & (ATR14 > 0) & (arng >= min_asia_atr * ATR14) & (arng <= max_asia_atr * ATR14)
    in_win = np.isin(hours_h1, window_hours)
    # First breakout of the day
    taken_date = None
    for i in range(250, N_H1):
        if not (valid[i] and in_win[i]):
            continue
        d = dates_h1[i]
        if d == taken_date:
            continue
        if C[i] > asia_hi[i] and (ema is None or (not np.isnan(ema[i]) and C[i] > ema[i])):
            sig[i] = 1
            taken_date = d
        elif bidir and C[i] < asia_lo[i] and (ema is None or (not np.isnan(ema[i]) and C[i] < ema[i])):
            sig[i] = -1
            taken_date = d
    return sig

def sig_pullback_h1(ema_trend="H1_100", adx_min=18.0, touch_atr=0.35, bidir=True, sess=None):
    if ema_trend == "H1_100": ema_t = EMA100
    elif ema_trend == "H1_200": ema_t = EMA200
    else: ema_t = ema200_d1_h1
    sig = np.zeros(N_H1, dtype=np.int8)
    rng = np.maximum(H - L, 1e-9)
    body = np.abs(C - O)
    bull_close = (C > O) & (body >= 0.25 * ATR14) & ((H - C) <= 0.35 * rng)
    bear_close = (C < O) & (body >= 0.25 * ATR14) & ((C - L) <= 0.35 * rng)

    long_c = (EMA20 > EMA50) & (C > ema_t) & (~np.isnan(ema_t)) & (ADX14 >= adx_min) & (L <= EMA20 + touch_atr * ATR14) & (C > EMA20) & bull_close
    if sess is not None:
        long_c &= np.isin(hours_h1, sess)
    sig[long_c] = 1
    if bidir:
        short_c = (EMA20 < EMA50) & (C < ema_t) & (~np.isnan(ema_t)) & (ADX14 >= adx_min) & (H >= EMA20 - touch_atr * ATR14) & (C < EMA20) & bear_close
        if sess is not None:
            short_c &= np.isin(hours_h1, sess)
        sig[short_c] = -1
    return sig

# ---------------------------------------------------------
# 4. Run Experiments
# ---------------------------------------------------------
results = {}

print("\n=== H0: BASELINE DON_GOLD ===")
for label, kw in [
    ("H0a_DON200_D1_actual", dict(n_don=200, ema_mode="D1_200", bidir=False)),
    ("H0a_DON200_H1_200", dict(n_don=200, ema_mode="H1_200", bidir=False)),
    ("H0a_DON150_D1_200", dict(n_don=150, ema_mode="D1_200", bidir=False)),
    ("H0a_DON200_bidir_D1", dict(n_don=200, ema_mode="D1_200", bidir=True)),
]:
    s = sig_don(**kw)
    tr = simulate(s, sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=0.0, max_hold=120)
    m = calc_metrics(tr)
    tr_st = simulate(s, sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=0.0, max_hold=120, spread_mult=1.5)
    m_st = calc_metrics(tr_st)
    m["pf_oos_15x"] = m_st["pf_oos"]
    m["r_tot_15x"] = m_st["r_tot"]
    results[label] = m
    print(f"  {label:24s} | n={m['n']:4d} ({m['tpm']:4.1f}/m) WR={m['wr']:4.1f}% PF_IS={m['pf_is']:.3f} PF_OOS={m['pf_oos']:.3f} R={m['r_tot']:+7.2f} DD={m['dd']:5.2f} R/DD={m['r_dd']:4.2f} G3R={m['golazos']:3d} | 1.5x OOS={m['pf_oos_15x']:.3f}")

print("\n=== H1: MOM_H1_GOLD GRID & VARIANTS ===")
SESS_LN = list(range(7, 20))  # 07:00-19:59 UTC (London + NY)
h1_variants = []
grid_total = 0
grid_pass_both = 0
grid_pass_long = 0
grid_total_long = 0
grid_pass_bidir = 0
grid_total_bidir = 0

for bidir in [True, False]:
    for sess_name, sess in [("24h", None), ("LN_NY", SESS_LN)]:
        for n_don in [20, 30, 40, 50]:
            for ema_m in ["H1_100", "H1_200", "D1_200"]:
                s = sig_don(n_don=n_don, ema_mode=ema_m, bidir=bidir, sess=sess)
                for sl_a in [1.5, 2.0, 2.2]:
                    for be_r in [0.0, 1.5]:
                        for tr_a in [5.0, 6.0, 8.0]:
                            tr = simulate(s, sl_atr=sl_a, trail_atr=tr_a, tp_r=12.0, be_r=be_r, be_buf=0.10, max_hold=168)
                            m = calc_metrics(tr)
                            grid_total += 1
                            ok = (m["pf_is"] > 1.05 and m["pf_oos"] > 1.05 and m["n"] >= 100)
                            if ok: grid_pass_both += 1
                            if not bidir:
                                grid_total_long += 1
                                if ok: grid_pass_long += 1
                            else:
                                grid_total_bidir += 1
                                if ok: grid_pass_bidir += 1
                            h1_variants.append({
                                "bidir": bidir, "sess": sess_name, "don": n_don, "ema": ema_m,
                                "sl": sl_a, "be": be_r, "trail": tr_a, **m
                            })

print(f"  H1 Grid stability (PF_IS>1.05 & PF_OOS>1.05): TOTAL={grid_pass_both}/{grid_total} ({100*grid_pass_both/grid_total:.1f}%) | LONG-ONLY={grid_pass_long}/{grid_total_long} ({100*grid_pass_long/grid_total_long:.1f}%) | BIDIR={grid_pass_bidir}/{grid_total_bidir} ({100*grid_pass_bidir/grid_total_bidir:.1f}%)")

# Top 5 Long-only and Top 5 Bidir by min(pf_is, pf_oos) * log(n) / dd
def rank_key(x):
    if x["n_is"] < 40 or x["n_oos"] < 30 or x["pf_is"] <= 1.0 or x["pf_oos"] <= 1.0:
        return -999.0
    return min(x["pf_is"], x["pf_oos"]) * (x["r_dd"] ** 0.5)

h1_long_top = sorted([x for x in h1_variants if not x["bidir"]], key=rank_key, reverse=True)[:5]
h1_bidir_top = sorted([x for x in h1_variants if x["bidir"]], key=rank_key, reverse=True)[:5]
print("  Top H1 LONG-ONLY:")
for x in h1_long_top:
    print(f"    {x['sess']:5s} D{x['don']:2d} {x['ema']:6s} SL{x['sl']} BE{x['be']} TR{x['trail']} | n={x['n']:4d} ({x['tpm']:4.1f}/m) WR={x['wr']:4.1f}% IS={x['pf_is']:.3f} OOS={x['pf_oos']:.3f} R={x['r_tot']:+7.2f} DD={x['dd']:5.2f} R/DD={x['r_dd']:4.2f} G3R={x['golazos']:3d}")
print("  Top H1 BIDIRECTIONAL:")
for x in h1_bidir_top:
    print(f"    {x['sess']:5s} D{x['don']:2d} {x['ema']:6s} SL{x['sl']} BE{x['be']} TR{x['trail']} | n={x['n']:4d} ({x['tpm']:4.1f}/m) WR={x['wr']:4.1f}% IS={x['pf_is']:.3f} OOS={x['pf_oos']:.3f} R={x['r_tot']:+7.2f} DD={x['dd']:5.2f} R/DD={x['r_dd']:4.2f} G3R={x['golazos']:3d}")

print("\n=== H2: LONDON_NY_ORB (ASIAN RANGE BREAKOUT) ===")
h2_variants = []
h2_pass = 0
for bidir in [True, False]:
    for win_name, win_h in [("LON_07_11", [7,8,9,10,11]), ("LN_NY_07_15", [7,8,9,10,11,12,13,14,15])]:
        for ema_m in ["H1_100", "H1_200", "D1_200", "NONE"]:
            s = sig_orb(win_h, ema_mode=ema_m, bidir=bidir, max_asia_atr=4.5, min_asia_atr=0.4)
            for sl_a in [1.5, 2.0]:
                for be_r in [0.0, 1.5]:
                    for tr_a in [4.0, 6.0]:
                        for mh in [24, 96]:
                            tr = simulate(s, sl_atr=sl_a, trail_atr=tr_a, tp_r=12.0, be_r=be_r, be_buf=0.10, max_hold=mh)
                            m = calc_metrics(tr)
                            if m["pf_is"] > 1.05 and m["pf_oos"] > 1.05 and m["n"] >= 100:
                                h2_pass += 1
                            h2_variants.append({
                                "bidir": bidir, "win": win_name, "ema": ema_m,
                                "sl": sl_a, "be": be_r, "trail": tr_a, "mh": mh, **m
                            })

print(f"  H2 ORB Grid stability (PF_IS>1.05 & PF_OOS>1.05): {h2_pass}/{len(h2_variants)} ({100*h2_pass/len(h2_variants):.1f}%)")
h2_top = sorted(h2_variants, key=rank_key, reverse=True)[:6]
for x in h2_top:
    side_s = "BIDIR" if x["bidir"] else "LONG "
    print(f"    {side_s} {x['win']:11s} {x['ema']:6s} SL{x['sl']} BE{x['be']} TR{x['trail']} MH{x['mh']:2d} | n={x['n']:4d} ({x['tpm']:4.1f}/m) WR={x['wr']:4.1f}% IS={x['pf_is']:.3f} OOS={x['pf_oos']:.3f} R={x['r_tot']:+7.2f} DD={x['dd']:5.2f} R/DD={x['r_dd']:4.2f} G3R={x['golazos']:3d}")

print("\n=== H3: PULLBACK_H1_GOLD ===")
h3_variants = []
h3_pass = 0
for bidir in [True, False]:
    for sess_name, sess in [("24h", None), ("LN_NY", SESS_LN)]:
        for ema_t in ["H1_100", "H1_200", "D1_200"]:
            for adx_m in [15.0, 20.0, 25.0]:
                s = sig_pullback_h1(ema_trend=ema_t, adx_min=adx_m, touch_atr=0.35, bidir=bidir, sess=sess)
                for sl_a in [1.5, 2.0]:
                    for be_r in [0.0, 1.5]:
                        for tr_a in [4.0, 6.0]:
                            tr = simulate(s, sl_atr=sl_a, trail_atr=tr_a, tp_r=12.0, be_r=be_r, be_buf=0.10, max_hold=120)
                            m = calc_metrics(tr)
                            if m["pf_is"] > 1.05 and m["pf_oos"] > 1.05 and m["n"] >= 100:
                                h3_pass += 1
                            h3_variants.append({
                                "bidir": bidir, "sess": sess_name, "ema": ema_t, "adx": adx_m,
                                "sl": sl_a, "be": be_r, "trail": tr_a, **m
                            })

print(f"  H3 PULLBACK Grid stability (PF_IS>1.05 & PF_OOS>1.05): {h3_pass}/{len(h3_variants)} ({100*h3_pass/len(h3_variants):.1f}%)")
h3_top = sorted(h3_variants, key=rank_key, reverse=True)[:6]
for x in h3_top:
    side_s = "BIDIR" if x["bidir"] else "LONG "
    print(f"    {side_s} {x['sess']:5s} {x['ema']:6s} ADX{x['adx']:4.1f} SL{x['sl']} BE{x['be']} TR{x['trail']} | n={x['n']:4d} ({x['tpm']:4.1f}/m) WR={x['wr']:4.1f}% IS={x['pf_is']:.3f} OOS={x['pf_oos']:.3f} R={x['r_tot']:+7.2f} DD={x['dd']:5.2f} R/DD={x['r_dd']:4.2f} G3R={x['golazos']:3d}")

# Save stage1 results
with open(os.path.join(OUT_DIR, "stage1_gold.json"), "w", encoding="utf-8") as f:
    json.dump({
        "dataset": {"rows": N_H1, "start": str(df_h1["time"].iloc[0]), "end": str(df_h1["time"].iloc[-1]), "split_idx": SPLIT_H1, "split_time": str(split_time)},
        "h0": results,
        "h1_stability": {"pass": grid_pass_both, "total": grid_total, "long_pass": grid_pass_long, "long_total": grid_total_long, "bidir_pass": grid_pass_bidir, "bidir_total": grid_total_bidir},
        "h1_long_top": h1_long_top,
        "h1_bidir_top": h1_bidir_top,
        "h2_stability": {"pass": h2_pass, "total": len(h2_variants)},
        "h2_top": h2_top,
        "h3_stability": {"pass": h3_pass, "total": len(h3_variants)},
        "h3_top": h3_top,
    }, f, indent=2)

print(f"\nDone in {time.time() - t0:.1f}s")
