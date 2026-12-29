
import os, json
import numpy as np
import pandas as pd
import sys
sys.path.insert(0, r"C:\Users\Shaken\Documents\mesa_trading_btc\research\cripto_lab")

# Import helper functions without re-running stage1 main block: let's define clean standalone module helpers
REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
DATA_DIR = os.path.join(REPO, "data")
OUT_DIR = os.path.join(REPO, "research", "cripto_lab")

def load_data(fn, start_date="2021-01-01", end_date="2026-12-06", spread_floor=30.0):
    df = pd.read_csv(os.path.join(DATA_DIR, fn))
    df["time"] = pd.to_datetime(df["time"])
    df = df[(df["time"] >= start_date) & (df["time"] <= end_date)].reset_index(drop=True)
    df["spread_usd"] = np.maximum(df["spread"].values * 0.01, spread_floor)
    return df

def calc_ind(df):
    o = df["open"].values.astype(np.float64)
    h = df["high"].values.astype(np.float64)
    l = df["low"].values.astype(np.float64)
    c = df["close"].values.astype(np.float64)
    sp = df["spread_usd"].values.astype(np.float64)
    n = len(c)
    prev_c = np.roll(c, 1); prev_c[0] = c[0]
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev_c), np.abs(l - prev_c)))
    atr14 = pd.Series(tr).ewm(alpha=1/14, adjust=False).mean().values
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

    # H4 resampled trend (no lookahead: ffill closed H4 bars)
    df_tmp = df[["time", "open", "high", "low", "close"]].set_index("time")
    h4 = df_tmp.resample("4h").agg({"open":"first","high":"max","low":"min","close":"last"}).dropna()
    h4["ema20"] = h4["close"].ewm(span=20, adjust=False).mean()
    h4["ema50"] = h4["close"].ewm(span=50, adjust=False).mean()
    # ADX on H4
    h4_pc = h4["close"].shift(1).fillna(h4["close"])
    h4_tr = np.maximum(h4["high"]-h4["low"], np.maximum((h4["high"]-h4_pc).abs(), (h4["low"]-h4_pc).abs()))
    h4_up = h4["high"].diff().fillna(0.0)
    h4_dn = (-h4["low"].diff()).fillna(0.0)
    h4_pdm = np.where((h4_up > h4_dn) & (h4_up > 0), h4_up, 0.0)
    h4_mdm = np.where((h4_dn > h4_up) & (h4_dn > 0), h4_dn, 0.0)
    h4_str = pd.Series(h4_tr, index=h4.index).ewm(alpha=1/14, adjust=False).mean()
    h4_sp = pd.Series(h4_pdm, index=h4.index).ewm(alpha=1/14, adjust=False).mean()
    h4_sm = pd.Series(h4_mdm, index=h4.index).ewm(alpha=1/14, adjust=False).mean()
    h4_pdi = 100.0 * h4_sp / h4_str.replace(0, 1e-9)
    h4_mdi = 100.0 * h4_sm / h4_str.replace(0, 1e-9)
    h4_dx = 100.0 * (h4_pdi - h4_mdi).abs() / (h4_pdi + h4_mdi).replace(0, 1e-9)
    h4["adx"] = h4_dx.ewm(alpha=1/14, adjust=False).mean()
    # Shift by 1 H4 bar so H1 only sees CLOSED H4 bar!
    h4_closed = h4[["ema20", "ema50", "adx"]].shift(1)
    h4_aligned = h4_closed.reindex(df_tmp.index, method="ffill")
    h4_dir = np.where((h4_aligned["adx"] >= 20) & (h4_aligned["ema20"] > h4_aligned["ema50"]), 1,
             np.where((h4_aligned["adx"] >= 20) & (h4_aligned["ema20"] < h4_aligned["ema50"]), -1, 0))

    s_h = pd.Series(h); s_l = pd.Series(l)
    don_h = {}; don_l = {}
    for w in [15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 200]:
        don_h[w] = s_h.rolling(w).max().shift(1).values
        don_l[w] = s_l.rolling(w).min().shift(1).values

    return {
        "time": df["time"].values, "o": o, "h": h, "l": l, "c": c, "sp": sp, "n": n,
        "atr14": atr14, "ema20": ema20, "ema50": ema50, "ema100": ema100, "ema200": ema200,
        "adx14": adx14, "h4_dir": h4_dir, "don_h": don_h, "don_l": don_l,
    }

def sim(ind, sig_arr, sl_mult=1.8, tp_r=12.0, be_r=2.0, be_buf=0.10, trail_atr=4.5, max_bars=168, spread_mult=1.0, start_idx=250):
    o, h, l, c, sp, atr, times, n = ind["o"], ind["h"], ind["l"], ind["c"], ind["sp"], ind["atr14"], ind["time"], ind["n"]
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
        for j in range(ent_idx, min(ent_idx + max_bars + 1, n)):
            sp_j = sp[j] * spread_mult
            if s == 1:
                if l[j] <= cur_sl:
                    exit_px = cur_sl; exit_idx = j; reason = "SL" if cur_sl <= entry else "TRAIL"; break
                if h[j] >= tp:
                    exit_px = tp; exit_idx = j; reason = "TP"; break
                if h[j] > best_fav: best_fav = h[j]
                if be_r > 0 and (not be_done) and ((best_fav - entry) / risk) >= be_r:
                    cur_sl = max(cur_sl, entry + be_buf * risk); be_done = True
                if trail_atr > 0:
                    tr_sl = best_fav - trail_atr * a
                    if tr_sl > cur_sl: cur_sl = tr_sl
            else:
                ask_h = h[j] + sp_j; ask_l = l[j] + sp_j
                if ask_h >= cur_sl:
                    exit_px = cur_sl; exit_idx = j; reason = "SL" if cur_sl >= entry else "TRAIL"; break
                if ask_l <= tp:
                    exit_px = tp; exit_idx = j; reason = "TP"; break
                if ask_l < best_fav: best_fav = ask_l
                if be_r > 0 and (not be_done) and ((entry - best_fav) / risk) >= be_r:
                    cur_sl = min(cur_sl, entry - be_buf * risk); be_done = True
                if trail_atr > 0:
                    tr_sl = best_fav + trail_atr * a
                    if tr_sl < cur_sl: cur_sl = tr_sl
        pnl_r = (exit_px - entry) / risk if s == 1 else (entry - exit_px) / risk
        trades.append({
            "ent_idx": ent_idx, "exit_idx": exit_idx,
            "ent_time": times[ent_idx], "exit_time": times[exit_idx],
            "side": int(s), "r": float(pnl_r), "reason": reason,
            "h4_dir_at_ent": int(ind["h4_dir"][i]),
        })
        i = exit_idx + 1
    return trades

def stats(trades, split_idx, n_bars):
    def calc(tl, nb):
        if not tl:
            return {"n":0,"tpm":0.0,"wr":0.0,"pf":0.0,"tot_r":0.0,"avg_r":0.0,"dd":0.0,"g3":0,"pw":0.0,"pd":0.0}
        rs = np.array([t["r"] for t in tl], dtype=np.float64)
        w = rs[rs > 0].sum(); ls = -rs[rs < 0].sum()
        pf = w / ls if ls > 0 else (99.0 if w > 0 else 0.0)
        eq = np.cumsum(rs)
        pk = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
        dd = float(np.max(pk - eq))
        df_t = pd.DataFrame({"t": pd.to_datetime([t["exit_time"] for t in tl]), "r": rs})
        wk = df_t.groupby(df_t["t"].dt.to_period("W"))["r"].sum()
        dy = df_t.groupby(df_t["t"].dt.date)["r"].sum()
        months = max(nb / 720.0, 1e-6)
        return {
            "n": len(tl), "tpm": round(len(tl)/months, 2), "wr": round(100*np.mean(rs>0), 1),
            "pf": round(float(pf), 3), "tot_r": round(float(rs.sum()), 2), "avg_r": round(float(rs.mean()), 3),
            "dd": round(dd, 2), "g3": int(np.sum(rs >= 3.0)),
            "pw": round(100*(wk>0).mean(), 1) if len(wk) else 0.0,
            "pd": round(100*(dy>0).mean(), 1) if len(dy) else 0.0,
        }
    return {
        "IS": calc([t for t in trades if t["ent_idx"] < split_idx], split_idx - 250),
        "OOS": calc([t for t in trades if t["ent_idx"] >= split_idx], n_bars - split_idx),
        "ALL": calc(trades, n_bars - 250),
    }

def gen_mom_h1(ind, n_don=30, ema_f=0, max_chase=2.0, dir_mode="both"):
    c, atr = ind["c"], ind["atr14"]
    dh, dl = ind["don_h"][n_don], ind["don_l"][n_don]
    buy = (c > dh) & ((c - dh) <= max_chase * atr)
    sell = (c < dl) & ((dl - c) <= max_chase * atr)
    if ema_f == 50:
        buy &= (c > ind["ema50"]); sell &= (c < ind["ema50"])
    elif ema_f == 100:
        buy &= (c > ind["ema100"]); sell &= (c < ind["ema100"])
    elif ema_f == 200:
        buy &= (c > ind["ema200"]); sell &= (c < ind["ema200"])
    sig = np.zeros(ind["n"], dtype=np.int8)
    if dir_mode in ("both", "long"): sig[buy] = 1
    if dir_mode in ("both", "short"): sig[sell] = -1
    return sig

# Baselines: DON (200 H1 long-only) and AGIL_H1 (H1+H4 aligned continuation)
def gen_don_baseline(ind):
    sig = np.zeros(ind["n"], dtype=np.int8)
    buy = (ind["c"] > ind["don_h"][200]) & (ind["c"] > ind["ema200"])
    sig[buy] = 1
    return sig

def gen_agil_baseline(ind):
    # H1+H4 aligned trend + pullback/breakout continuation
    c, o, h, l, atr = ind["c"], ind["o"], ind["h"], ind["l"], ind["atr14"]
    e20, e50 = ind["ema20"], ind["ema50"]
    h1_up = (e20 > e50) & (ind["adx14"] >= 20)
    h1_dn = (e20 < e50) & (ind["adx14"] >= 20)
    rng = h - l
    ok = (rng >= 0.5 * atr) & (rng <= 2.2 * atr)
    buy = h1_up & (ind["h4_dir"] == 1) & (c > e20) & (c > o) & (l <= e20 + 0.25 * atr) & ok
    sell = h1_dn & (ind["h4_dir"] == -1) & (c < e20) & (c < o) & (h >= e20 - 0.25 * atr) & ok
    sig = np.zeros(ind["n"], dtype=np.int8)
    sig[buy] = 1; sig[sell] = -1
    return sig

btc_df = load_data("btcusd_h1_multi.csv", "2021-01-01", "2026-12-06", 30.0)
eth_df = load_data("ethusd_h1_multi.csv", "2021-01-01", "2026-12-06", 2.0)
btc_ind = calc_ind(btc_df)
eth_ind = calc_ind(eth_df)
btc_split = int(btc_ind["n"] * 0.60)
eth_split = int(eth_ind["n"] * 0.60)

# 1. Clean deep grid on C_DON_RAPIDO (NO destructive 0.15 spread/atr cutoff)
rows = []
for n_don in [20, 25, 30, 35, 40, 50, 55]:
    for ema_f in [0, 100, 200]:
        for sl_m in [1.5, 1.8, 2.0, 2.2]:
            for be_r in [0.0, 1.5, 2.0]:
                for tr_m in [4.0, 4.5, 5.0, 6.0]:
                    tb = sim(btc_ind, gen_mom_h1(btc_ind, n_don, ema_f), sl_m, 12.0, be_r, 0.10, tr_m, 168)
                    te = sim(eth_ind, gen_mom_h1(eth_ind, n_don, ema_f), sl_m, 12.0, be_r, 0.10, tr_m, 168)
                    rb = stats(tb, btc_split, btc_ind["n"])
                    re = stats(te, eth_split, eth_ind["n"])
                    rows.append({"p":{"n":n_don,"ema":ema_f,"sl":sl_m,"be":be_r,"tr":tr_m}, "BTC":rb, "ETH":re})

all4 = [x for x in rows if x["BTC"]["IS"]["pf"]>1.0 and x["BTC"]["OOS"]["pf"]>1.0 and x["ETH"]["IS"]["pf"]>1.0 and x["ETH"]["OOS"]["pf"]>1.0]
all4_110 = [x for x in all4 if min(x["BTC"]["IS"]["pf"],x["BTC"]["OOS"]["pf"],x["ETH"]["IS"]["pf"],x["ETH"]["OOS"]["pf"]) >= 1.10]
print(f"=== CLEAN C_DON_RAPIDO GRID ({len(rows)} combos) ===")
print(f"4/4 PF > 1.00: {len(all4)}/{len(rows)} ({100*len(all4)/len(rows):.1f}%)")
print(f"4/4 PF >= 1.10: {len(all4_110)}/{len(rows)} ({100*len(all4_110)/len(rows):.1f}%)")

def score_row(x):
    b, e = x["BTC"], x["ETH"]
    pfs = [b["IS"]["pf"], b["OOS"]["pf"], e["IS"]["pf"], e["OOS"]["pf"]]
    rdd = (b["ALL"]["tot_r"]/max(b["ALL"]["dd"],1.0)) + (e["ALL"]["tot_r"]/max(e["ALL"]["dd"],1.0))
    return (min(pfs), rdd, sum(pfs)/4.0)

ranked = sorted(rows, key=score_row, reverse=True)
for k, x in enumerate(ranked[:8]):
    b, e = x["BTC"], x["ETH"]
    print(f"  #{k+1} {x['p']} | minPF={min(b['IS']['pf'],b['OOS']['pf'],e['IS']['pf'],e['OOS']['pf']):.3f}")
    print(f"     BTC: n={b['ALL']['n']} ({b['ALL']['tpm']}/m) WR={b['ALL']['wr']}% PF_IS={b['IS']['pf']} PF_OOS={b['OOS']['pf']} R={b['ALL']['tot_r']} DD={b['ALL']['dd']} (R/DD={b['ALL']['tot_r']/max(b['ALL']['dd'],1):.2f}) G3={b['ALL']['g3']} PW={b['ALL']['pw']}% PD={b['ALL']['pd']}%")
    print(f"     ETH: n={e['ALL']['n']} ({e['ALL']['tpm']}/m) WR={e['ALL']['wr']}% PF_IS={e['IS']['pf']} PF_OOS={e['OOS']['pf']} R={e['ALL']['tot_r']} DD={e['ALL']['dd']} (R/DD={e['ALL']['tot_r']/max(e['ALL']['dd'],1):.2f}) G3={e['ALL']['g3']} PW={e['ALL']['pw']}% PD={e['ALL']['pd']}%")

# Pick best clean winner
win_p = ranked[0]["p"]
print(f"\n=== VALIDATION SUITE FOR WINNER: {win_p} ===")

# A. Long vs Short breakdown
print("\n--- A. LONG vs SHORT BREAKDOWN ---")
for sym, ind, sp_i in [("BTCUSD", btc_ind, btc_split), ("ETHUSD", eth_ind, eth_split)]:
    for dm in ["both", "long", "short"]:
        t = sim(ind, gen_mom_h1(ind, win_p["n"], win_p["ema"], 2.0, dm), win_p["sl"], 12.0, win_p["be"], 0.10, win_p["tr"], 168)
        r = stats(t, sp_i, ind["n"])
        print(f"  {sym} [{dm:5s}]: n={r['ALL']['n']} ({r['ALL']['tpm']}/m) WR={r['ALL']['wr']}% PF_IS={r['IS']['pf']} PF_OOS={r['OOS']['pf']} R={r['ALL']['tot_r']} DD={r['ALL']['dd']} G3={r['ALL']['g3']}")

# B. Spread Stress Test (1.0x vs 1.5x)
print("\n--- B. SPREAD STRESS TEST (1.0x vs 1.5x) ---")
for sm in [1.0, 1.5]:
    for sym, ind, sp_i in [("BTCUSD", btc_ind, btc_split), ("ETHUSD", eth_ind, eth_split)]:
        t = sim(ind, gen_mom_h1(ind, win_p["n"], win_p["ema"]), win_p["sl"], 12.0, win_p["be"], 0.10, win_p["tr"], 168, spread_mult=sm)
        r = stats(t, sp_i, ind["n"])
        print(f"  {sym} spread={sm:.1f}x: n={r['ALL']['n']} PF_IS={r['IS']['pf']} PF_OOS={r['OOS']['pf']} R={r['ALL']['tot_r']} DD={r['ALL']['dd']} G3={r['ALL']['g3']}")

# C. Parameter Plateau (3x3x3 neighborhood around win_p)
print("\n--- C. PARAMETER PLATEAU (neighborhood around winner) ---")
n_list = [20, 25, 30, 35, 40, 50, 55]
sl_list = [1.5, 1.8, 2.0, 2.2]
tr_list = [4.0, 4.5, 5.0, 6.0]
def nbrs(val, lst):
    idx = lst.index(val)
    return lst[max(0, idx-1):min(len(lst), idx+2)]
n_nb = nbrs(win_p["n"], n_list)
sl_nb = nbrs(win_p["sl"], sl_list)
tr_nb = nbrs(win_p["tr"], tr_list)
nb_rows = [x for x in rows if x["p"]["ema"] == win_p["ema"] and x["p"]["be"] == win_p["be"]
           and x["p"]["n"] in n_nb and x["p"]["sl"] in sl_nb and x["p"]["tr"] in tr_nb]
nb_pos4 = sum(1 for x in nb_rows if x["BTC"]["IS"]["pf"]>1.0 and x["BTC"]["OOS"]["pf"]>1.0 and x["ETH"]["IS"]["pf"]>1.0 and x["ETH"]["OOS"]["pf"]>1.0)
nb_btc = sum(1 for x in nb_rows if x["BTC"]["IS"]["pf"]>1.0 and x["BTC"]["OOS"]["pf"]>1.0)
nb_eth = sum(1 for x in nb_rows if x["ETH"]["IS"]["pf"]>1.0 and x["ETH"]["OOS"]["pf"]>1.0)
print(f"  Neighborhood n={n_nb}, sl={sl_nb}, tr={tr_nb} (total={len(nb_rows)}):")
print(f"  BTC IS&OOS>1: {nb_btc}/{len(nb_rows)} ({100*nb_btc/len(nb_rows):.1f}%) | ETH IS&OOS>1: {nb_eth}/{len(nb_rows)} ({100*nb_eth/len(nb_rows):.1f}%) | ALL 4/4>1: {nb_pos4}/{len(nb_rows)} ({100*nb_pos4/len(nb_rows):.1f}%)")

# D. Portfolio Combination & Overlap with DON + AGIL
print("\n--- D. PORTFOLIO COMBINATION: DON + AGIL vs DON + AGIL + WINNER ---")
port_summary = {}
for sym, ind, sp_i in [("BTCUSD", btc_ind, btc_split), ("ETHUSD", eth_ind, eth_split)]:
    t_don = sim(ind, gen_don_baseline(ind), sl_mult=1.5, tp_r=12.0, be_r=0.0, trail_atr=6.0, max_bars=120)
    t_agil = sim(ind, gen_agil_baseline(ind), sl_mult=1.5, tp_r=12.0, be_r=2.0, be_buf=0.10, trail_atr=5.0, max_bars=168)
    t_win = sim(ind, gen_mom_h1(ind, win_p["n"], win_p["ema"]), win_p["sl"], 12.0, win_p["be"], 0.10, win_p["tr"], 168)

    # Check how many WINNER trades happen when H4 is lateral (h4_dir == 0) or when DON+AGIL have no open trade
    occ_base = np.zeros(ind["n"], dtype=bool)
    for t in t_don + t_agil:
        occ_base[t["ent_idx"]:t["exit_idx"]+1] = True
    win_when_flat = sum(1 for t in t_win if not occ_base[t["ent_idx"]])
    win_when_h4_lat = sum(1 for t in t_win if t["h4_dir_at_ent"] == 0)

    # Weekly R series for correlation
    def wk_series(tl):
        if not tl: return pd.Series(dtype=float)
        d = pd.DataFrame({"t": pd.to_datetime([t["exit_time"] for t in tl]), "r": [t["r"] for t in tl]})
        return d.groupby(d["t"].dt.to_period("W"))["r"].sum()
    w_don, w_agil, w_win = wk_series(t_don), wk_series(t_agil), wk_series(t_win)
    w_df = pd.concat({"DON": w_don, "AGIL": w_agil, "WIN": w_win}, axis=1).fillna(0.0)
    corr_don = float(w_df["WIN"].corr(w_df["DON"]))
    corr_agil = float(w_df["WIN"].corr(w_df["AGIL"]))

    # Combined trade streams sorted by exit_time
    comb_base = sorted(t_don + t_agil, key=lambda x: x["exit_idx"])
    comb_all = sorted(t_don + t_agil + t_win, key=lambda x: x["exit_idx"])

    s_don = stats(t_don, sp_i, ind["n"])
    s_agil = stats(t_agil, sp_i, ind["n"])
    s_win = stats(t_win, sp_i, ind["n"])
    s_base = stats(comb_base, sp_i, ind["n"])
    s_all = stats(comb_all, sp_i, ind["n"])

    print(f"\n  [{sym}]")
    for lbl, st in [("DON_200", s_don), ("AGIL_H1H4", s_agil), ("WINNER_MOM_H1", s_win), ("BASE(DON+AGIL)", s_base), ("ALL(DON+AGIL+WIN)", s_all)]:
        a = st["ALL"]
        print(f"    {lbl:18s}: n={a['n']:4d} ({a['tpm']:5.2f}/m) PF_IS={st['IS']['pf']:5.3f} PF_OOS={st['OOS']['pf']:5.3f} R={a['tot_r']:7.2f} DD={a['dd']:5.2f} (R/DD={a['tot_r']/max(a['dd'],1):4.2f}) G3={a['g3']:3d} PW={a['pw']:4.1f}% PD={a['pd']:4.1f}%")
    print(f"    Overlap: WIN opens {win_when_flat}/{len(t_win)} ({100*win_when_flat/max(len(t_win),1):.1f}%) trades while DON+AGIL are FLAT | {win_when_h4_lat}/{len(t_win)} ({100*win_when_h4_lat/max(len(t_win),1):.1f}%) when H4 is LATERAL")
    print(f"    Weekly R correlation: corr(WIN, DON)={corr_don:.3f} | corr(WIN, AGIL)={corr_agil:.3f}")
    port_summary[sym] = {
        "DON": s_don, "AGIL": s_agil, "WIN": s_win, "BASE": s_base, "ALL": s_all,
        "win_when_flat": win_when_flat, "win_total": len(t_win), "win_when_h4_lat": win_when_h4_lat,
        "corr_don": round(corr_don, 3), "corr_agil": round(corr_agil, 3),
    }

# Save full validation JSON
out_val = {
    "winner_params": win_p,
    "grid_total": len(rows),
    "grid_all4_pos": len(all4),
    "grid_all4_110": len(all4_110),
    "top8": ranked[:8],
    "plateau": {"n_nb": n_nb, "sl_nb": sl_nb, "tr_nb": tr_nb, "total": len(nb_rows), "btc_pos": nb_btc, "eth_pos": nb_eth, "all4_pos": nb_pos4},
    "portfolio": port_summary,
}
with open(os.path.join(OUT_DIR, "stage3_validation.json"), "w", encoding="utf-8") as fh:
    json.dump(out_val, fh, indent=2, default=str)
print("\nSaved stage3_validation.json")
