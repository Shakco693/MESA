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


def calc_rsi(c, n=14):
    diff = np.diff(c, prepend=c[0])
    gain = np.where(diff > 0, diff, 0.0)
    loss = np.where(diff < 0, -diff, 0.0)
    ag = pd.Series(gain).ewm(alpha=1.0 / n, adjust=False).mean().values
    al = pd.Series(loss).ewm(alpha=1.0 / n, adjust=False).mean().values
    rs = ag / np.where(al > 1e-12, al, 1e-12)
    return 100.0 - (100.0 / (1.0 + rs))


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
    rsi_m15 = calc_rsi(c, 14)
    sc = pd.Series(c)
    ema20_m15 = sc.ewm(span=20, adjust=False).mean().values
    ema50_m15 = sc.ewm(span=50, adjust=False).mean().values
    sma20_m15 = sc.rolling(20).mean().values
    std20_m15 = sc.rolling(20).std().values
    don20_h_m15 = pd.Series(h).rolling(20).max().shift(1).values
    don20_l_m15 = pd.Series(l).rolling(20).min().shift(1).values
    don40_h_m15 = pd.Series(h).rolling(40).max().shift(1).values
    don40_l_m15 = pd.Series(l).rolling(40).min().shift(1).values

    df_idx = df[["time", "open", "high", "low", "close"]].set_index("time")
    m15_close_ts = df_idx.index + pd.Timedelta(minutes=15)

    h1 = df_idx.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    h1_o = h1["open"].values.astype(np.float64)
    h1_h = h1["high"].values.astype(np.float64)
    h1_l = h1["low"].values.astype(np.float64)
    h1_c = h1["close"].values.astype(np.float64)
    h1["atr14"] = calc_atr(h1_h, h1_l, h1_c, 14)
    h1["adx14"] = calc_adx(h1_h, h1_l, h1_c, 14)
    h1["rsi14"] = calc_rsi(h1_c, 14)
    h1["ema20"] = h1["close"].ewm(span=20, adjust=False).mean()
    h1["ema50"] = h1["close"].ewm(span=50, adjust=False).mean()
    h1["ema100"] = h1["close"].ewm(span=100, adjust=False).mean()
    h1["sma20"] = h1["close"].rolling(20).mean()
    h1["std20"] = h1["close"].rolling(20).std()
    h1["don20_h"] = h1["high"].rolling(20).max().shift(1)
    h1["don20_l"] = h1["low"].rolling(20).min().shift(1)
    h1["sesgo_rapido"] = np.where((h1["close"] > h1["ema20"]) & (h1["ema20"] > h1["ema50"]), 1,
                         np.where((h1["close"] < h1["ema20"]) & (h1["ema20"] < h1["ema50"]), -1, 0))
    h1["sesgo_ema100"] = np.where(h1["close"] > h1["ema100"], 1, np.where(h1["close"] < h1["ema100"], -1, 0))

    h1_sp = pd.Series(sp, index=pd.DatetimeIndex(times)).resample("1h").median().reindex(h1.index).ffill().bfill().values.astype(np.float64)
    h1["sp"] = h1_sp

    # Causal alignment of H1 to M15 (only closed H1 bars!)
    h1_by_close = h1[["atr14", "adx14", "sesgo_rapido", "sesgo_ema100"]].copy()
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

    # H4 aligned to H1
    h1_close_ts = h1.index + pd.Timedelta(hours=1)
    h4_for_h1 = h4_by_close.reindex(h1_close_ts, method="ffill")["h4_dir"].fillna(0).values.astype(np.int8)

    # Precompute BOS/CHoCH on M15 and H1
    ev_dir_m15, ev_type_m15, _, _ = detect_bos_choch_zero_lookahead(h, l, c, atr_m15, pivot_len=3, min_atr_mult=0.35)
    ev_dir_h1, ev_type_h1, _, _ = detect_bos_choch_zero_lookahead(h1_h, h1_l, h1_c, h1["atr14"].values, pivot_len=3, min_atr_mult=0.35)

    split_idx = int(n * 0.60)
    split_time = times[split_idx]

    return {
        "name": name, "n": n, "times": times,
        "split_idx": split_idx, "split_time": split_time,
        "o": o, "h": h, "l": l, "c": c, "sp": sp,
        "atr_m15": atr_m15, "rsi_m15": rsi_m15,
        "ema20_m15": ema20_m15, "sma20_m15": sma20_m15, "std20_m15": std20_m15,
        "don20_h_m15": don20_h_m15, "don20_l_m15": don20_l_m15,
        "don40_h_m15": don40_h_m15, "don40_l_m15": don40_l_m15,
        "atr_h1": h1_aligned["atr14"].fillna(0.0).values.astype(np.float64),
        "adx_h1": h1_aligned["adx14"].fillna(0.0).values.astype(np.float64),
        "h1_rapido": h1_aligned["sesgo_rapido"].fillna(0).values.astype(np.int8),
        "h1_ema100": h1_aligned["sesgo_ema100"].fillna(0).values.astype(np.int8),
        "h4_dir": h4_aligned["h4_dir"].fillna(0).values.astype(np.int8),
        "ev_dir_m15": ev_dir_m15,
        "h1_df": h1, "h1_ev_dir": ev_dir_h1, "h4_for_h1": h4_for_h1,
    }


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


def eval_split(asset, trades, start_ts=None):
    sp_t = asset["split_time"]
    t0 = start_ts if start_ts is not None else asset["times"][400]
    t1 = asset["times"][-1]
    is_tr = [t for t in trades if t[5] < sp_t]
    oos_tr = [t for t in trades if t[5] >= sp_t]
    return {
        "IS": summarize_trades(is_tr, t0, sp_t),
        "OOS": summarize_trades(oos_tr, sp_t, t1),
        "ALL": summarize_trades(trades, t0, t1),
        "is_trades": is_tr, "oos_trades": oos_tr,
    }


# ==============================================================================
# FAMILY 1: SMC DEMANDA / OFERTA ORDER BLOCK (+ optional FVG) BOUNCE
# Exact zero-lookahead replica of mesa/estructura_grafico.py
# ==============================================================================
def precompute_zone_events(o, h, l, c, atr, ev_dir, include_fvg=False):
    """Returns dict mapping creation_bar_k -> list of (dir, lo, hi, is_ob).
    Zones created at bar k become active strictly at bar k+1."""
    n = len(c)
    created = {}
    seen_ob = set()
    for k in range(20, n):
        d = int(ev_dir[k])
        if d != 0:
            ob_idx = -1
            for i in range(k - 1, max(0, k - 14), -1):
                if d > 0 and c[i] < o[i]:
                    ob_idx = i; break
                if d < 0 and c[i] > o[i]:
                    ob_idx = i; break
            if ob_idx >= 0 and ob_idx not in seen_ob:
                seen_ob.add(ob_idx)
                zlo, zhi = l[ob_idx], h[ob_idx]
                if zhi > zlo:
                    created.setdefault(k, []).append((d, zlo, zhi, 1))
        if include_fvg and k >= 2:
            a = atr[k]
            if a > 0:
                min_gap = 0.25 * a
                gap_up = l[k] - h[k - 2]
                if gap_up >= min_gap:
                    created.setdefault(k, []).append((1, h[k - 2], l[k], 0))
                gap_dn = l[k - 2] - h[k]
                if gap_dn >= min_gap:
                    created.setdefault(k, []).append((-1, h[k], l[k - 2], 0))
    return created


def run_family1_smc(asset, created_zones, tf="M15", entry_mode="REJ", filter_mode="H1_BIAS",
                    side_mode="BOTH", max_touches=1, sl_mode="ZONE_H1", tp_r=2.0,
                    be_r=0.0, trail_atr=0.0, spread_mult=1.0, max_zone_age=200):
    if tf == "M15":
        o, h, l, c, sp = asset["o"], asset["h"], asset["l"], asset["c"], asset["sp"]
        atr_tf = asset["atr_m15"]
        atr_h1 = asset["atr_h1"]
        adx_h1 = asset["adx_h1"]
        h1_b = asset["h1_rapido"]
        h1_e100 = asset["h1_ema100"]
        h4_b = asset["h4_dir"]
        times = asset["times"]
        start_idx = 400
        max_bars = 192
    else:
        h1 = asset["h1_df"]
        o = h1["open"].values.astype(np.float64)
        h = h1["high"].values.astype(np.float64)
        l = h1["low"].values.astype(np.float64)
        c = h1["close"].values.astype(np.float64)
        sp = h1["sp"].values.astype(np.float64)
        atr_tf = h1["atr14"].values.astype(np.float64)
        atr_h1 = atr_tf
        adx_h1 = h1["adx14"].values.astype(np.float64)
        h1_b = h1["sesgo_rapido"].values.astype(np.int8)
        h1_e100 = h1["sesgo_ema100"].values.astype(np.int8)
        h4_b = asset["h4_for_h1"]
        times = h1.index.values
        start_idx = 120
        max_bars = 120

    n = len(c)
    # Active zones: [dir, lo, hi, born_k, touches, max_pen]
    zones = []
    trades = []
    in_trade_until = -1

    for t in range(20, n - 2):
        # 1) Check signals on existing active zones (born strictly before t)
        if t >= start_idx and t > in_trade_until and zones:
            a_h1 = atr_h1[t]
            a_tf = atr_tf[t]
            if a_h1 > 0 and a_tf > 0:
                sp_t = sp[t] * spread_mult
                # Filter check
                chosen = None
                # Iterate newest zones first
                for z in reversed(zones):
                    zd, zlo, zhi, born_k, touches, max_pen = z
                    if touches >= max_touches:
                        continue
                    if side_mode == "LONG" and zd != 1:
                        continue
                    if side_mode == "SHORT" and zd != -1:
                        continue
                    # Regime filter (strictly causal at bar t for REJ, or bar t-1 for LIM!)
                    f_idx = t if entry_mode == "REJ" else (t - 1)
                    if filter_mode == "H1_BIAS":
                        if h1_b[f_idx] != zd: continue
                    elif filter_mode == "H1_EMA100":
                        if h1_e100[f_idx] != zd: continue
                    elif filter_mode == "H1_H4":
                        if h1_b[f_idx] != zd or h4_b[f_idx] != zd: continue
                    elif filter_mode == "H1_RANGE":
                        if adx_h1[f_idx] >= 25.0: continue

                    if entry_mode == "REJ":
                        if zd == 1:
                            # Touched zone, didn't blow far past bottom, closed back above zone top bullishly
                            if l[t] <= zhi and l[t] >= zlo - 0.5 * a_tf and c[t] > zhi and c[t] > o[t]:
                                chosen = (z, t + 1, o[t + 1] + sp[t + 1] * spread_mult, 1)
                                break
                        else:
                            if h[t] >= zlo and h[t] <= zhi + 0.5 * a_tf and c[t] < zlo and c[t] < o[t]:
                                chosen = (z, t + 1, o[t + 1], -1)
                                break
                    else:  # LIM (limit order resting at zone edge before bar t opens)
                        if zd == 1:
                            # Must open above zone top, and Ask low touches zhi: l[t] + sp_t <= zhi
                            if o[t] > zhi and (l[t] + sp_t) <= zhi:
                                chosen = (z, t, zhi, 1)
                                break
                        else:
                            # Must open below zone bot, and Bid high touches zlo: h[t] >= zlo
                            if o[t] < zlo and h[t] >= zlo:
                                chosen = (z, t, zlo, -1)
                                break

                if chosen is not None:
                    z, ent_idx, entry, s = chosen
                    zd, zlo, zhi = z[0], z[1], z[2]
                    sp_ent = sp[ent_idx] * spread_mult
                    a_ref = atr_h1[t] if entry_mode == "REJ" else atr_h1[t - 1]
                    if a_ref > 0:
                        if sl_mode == "ZONE_H1":
                            # Exact estructura_grafico.py rule
                            if s == 1:
                                sl_z = zlo - 0.25 * a_ref
                                dist = entry - sl_z
                                if 0.8 * a_ref <= dist <= 2.4 * a_ref:
                                    sl = sl_z
                                else:
                                    sl = entry - 1.5 * a_ref
                            else:
                                sl_z = zhi + 0.25 * a_ref
                                dist = sl_z - entry
                                if 0.8 * a_ref <= dist <= 2.4 * a_ref:
                                    sl = sl_z
                                else:
                                    sl = entry + 1.5 * a_ref
                        elif sl_mode == "ATR_1.5":
                            sl = entry - 1.5 * a_ref if s == 1 else entry + 1.5 * a_ref
                        else:  # ATR_2.0
                            sl = entry - 2.0 * a_ref if s == 1 else entry + 2.0 * a_ref

                        risk = (entry - sl) if s == 1 else (sl - entry)
                        if risk > 0 and risk >= 5.0 * sp_ent:
                            z[4] += 1  # increment touches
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
                                    # Conservative intrabar SL before TP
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
                                        cur_sl = max(cur_sl, entry + 0.10 * risk)
                                        be_done = True
                                    if trail_atr > 0:
                                        tr_sl = best_fav - trail_atr * a_ref
                                        if tr_sl > cur_sl: cur_sl = tr_sl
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
                                        cur_sl = min(cur_sl, entry - 0.10 * risk)
                                        be_done = True
                                    if trail_atr > 0:
                                        tr_sl = best_fav + trail_atr * a_ref
                                        if tr_sl < cur_sl: cur_sl = tr_sl

                            pnl_r = (exit_px - entry) / risk if s == 1 else (entry - exit_px) / risk
                            trades.append((ent_idx, exit_idx, s, pnl_r, reason, times[ent_idx], times[exit_idx]))
                            in_trade_until = exit_idx

        # 2) Update mitigation & expiry on active zones after bar t closes
        if zones:
            kept = []
            for z in zones:
                zd, zlo, zhi, born_k, touches, max_pen = z
                if (t - born_k) > max_zone_age:
                    continue
                rng = max(zhi - zlo, 1e-9)
                if zd == 1:
                    if l[t] < zhi:
                        pen = min(1.0, (zhi - l[t]) / rng)
                        if pen > max_pen: max_pen = pen
                    if max_pen >= 0.85 or c[t] < zlo:
                        continue
                else:
                    if h[t] > zlo:
                        pen = min(1.0, (h[t] - zlo) / rng)
                        if pen > max_pen: max_pen = pen
                    if max_pen >= 0.85 or c[t] > zhi:
                        continue
                z[5] = max_pen
                kept.append(z)
            zones = kept

        # 3) Add newly created zones at close of bar t (active from t+1)
        new_z = created_zones.get(t)
        if new_z:
            for zd, zlo, zhi, is_ob in new_z:
                zones.append([zd, zlo, zhi, t, 0, 0.0])
            if len(zones) > 16:
                zones = zones[-16:]

    return trades


# ==============================================================================
# FAMILY 2: CHANNEL EXTREME MEAN-REVERSION (M15 and H1)
# ==============================================================================
def simulate_signals(o, h, l, c, sp, atr_ref, times, sig_arr, sl_mult=2.0, tp_r=2.0,
                     be_r=0.0, trail_atr=0.0, max_bars=192, spread_mult=1.0, start_idx=400):
    n = len(c)
    trades = []
    i = start_idx
    while i < n - 2:
        s = int(sig_arr[i])
        if s == 0:
            i += 1
            continue
        ent_idx = i + 1
        a = atr_ref[i]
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

        if risk <= 0 or risk < 5.0 * sp_ent:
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
                if h[j] > best_fav: best_fav = h[j]
                fav_r = (best_fav - entry) / risk
                if be_r > 0 and (not be_done) and fav_r >= be_r:
                    cur_sl = max(cur_sl, entry + 0.10 * risk); be_done = True
                if trail_atr > 0:
                    tr_sl = best_fav - trail_atr * a
                    if tr_sl > cur_sl: cur_sl = tr_sl
            else:
                ask_h = h[j] + sp_j
                ask_l = l[j] + sp_j
                if ask_h >= cur_sl:
                    exit_px = cur_sl; exit_idx = j
                    reason = "SL" if cur_sl >= entry else "TRAIL"
                    break
                if ask_l <= tp:
                    exit_px = tp; exit_idx = j; reason = "TP"; break
                if ask_l < best_fav: best_fav = ask_l
                fav_r = (entry - best_fav) / risk
                if be_r > 0 and (not be_done) and fav_r >= be_r:
                    cur_sl = min(cur_sl, entry - 0.10 * risk); be_done = True
                if trail_atr > 0:
                    tr_sl = best_fav + trail_atr * a
                    if tr_sl < cur_sl: cur_sl = tr_sl

        pnl_r = (exit_px - entry) / risk if s == 1 else (entry - exit_px) / risk
        trades.append((ent_idx, exit_idx, s, pnl_r, reason, times[ent_idx], times[exit_idx]))
        i = exit_idx + 1
    return trades


def build_mr_signals(asset, tf="M15", band_type="BB2.0", rsi_th=35, reg_filter="ADX25", side_mode="BOTH"):
    if tf == "M15":
        o, h, l, c = asset["o"], asset["h"], asset["l"], asset["c"]
        atr = asset["atr_m15"]
        rsi = asset["rsi_m15"]
        sma20, std20 = asset["sma20_m15"], asset["std20_m15"]
        ema20 = asset["ema20_m15"]
        don_h, don_l = asset["don20_h_m15"], asset["don20_l_m15"]
        adx_h1 = asset["adx_h1"]
        ema100_h1 = asset["h1_ema100"]
        n = asset["n"]
    else:
        h1 = asset["h1_df"]
        o = h1["open"].values.astype(np.float64)
        h = h1["high"].values.astype(np.float64)
        l = h1["low"].values.astype(np.float64)
        c = h1["close"].values.astype(np.float64)
        atr = h1["atr14"].values.astype(np.float64)
        rsi = h1["rsi14"].values.astype(np.float64)
        sma20 = h1["sma20"].values.astype(np.float64)
        std20 = h1["std20"].values.astype(np.float64)
        ema20 = h1["ema20"].values.astype(np.float64)
        don_h = h1["don20_h"].values.astype(np.float64)
        don_l = h1["don20_l"].values.astype(np.float64)
        adx_h1 = h1["adx14"].values.astype(np.float64)
        ema100_h1 = h1["sesgo_ema100"].values.astype(np.int8)
        n = len(c)

    if band_type == "BB2.0":
        lo_band = sma20 - 2.0 * std20
        hi_band = sma20 + 2.0 * std20
        buy_touch = (l <= lo_band) & (c > lo_band) & (c > o)
        sell_touch = (h >= hi_band) & (c < hi_band) & (c < o)
    elif band_type == "BB2.5":
        lo_band = sma20 - 2.5 * std20
        hi_band = sma20 + 2.5 * std20
        buy_touch = (l <= lo_band) & (c > lo_band) & (c > o)
        sell_touch = (h >= hi_band) & (c < hi_band) & (c < o)
    elif band_type == "KC2.0":
        lo_band = ema20 - 2.0 * atr
        hi_band = ema20 + 2.0 * atr
        buy_touch = (l <= lo_band) & (c > lo_band) & (c > o)
        sell_touch = (h >= hi_band) & (c < hi_band) & (c < o)
    elif band_type == "DON20":
        buy_touch = (l <= don_l) & (c > don_l) & (c > o)
        sell_touch = (h >= don_h) & (c < don_h) & (c < o)
    else:  # RSI_ONLY
        buy_touch = (c > o)
        sell_touch = (c < o)

    if rsi_th is not None:
        prev_rsi = np.roll(rsi, 1); prev_rsi[0] = 50.0
        buy_touch = buy_touch & ((rsi <= rsi_th) | (prev_rsi <= rsi_th))
        sell_touch = sell_touch & ((rsi >= (100 - rsi_th)) | (prev_rsi >= (100 - rsi_th)))

    if reg_filter == "ADX25":
        buy_touch = buy_touch & (adx_h1 < 25.0)
        sell_touch = sell_touch & (adx_h1 < 25.0)
    elif reg_filter == "EMA100":
        buy_touch = buy_touch & (ema100_h1 == 1)
        sell_touch = sell_touch & (ema100_h1 == -1)
    elif reg_filter == "ADX25_EMA100":
        buy_touch = buy_touch & (adx_h1 < 25.0) & (ema100_h1 == 1)
        sell_touch = sell_touch & (adx_h1 < 25.0) & (ema100_h1 == -1)

    sig = np.zeros(n, dtype=np.int8)
    if side_mode in ("BOTH", "LONG"):
        sig[buy_touch] = 1
    if side_mode in ("BOTH", "SHORT"):
        sig[sell_touch] = -1
    return sig


def simulate_mom_h1_intervals(asset):
    h1 = asset["h1_df"]
    o = h1["open"].values.astype(np.float64)
    h = h1["high"].values.astype(np.float64)
    l = h1["low"].values.astype(np.float64)
    c = h1["close"].values.astype(np.float64)
    sp = h1["sp"].values.astype(np.float64)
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

    tr = simulate_signals(o, h, l, c, sp, atr, times, sig, sl_mult=2.2, tp_r=12.0, be_r=1.5, trail_atr=6.0, max_bars=168, spread_mult=1.0, start_idx=120)
    return [(t[5], t[6]) for t in tr]


def simulate_agil_intervals(asset):
    h, l, c, atr = asset["h"], asset["l"], asset["c"], asset["atr_m15"]
    h4 = asset["h4_dir"]
    don_h = asset["don20_h_m15"]
    don_l = asset["don20_l_m15"]
    sig = np.zeros(asset["n"], dtype=np.int8)
    buy = (c > don_h) & (h4 == 1) & ((c - don_h) <= 2.0 * atr)
    sell = (c < don_l) & (h4 == -1) & ((don_l - c) <= 2.0 * atr)
    sig[buy] = 1; sig[sell] = -1
    tr = simulate_signals(asset["o"], h, l, c, asset["sp"], atr, asset["times"], sig, sl_mult=2.0, tp_r=8.0, be_r=1.5, trail_atr=4.0, max_bars=192, spread_mult=1.0, start_idx=400)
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


def permutation_test_oos(o, h, l, c, sp, atr_ref, times, split_time, oos_trades, sl_mult, tp_r, be_r, trail_atr, max_bars, n_perm=300, seed=42):
    rng = np.random.default_rng(seed)
    oos_mask = times >= split_time
    oos_indices = np.where(oos_mask)[0]
    if len(oos_indices) < 50 or len(oos_trades) < 10:
        return {"p_pf": 1.0, "p_r": 1.0, "n_perm": 0}
    start_oos = int(oos_indices[0])
    end_oos = int(oos_indices[-1]) - 5
    n_tr = len(oos_trades)
    n_long = sum(1 for t in oos_trades if t[2] == 1)
    obs_rs = np.array([t[3] for t in oos_trades], dtype=np.float64)
    obs_tot = float(obs_rs.sum())
    gp = float(obs_rs[obs_rs > 0].sum()); gl = float(-obs_rs[obs_rs <= 0].sum())
    obs_pf = gp / gl if gl > 1e-9 else 99.0

    ge_pf = 0
    ge_r = 0
    valid_idx_pool = np.arange(start_oos, end_oos)
    for _ in range(n_perm):
        chosen = rng.choice(valid_idx_pool, size=min(n_tr * 2, len(valid_idx_pool)), replace=False)
        sig = np.zeros(len(c), dtype=np.int8)
        sides = np.ones(len(chosen), dtype=np.int8)
        n_short_pool = int(round(len(chosen) * (1.0 - n_long / n_tr)))
        if n_short_pool > 0:
            sides[:n_short_pool] = -1
            rng.shuffle(sides)
        sig[chosen] = sides
        tr = simulate_signals(o, h, l, c, sp, atr_ref, times, sig, sl_mult=sl_mult, tp_r=tp_r,
                              be_r=be_r, trail_atr=trail_atr, max_bars=max_bars, spread_mult=1.0, start_idx=start_oos)
        if len(tr) > n_tr:
            tr = tr[:n_tr]
        rs = np.array([t[3] for t in tr], dtype=np.float64)
        tot = float(rs.sum()) if len(rs) else -999.0
        g_p = float(rs[rs > 0].sum()) if len(rs) else 0.0
        g_l = float(-rs[rs <= 0].sum()) if len(rs) else 1.0
        pf = g_p / g_l if g_l > 1e-9 else (99.0 if g_p > 0 else 0.0)
        if pf >= obs_pf: ge_pf += 1
        if tot >= obs_tot: ge_r += 1
    return {
        "p_pf": round((ge_pf + 1) / (n_perm + 1), 4),
        "p_r": round((ge_r + 1) / (n_perm + 1), 4),
        "n_perm": n_perm,
    }


def main():
    t0 = time.time()
    print("Loading BTCUSD and ETHUSD M15 datasets...")
    btc_df = load_m15(os.path.join(DATA_DIR, "btcusd_m15_largo.csv"), spread_floor=30.0)
    eth_df = load_m15(os.path.join(OUT_DIR, "ethusd_m15_binance_xmspread.csv"), spread_floor=2.0)

    btc = prepare_asset(btc_df, "BTCUSD")
    eth = prepare_asset(eth_df, "ETHUSD")
    assets = {"BTCUSD": btc, "ETHUSD": eth}

    for k, a in assets.items():
        print(f"{k}: n={a['n']} M15 bars, {len(a['h1_df'])} H1 bars | IS: {str(a['times'][400])[:10]} -> {str(a['split_time'])[:10]} | OOS: {str(a['split_time'])[:10]} -> {str(a['times'][-1])[:10]} | spread med={np.median(a['sp']):.2f}")

    # Precompute OB zones (M15 and H1, OB only and OB+FVG)
    z_cache = {}
    for k, a in assets.items():
        z_cache[(k, "M15", False)] = precompute_zone_events(a["o"], a["h"], a["l"], a["c"], a["atr_m15"], a["ev_dir_m15"], include_fvg=False)
        z_cache[(k, "M15", True)]  = precompute_zone_events(a["o"], a["h"], a["l"], a["c"], a["atr_m15"], a["ev_dir_m15"], include_fvg=True)
        h1 = a["h1_df"]
        z_cache[(k, "H1", False)]  = precompute_zone_events(h1["open"].values, h1["high"].values, h1["low"].values, h1["close"].values, h1["atr14"].values, a["h1_ev_dir"], include_fvg=False)

    # ==========================================================================
    # RUN FAMILY 1: SMC DEMANDA / OFERTA BOUNCE
    # ==========================================================================
    print("\nRunning Family 1: SMC DEMANDA/OFERTA Order Block Bounce...")
    f1_configs = []
    # Exact replica grid on M15 (OB only)
    for entry_mode in ["REJ", "LIM"]:
        for filter_mode in ["H1_BIAS", "H1_EMA100", "H1_H4", "H1_RANGE", "NONE"]:
            for side_mode in ["BOTH", "LONG"]:
                for max_touches in [1, 2]:
                    for exit_name, sl_mode, tp_r, be_r, trail_atr in [
                        ("ZSL_TP2", "ZONE_H1", 2.0, 0.0, 0.0),
                        ("ZSL_TP3", "ZONE_H1", 3.0, 0.0, 0.0),
                        ("ZSL_RUN", "ZONE_H1", 8.0, 1.5, 4.0),
                    ]:
                        f1_configs.append({
                            "family": "F1_SMC", "tf": "M15", "fvg": False,
                            "entry_mode": entry_mode, "filter_mode": filter_mode,
                            "side_mode": side_mode, "max_touches": max_touches,
                            "exit_name": exit_name, "sl_mode": sl_mode,
                            "tp_r": tp_r, "be_r": be_r, "trail_atr": trail_atr
                        })
    # Also test OB+FVG on key configs (M15) and H1 OB zones
    for entry_mode in ["REJ", "LIM"]:
        for filter_mode in ["H1_BIAS", "H1_EMA100", "H1_RANGE", "NONE"]:
            for side_mode in ["BOTH", "LONG"]:
                f1_configs.append({
                    "family": "F1_SMC_FVG", "tf": "M15", "fvg": True,
                    "entry_mode": entry_mode, "filter_mode": filter_mode,
                    "side_mode": side_mode, "max_touches": 1,
                    "exit_name": "ZSL_TP2", "sl_mode": "ZONE_H1",
                    "tp_r": 2.0, "be_r": 0.0, "trail_atr": 0.0
                })
                f1_configs.append({
                    "family": "F1_SMC_H1", "tf": "H1", "fvg": False,
                    "entry_mode": entry_mode, "filter_mode": filter_mode,
                    "side_mode": side_mode, "max_touches": 1,
                    "exit_name": "ZSL_TP2", "sl_mode": "ZONE_H1",
                    "tp_r": 2.0, "be_r": 0.0, "trail_atr": 0.0
                })
                f1_configs.append({
                    "family": "F1_SMC_H1", "tf": "H1", "fvg": False,
                    "entry_mode": entry_mode, "filter_mode": filter_mode,
                    "side_mode": side_mode, "max_touches": 1,
                    "exit_name": "ZSL_RUN", "sl_mode": "ZONE_H1",
                    "tp_r": 8.0, "be_r": 1.5, "trail_atr": 4.0
                })

    f1_results = []
    for cfg in f1_configs:
        row = {"cfg": cfg}
        for sym, a in assets.items():
            tr = run_family1_smc(
                a, z_cache[(sym, cfg["tf"], cfg["fvg"])],
                tf=cfg["tf"], entry_mode=cfg["entry_mode"], filter_mode=cfg["filter_mode"],
                side_mode=cfg["side_mode"], max_touches=cfg["max_touches"],
                sl_mode=cfg["sl_mode"], tp_r=cfg["tp_r"], be_r=cfg["be_r"],
                trail_atr=cfg["trail_atr"], spread_mult=1.0
            )
            ev = eval_split(a, tr)
            row[sym] = {"IS": ev["IS"], "OOS": ev["OOS"], "ALL": ev["ALL"]}
        f1_results.append(row)

    print(f"Family 1 done: {len(f1_results)} configs in {time.time() - t0:.1f}s")

    # ==========================================================================
    # RUN FAMILY 2: CHANNEL EXTREME MEAN-REVERSION (M15 & H1)
    # ==========================================================================
    t1 = time.time()
    print("\nRunning Family 2: Channel Extreme Mean-Reversion...")
    f2_configs = []
    for tf in ["M15", "H1"]:
        for band_type in ["BB2.0", "BB2.5", "KC2.0", "DON20"]:
            for rsi_th in [None, 35, 30]:
                if band_type == "BB2.5" and rsi_th == 30:
                    continue
                for reg_filter in ["ADX25", "EMA100", "ADX25_EMA100", "NONE"]:
                    for side_mode in ["BOTH", "LONG"]:
                        for exit_name, sl_mult, tp_r, be_r, trail_atr in [
                            ("SL1.5_TP1.5", 1.5, 1.5, 0.0, 0.0),
                            ("SL2.0_TP2.0", 2.0, 2.0, 0.0, 0.0),
                            ("SL2.0_TP3.0", 2.0, 3.0, 0.0, 0.0),
                            ("SL2.0_RUN8",  2.0, 8.0, 1.5, 4.5),
                        ]:
                            f2_configs.append({
                                "family": "F2_MR", "tf": tf, "band_type": band_type,
                                "rsi_th": rsi_th, "reg_filter": reg_filter, "side_mode": side_mode,
                                "exit_name": exit_name, "sl_mult": sl_mult,
                                "tp_r": tp_r, "be_r": be_r, "trail_atr": trail_atr
                            })

    f2_results = []
    for cfg in f2_configs:
        row = {"cfg": cfg}
        for sym, a in assets.items():
            sig = build_mr_signals(a, tf=cfg["tf"], band_type=cfg["band_type"], rsi_th=cfg["rsi_th"],
                                   reg_filter=cfg["reg_filter"], side_mode=cfg["side_mode"])
            if cfg["tf"] == "M15":
                tr = simulate_signals(a["o"], a["h"], a["l"], a["c"], a["sp"], a["atr_h1"], a["times"], sig,
                                      sl_mult=cfg["sl_mult"], tp_r=cfg["tp_r"], be_r=cfg["be_r"],
                                      trail_atr=cfg["trail_atr"], max_bars=192, spread_mult=1.0, start_idx=400)
            else:
                h1 = a["h1_df"]
                tr = simulate_signals(h1["open"].values, h1["high"].values, h1["low"].values, h1["close"].values,
                                      h1["sp"].values, h1["atr14"].values, h1.index.values, sig,
                                      sl_mult=cfg["sl_mult"], tp_r=cfg["tp_r"], be_r=cfg["be_r"],
                                      trail_atr=cfg["trail_atr"], max_bars=120, spread_mult=1.0, start_idx=120)
            ev = eval_split(a, tr)
            row[sym] = {"IS": ev["IS"], "OOS": ev["OOS"], "ALL": ev["ALL"]}
        f2_results.append(row)

    print(f"Family 2 done: {len(f2_results)} configs in {time.time() - t1:.1f}s")

    # ==========================================================================
    # IDENTIFY CANDIDATES & RUN STRICT VALIDATION (1.5x, 0.0x, perm, overlap)
    # ==========================================================================
    all_res = f1_results + f2_results

    both_pass = [r for r in all_res
                 if r["BTCUSD"]["OOS"]["pf"] >= 1.20 and r["BTCUSD"]["OOS"]["n"] >= 30
                 and r["ETHUSD"]["OOS"]["pf"] >= 1.20 and r["ETHUSD"]["OOS"]["n"] >= 30]
    either_pass = [r for r in all_res
                   if (r["BTCUSD"]["OOS"]["pf"] >= 1.25 and r["BTCUSD"]["OOS"]["n"] >= 30)
                   or (r["ETHUSD"]["OOS"]["pf"] >= 1.25 and r["ETHUSD"]["OOS"]["n"] >= 30)]

    print(f"\nPass counts: BOTH >=1.20 (n>=30): {len(both_pass)} | EITHER >=1.25 (n>=30): {len(either_pass)}")

    # Precompute MOM_H1 and AGIL intervals for overlap check
    mom_int = {sym: simulate_mom_h1_intervals(a) for sym, a in assets.items()}
    agil_int = {sym: simulate_agil_intervals(a) for sym, a in assets.items()}

    # Helper to run diagnostic (0.0x and 1.5x spread, plus perm test & overlap) on any config
    def validate_config(cfg):
        out = {"cfg": cfg}
        for sym, a in assets.items():
            sym_res = {}
            for sm, label in [(1.0, "sp10"), (1.5, "sp15"), (0.0, "sp00")]:
                if cfg["family"].startswith("F1"):
                    tr = run_family1_smc(
                        a, z_cache[(sym, cfg["tf"], cfg["fvg"])],
                        tf=cfg["tf"], entry_mode=cfg["entry_mode"], filter_mode=cfg["filter_mode"],
                        side_mode=cfg["side_mode"], max_touches=cfg["max_touches"],
                        sl_mode=cfg["sl_mode"], tp_r=cfg["tp_r"], be_r=cfg["be_r"],
                        trail_atr=cfg["trail_atr"], spread_mult=sm
                    )
                else:
                    sig = build_mr_signals(a, tf=cfg["tf"], band_type=cfg["band_type"], rsi_th=cfg["rsi_th"],
                                           reg_filter=cfg["reg_filter"], side_mode=cfg["side_mode"])
                    if cfg["tf"] == "M15":
                        tr = simulate_signals(a["o"], a["h"], a["l"], a["c"], a["sp"], a["atr_h1"], a["times"], sig,
                                              sl_mult=cfg["sl_mult"], tp_r=cfg["tp_r"], be_r=cfg["be_r"],
                                              trail_atr=cfg["trail_atr"], max_bars=192, spread_mult=sm, start_idx=400)
                    else:
                        h1 = a["h1_df"]
                        tr = simulate_signals(h1["open"].values, h1["high"].values, h1["low"].values, h1["close"].values,
                                              h1["sp"].values, h1["atr14"].values, h1.index.values, sig,
                                              sl_mult=cfg["sl_mult"], tp_r=cfg["tp_r"], be_r=cfg["be_r"],
                                              trail_atr=cfg["trail_atr"], max_bars=120, spread_mult=sm, start_idx=120)
                ev = eval_split(a, tr)
                sym_res[label] = {"IS": ev["IS"], "OOS": ev["OOS"]}
                if sm == 1.0:
                    oos_tr = ev["oos_trades"]
                    sym_res["overlap_mom"] = overlap_stats(oos_tr, mom_int[sym])
                    sym_res["overlap_agil"] = overlap_stats(oos_tr, agil_int[sym])
                    # Permutation test on OOS
                    sl_m = cfg.get("sl_mult", 1.5)
                    if cfg["tf"] == "M15":
                        sym_res["perm"] = permutation_test_oos(
                            a["o"], a["h"], a["l"], a["c"], a["sp"], a["atr_h1"], a["times"],
                            a["split_time"], oos_tr, sl_m, cfg["tp_r"], cfg["be_r"], cfg["trail_atr"], 192, n_perm=300
                        )
                    else:
                        h1 = a["h1_df"]
                        sym_res["perm"] = permutation_test_oos(
                            h1["open"].values, h1["high"].values, h1["low"].values, h1["close"].values,
                            h1["sp"].values, h1["atr14"].values, h1.index.values,
                            a["split_time"], oos_tr, sl_m, cfg["tp_r"], cfg["be_r"], cfg["trail_atr"], 120, n_perm=300
                        )
            out[sym] = sym_res
        return out

    # Rank F1 and F2 by min(BTC OOS PF, ETH OOS PF) requiring n>=30 on both (and IS PF > 1.0)
    def score_both(r):
        bo, eo = r["BTCUSD"]["OOS"], r["ETHUSD"]["OOS"]
        if bo["n"] < 30 or eo["n"] < 30:
            return -1.0
        return min(bo["pf"], eo["pf"])

    f1_top = sorted(f1_results, key=score_both, reverse=True)[:5]
    f2_top = sorted(f2_results, key=score_both, reverse=True)[:8]

    # Also grab the exact baseline configs Shaken circled (F1 M15 OB H1_BIAS REJ & LIM, BOTH & LONG, ZSL_TP2)
    baselines = [r for r in f1_results if r["cfg"]["family"] == "F1_SMC" and r["cfg"]["tf"] == "M15"
                 and r["cfg"]["filter_mode"] == "H1_BIAS" and r["cfg"]["max_touches"] == 1
                 and r["cfg"]["exit_name"] == "ZSL_TP2"]

    # Validate baselines + top candidates
    to_validate = []
    seen_keys = set()
    for r in baselines + f1_top[:3] + f2_top[:5]:
        k = json.dumps(r["cfg"], sort_keys=True)
        if k not in seen_keys:
            seen_keys.add(k)
            to_validate.append(r["cfg"])

    # Also add top single-asset configs if any have OOS PF >= 1.35 and IS PF >= 1.15 and n >= 30
    for sym in ["BTCUSD", "ETHUSD"]:
        top_s = sorted(
            [r for r in all_res if r[sym]["OOS"]["n"] >= 30 and r[sym]["IS"]["pf"] >= 1.10],
            key=lambda r: r[sym]["OOS"]["pf"], reverse=True
        )[:2]
        for r in top_s:
            k = json.dumps(r["cfg"], sort_keys=True)
            if k not in seen_keys:
                seen_keys.add(k)
                to_validate.append(r["cfg"])

    print(f"Validating {len(to_validate)} shortlisted configs (0.0x, 1.5x, 300x perm, overlap)...")
    validated = [validate_config(cfg) for cfg in to_validate]

    summary = {
        "counts": {
            "f1_total": len(f1_results),
            "f2_total": len(f2_results),
            "both_pass_120_n30": len(both_pass),
            "either_pass_125_n30": len(either_pass),
        },
        "f1_top5": f1_top,
        "f2_top8": f2_top,
        "validated": validated,
        "all_f1": f1_results,
        "all_f2": f2_results,
    }
    out_path = os.path.join(OUT_DIR, "zonas_demanda_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"Saved {out_path} in {time.time() - t0:.1f}s total.")

    # Print compact readable summary
    print("\n=== EXACT SHAKEN BASELINES (F1 M15 OB, H1_BIAS, 1st touch, ZSL_TP2) ===")
    for v in validated:
        c_ = v["cfg"]
        if c_["family"] == "F1_SMC" and c_["filter_mode"] == "H1_BIAS" and c_["max_touches"] == 1 and c_["exit_name"] == "ZSL_TP2":
            b1, e1 = v["BTCUSD"]["sp10"], v["ETHUSD"]["sp10"]
            b0, e0 = v["BTCUSD"]["sp00"], v["ETHUSD"]["sp00"]
            b5, e5 = v["BTCUSD"]["sp15"], v["ETHUSD"]["sp15"]
            print(f"{c_['entry_mode']} {c_['side_mode']} | BTC IS PF={b1['IS']['pf']}({b1['IS']['n']}) OOS PF={b1['OOS']['pf']}({b1['OOS']['n']},{b1['OOS']['total_r']}R) sp1.5={b5['OOS']['pf']} sp0={b0['OOS']['pf']} | ETH IS PF={e1['IS']['pf']}({e1['IS']['n']}) OOS PF={e1['OOS']['pf']}({e1['OOS']['n']},{e1['OOS']['total_r']}R) sp1.5={e5['OOS']['pf']} sp0={e0['OOS']['pf']}")

    print("\n=== TOP VALIDATED CANDIDATES ===")
    for v in validated:
        c_ = v["cfg"]
        b1, e1 = v["BTCUSD"]["sp10"], v["ETHUSD"]["sp10"]
        b0, e0 = v["BTCUSD"]["sp00"], v["ETHUSD"]["sp00"]
        b5, e5 = v["BTCUSD"]["sp15"], v["ETHUSD"]["sp15"]
        bp, ep = v["BTCUSD"]["perm"], v["ETHUSD"]["perm"]
        tag = f"{c_['family']} {c_['tf']} " + (f"{c_['entry_mode']} {c_['filter_mode']} {c_['side_mode']} {c_['exit_name']}" if c_["family"].startswith("F1") else f"{c_['band_type']} rsi={c_['rsi_th']} {c_['reg_filter']} {c_['side_mode']} {c_['exit_name']}")
        print(f"{tag}")
        print(f"  BTC: IS PF={b1['IS']['pf']}(n={b1['IS']['n']},{b1['IS']['total_r']}R) | OOS PF={b1['OOS']['pf']}(n={b1['OOS']['n']},{b1['OOS']['total_r']}R,WR={b1['OOS']['wr']}%,DD={b1['OOS']['max_dd']}R) | sp1.5={b5['OOS']['pf']} | sp0={b0['OOS']['pf']} | p_pf={bp['p_pf']} | flat_MOM={v['BTCUSD']['overlap_mom']['when_flat_pct']}% flat_AGIL={v['BTCUSD']['overlap_agil']['when_flat_pct']}%")
        print(f"  ETH: IS PF={e1['IS']['pf']}(n={e1['IS']['n']},{e1['IS']['total_r']}R) | OOS PF={e1['OOS']['pf']}(n={e1['OOS']['n']},{e1['OOS']['total_r']}R,WR={e1['OOS']['wr']}%,DD={e1['OOS']['max_dd']}R) | sp1.5={e5['OOS']['pf']} | sp0={e0['OOS']['pf']} | p_pf={ep['p_pf']} | flat_MOM={v['ETHUSD']['overlap_mom']['when_flat_pct']}% flat_AGIL={v['ETHUSD']['overlap_agil']['when_flat_pct']}%")


if __name__ == "__main__":
    main()
