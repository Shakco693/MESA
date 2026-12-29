import os, json, time
import numpy as np
import pandas as pd

REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
OUT_DIR = os.path.join(REPO, "research", "gold_lab")

t0 = time.time()

# Import helpers from lab_gold
import sys
sys.path.insert(0, OUT_DIR)
import lab_gold as lg

# ---------------------------------------------------------
# 1. Exact Candidates for Deep Validation + Stress Tests
# ---------------------------------------------------------
SESS_LN = list(range(7, 20))

candidates = {
    "H0a_DON200_D1": (
        lg.sig_don(200, "D1_200", bidir=False),
        dict(sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=0.0, max_hold=120)
    ),
    "H1_MOM_D30_LONG_24h": (
        lg.sig_don(30, "H1_100", bidir=False, sess=None),
        dict(sl_atr=2.2, trail_atr=6.0, tp_r=12.0, be_r=1.5, be_buf=0.10, max_hold=168)
    ),
    "H1_MOM_D30_LONG_LNNY": (
        lg.sig_don(30, "H1_200", bidir=False, sess=SESS_LN),
        dict(sl_atr=2.2, trail_atr=6.0, tp_r=12.0, be_r=1.5, be_buf=0.10, max_hold=168)
    ),
    "H1_MOM_D30_BIDIR_LNNY": (
        lg.sig_don(30, "H1_200", bidir=True, sess=SESS_LN),
        dict(sl_atr=2.2, trail_atr=8.0, tp_r=12.0, be_r=1.5, be_buf=0.10, max_hold=168)
    ),
    "H2_ORB_LON_LONG_MH24": (
        lg.sig_orb([7,8,9,10,11], "H1_100", bidir=False, max_asia_atr=4.5, min_asia_atr=0.4),
        dict(sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=1.5, be_buf=0.10, max_hold=24)
    ),
    "H2_ORB_LON_LONG_MH96": (
        lg.sig_orb([7,8,9,10,11], "H1_100", bidir=False, max_asia_atr=4.5, min_asia_atr=0.4),
        dict(sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=1.5, be_buf=0.10, max_hold=96)
    ),
    "H2_ORB_LON_BIDIR_MH96": (
        lg.sig_orb([7,8,9,10,11], "H1_100", bidir=True, max_asia_atr=4.5, min_asia_atr=0.4),
        dict(sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=1.5, be_buf=0.10, max_hold=96)
    ),
    "H3_PULLBACK_LONG_24h": (
        lg.sig_pullback_h1("H1_200", adx_min=25.0, touch_atr=0.35, bidir=False, sess=None),
        dict(sl_atr=1.5, trail_atr=4.0, tp_r=12.0, be_r=1.5, be_buf=0.10, max_hold=120)
    ),
}

print("=== 1. STRESS TESTS (1.0x CSV, 1.5x CSV, $0.55 LIVE SPREAD) ===")
cand_trades = {}
cand_summary = {}
for name, (sig, kw) in candidates.items():
    tr1 = lg.simulate(sig, **kw, spread_mult=1.0)
    tr15 = lg.simulate(sig, **kw, spread_mult=1.5)
    tr55 = lg.simulate(sig, **kw, fixed_spread=0.55)
    m1 = lg.calc_metrics(tr1)
    m15 = lg.calc_metrics(tr15)
    m55 = lg.calc_metrics(tr55)
    cand_trades[name] = tr1
    cand_summary[name] = {"base": m1, "stress_15x": m15, "live_055": m55}
    print(f"  {name:23s} | n={m1['n']:3d} ({m1['tpm']:4.1f}/m) WR={m1['wr']:4.1f}% | IS={m1['pf_is']:.3f} OOS={m1['pf_oos']:.3f} R={m1['r_tot']:+7.2f} DD={m1['dd']:5.2f} R/DD={m1['r_dd']:4.2f} G3R={m1['golazos']:2d} | 1.5x: OOS={m15['pf_oos']:.3f} R={m15['r_tot']:+6.1f} | $0.55: OOS={m55['pf_oos']:.3f} R={m55['r_tot']:+6.1f}")

# ---------------------------------------------------------
# 2. Drift / Random-Entry Monte Carlo Benchmark (200 random portfolios)
# ---------------------------------------------------------
print("\n=== 2. MONTE CARLO VS RANDOM ENTRIES IN SAME TREND REGIME (200 portfolios) ===")
rng = np.random.default_rng(42)
mc_results = {}
for name, regime_mask in [
    ("H0a_DON200_D1", (lg.C > lg.ema200_d1_h1) & (~np.isnan(lg.ema200_d1_h1))),
    ("H1_MOM_D30_LONG_24h", lg.C > lg.EMA100),
    ("H1_MOM_D30_LONG_LNNY", (lg.C > lg.EMA200) & np.isin(lg.hours_h1, SESS_LN)),
    ("H2_ORB_LON_LONG_MH24", (lg.C > lg.EMA100) & np.isin(lg.hours_h1, [7,8,9,10,11])),
    ("H2_ORB_LON_LONG_MH96", (lg.C > lg.EMA100) & np.isin(lg.hours_h1, [7,8,9,10,11])),
    ("H3_PULLBACK_LONG_24h", (lg.C > lg.EMA200) & (lg.EMA20 > lg.EMA50)),
]:
    _, kw = candidates[name]
    real_m = cand_summary[name]["base"]
    valid_idxs = np.where(regime_mask & (np.arange(lg.N_H1) >= 250) & (np.arange(lg.N_H1) < lg.N_H1 - 2))[0]
    p_fire = min(0.5, (real_m["n"] * 1.4) / max(len(valid_idxs), 1))
    rand_rs = []
    rand_pfs = []
    for _ in range(150):
        rsig = np.zeros(lg.N_H1, dtype=np.int8)
        picks = valid_idxs[rng.random(len(valid_idxs)) < p_fire]
        rsig[picks] = 1
        rtr = lg.simulate(rsig, **kw, spread_mult=1.0)
        rm = lg.calc_metrics(rtr)
        rand_rs.append(rm["r_tot"] / max(rm["n"], 1))
        rand_pfs.append(rm["pf"])
    real_rmean = real_m["r_tot"] / max(real_m["n"], 1)
    pct_rmean = float(np.mean(np.array(rand_rs) <= real_rmean) * 100.0)
    pct_pf = float(np.mean(np.array(rand_pfs) <= real_m["pf"]) * 100.0)
    mc_results[name] = {
        "real_rmean": round(real_rmean, 4),
        "rand_rmean_med": round(float(np.median(rand_rs)), 4),
        "alpha_r": round(real_rmean - float(np.median(rand_rs)), 4),
        "pct_vs_random": round(pct_rmean, 1),
        "pct_pf": round(pct_pf, 1)
    }
    print(f"  {name:23s} | real R/tr={real_rmean:+.4f} vs rand med={np.median(rand_rs):+.4f} (alpha={real_rmean-np.median(rand_rs):+.4f}) | pct_vs_rand={pct_rmean:5.1f}% (PF pct={pct_pf:5.1f}%)")

# ---------------------------------------------------------
# 3. H4: Long vs Short Decomposition & Session & Early-BE Leakage
# ---------------------------------------------------------
print("\n=== 3. H4: LONG VS SHORT DECOMPOSITION (IS vs OOS vs 2026 BEAR YEAR) ===")
years_h1 = lg.df_h1["time"].dt.year.values
h4_ls = {}
for label, sig, kw in [
    ("DON200_bidir", lg.sig_don(200, "D1_200", bidir=True), dict(sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=0.0, max_hold=120)),
    ("MOM_D30_bidir_24h", lg.sig_don(30, "H1_100", bidir=True), dict(sl_atr=2.2, trail_atr=6.0, tp_r=12.0, be_r=1.5, max_hold=168)),
    ("MOM_D30_bidir_LNNY", lg.sig_don(30, "H1_200", bidir=True, sess=SESS_LN), dict(sl_atr=2.2, trail_atr=8.0, tp_r=12.0, be_r=1.5, max_hold=168)),
    ("ORB_LON_bidir_MH96", lg.sig_orb([7,8,9,10,11], "H1_100", bidir=True), dict(sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=1.5, max_hold=96)),
    ("PULLBACK_bidir_24h", lg.sig_pullback_h1("H1_200", adx_min=25.0, bidir=True), dict(sl_atr=1.5, trail_atr=4.0, tp_r=12.0, be_r=1.5, max_hold=120)),
]:
    tr = lg.simulate(sig, **kw)
    longs = [t for t in tr if t[2] == 1]
    shorts = [t for t in tr if t[2] == -1]
    ml = lg.calc_metrics(longs)
    ms = lg.calc_metrics(shorts)
    l_2026 = sum(t[3] for t in longs if years_h1[t[0]] == 2026)
    s_2026 = sum(t[3] for t in shorts if years_h1[t[0]] == 2026)
    h4_ls[label] = {"long": ml, "short": ms, "long_2026_r": round(l_2026, 2), "short_2026_r": round(s_2026, 2)}
    print(f"  {label:20s} | LONG : n={ml['n']:3d} IS={ml['pf_is']:.2f} OOS={ml['pf_oos']:.2f} R={ml['r_tot']:+7.1f} (2026={l_2026:+5.1f}R)")
    print(f"  {'':20s} | SHORT: n={ms['n']:3d} IS={ms['pf_is']:.2f} OOS={ms['pf_oos']:.2f} R={ms['r_tot']:+7.1f} (2026={s_2026:+5.1f}R)")

print("\n=== 4. H4: SESSION BREAKDOWN (MOM_D30_LONG_24h) ===")
sess_map = {"ASIA_00_06": range(0,7), "LONDON_07_12": range(7,13), "NY_13_19": range(13,20), "LATE_20_23": range(20,24)}
sess_stats = {}
for sname, hrs in sess_map.items():
    sub = [t for t in cand_trades["H1_MOM_D30_LONG_24h"] if t[4] in hrs]
    ms = lg.calc_metrics(sub)
    sess_stats[sname] = ms
    print(f"  {sname:14s} | n={ms['n']:3d} WR={ms['wr']:4.1f}% PF_IS={ms['pf_is']:.2f} PF_OOS={ms['pf_oos']:.2f} R={ms['r_tot']:+6.1f} G3R={ms['golazos']:2d}")

print("\n=== 5. H4: EARLY BE LEAKAGE TEST (GOLD_NEXUS tight BE vs +1.5R vs NO BE) ===")
sig_m = lg.sig_don(30, "H1_100", bidir=False)
be_test = {}
for be_val in [0.25, 0.50, 1.00, 1.50, 2.00, 0.0]:
    tr_b = lg.simulate(sig_m, sl_atr=2.2, trail_atr=6.0, tp_r=12.0, be_r=be_val, be_buf=0.10, max_hold=168)
    mb = lg.calc_metrics(tr_b)
    be_test[str(be_val)] = mb
    lbl = f"BE={be_val:.2f}R" if be_val > 0 else "NO_BE"
    print(f"  {lbl:10s} | n={mb['n']:3d} WR={mb['wr']:4.1f}% PF_IS={mb['pf_is']:.3f} PF_OOS={mb['pf_oos']:.3f} R={mb['r_tot']:+7.2f} DD={mb['dd']:5.2f} R/DD={mb['r_dd']:4.2f} G3R={mb['golazos']:2d}")

# ---------------------------------------------------------
# 4. Baseline H0b: AGIL_GOLD on M15 (2024-10-22 -> 2026-12-04)
# ---------------------------------------------------------
print("\n=== 6. H0b: AGIL_GOLD BASELINE ON M15 (50,000 bars, 2024-2026) ===")
df_m15 = pd.read_csv(os.path.join(REPO, "data", "gold_m15.csv"))
df_m15["time"] = pd.to_datetime(df_m15["time"])
df_m15 = df_m15.sort_values("time").reset_index(drop=True)
NM = len(df_m15)
SPLIT_M = int(NM * 0.60)
Om, Hm, Lm, Cm = df_m15["open"].values, df_m15["high"].values, df_m15["low"].values, df_m15["close"].values
SPm = np.maximum(df_m15["spread"].values * 0.01, 0.35)
hrm = df_m15["time"].dt.hour.values
ATRm = lg.atr_np(Hm, Lm, Cm, 14)
EMA8m = lg.ema_np(Cm, 8)
EMA20m = lg.ema_np(Cm, 20)
# Resample M15 to H1 for H1 bias (strictly causal: shift 1 completed H1 bar)
h1_from_m = df_m15.set_index("time")[["open","high","low","close"]].resample("1h").agg({"open":"first","high":"max","low":"min","close":"last"}).dropna()
h1_e20 = h1_from_m["close"].ewm(span=20, adjust=False).mean().shift(1)
h1_e50 = h1_from_m["close"].ewm(span=50, adjust=False).mean().shift(1)
h1_bias_m = (h1_e20 - h1_e50).reindex(df_m15["time"].dt.floor("1h")).values
don10_hi = pd.Series(Hm).shift(1).rolling(10).max().values
don10_lo = pd.Series(Lm).shift(1).rolling(10).min().values

def run_agil_m15(spread_mult=1.0, long_only=False):
    trades = []
    sp = SPm * spread_mult
    i = 80
    while i < NM - 2:
        hr = hrm[i]
        atr_v = ATRm[i]
        if np.isnan(atr_v) or atr_v <= 0 or hr in (21, 22):
            i += 1; continue
        if sp[i] / atr_v > 0.30:
            i += 1; continue
        rng_b = max(Hm[i] - Lm[i], 1e-9)
        body = abs(Cm[i] - Om[i])
        bh1 = h1_bias_m[i]
        bh1_s = 1 if (not np.isnan(bh1) and bh1 > 0) else (-1 if (not np.isnan(bh1) and bh1 < 0) else 0)
        bm15 = 1 if (EMA8m[i] > EMA20m[i] and Cm[i] > EMA20m[i]) else (-1 if (EMA8m[i] < EMA20m[i] and Cm[i] < EMA20m[i]) else 0)
        cf_alc = (Hm[i] - Cm[i]) <= 0.35 * rng_b
        cf_baj = (Cm[i] - Lm[i]) <= 0.35 * rng_b
        # Anti-climax / anti-ext
        if rng_b > 2.20 * atr_v or abs(Cm[i] - EMA20m[i]) > 2.10 * atr_v:
            i += 1; continue
        side = 0
        # 1. Ruptura (blocked in Asia 0-6)
        if hr not in (0,1,2,3,4,5,6):
            if Cm[i] > don10_hi[i] and Cm[i] > Om[i] and body >= 0.30 * atr_v and cf_alc and (bh1_s >= 0 or bm15 > 0):
                side = 1
            elif (not long_only) and Cm[i] < don10_lo[i] and Cm[i] < Om[i] and body >= 0.30 * atr_v and cf_baj and (bh1_s <= 0 or bm15 < 0):
                side = -1
        # 2. Pullback
        if side == 0:
            if (bh1_s > 0 or bm15 > 0) and Lm[i] <= EMA20m[i] + 0.35*atr_v and Cm[i] > EMA20m[i] and Cm[i] > Om[i] and body >= 0.20*atr_v and cf_alc:
                side = 1
            elif (not long_only) and (bh1_s < 0 or bm15 < 0) and Hm[i] >= EMA20m[i] - 0.35*atr_v and Cm[i] < EMA20m[i] and Cm[i] < Om[i] and body >= 0.20*atr_v and cf_baj:
                side = -1
        if side == 0:
            i += 1; continue
        ent = i + 1
        s_e = sp[ent]
        dist_sl = max(1.6 * atr_v, 5.0 * s_e)
        entry = (Om[ent] + s_e) if side == 1 else Om[ent]
        sl = (entry - dist_sl) if side == 1 else (entry + dist_sl)
        tp = (entry + 4.5 * dist_sl) if side == 1 else (entry - 4.5 * dist_sl)
        derisk = False; parcial = False; max_r = 0.0; r_real = 0.0; rem = 1.0
        exit_idx = ent
        for j in range(ent, min(NM - 1, ent + 64)):
            sj = sp[j]
            if side == 1:
                if Lm[j] <= sl:
                    px = min(Om[j], sl) if j > ent and Om[j] < sl else sl
                    r_real += rem * ((px - entry) / dist_sl)
                    exit_idx = j; break
                if Hm[j] >= tp:
                    r_real += rem * ((tp - entry) / dist_sl)
                    exit_idx = j; break
                fav_r = (Hm[j] - entry) / dist_sl
                if fav_r > max_r: max_r = fav_r
                if (not derisk) and max_r >= 1.0:
                    sl = max(sl, entry - 0.35 * dist_sl); derisk = True
                if (not parcial) and max_r >= 1.4:
                    r_real += 0.40 * 1.40; rem = 0.60; parcial = True
                    sl = max(sl, entry + 0.15 * dist_sl)
                for th, lk in [(1.8, 0.8), (2.6, 1.6), (3.5, 2.4)]:
                    if max_r >= th: sl = max(sl, entry + lk * dist_sl)
                if (j - ent + 1) >= 8 and max_r < 0.40:
                    r_real += rem * ((Cm[j] - entry) / dist_sl)
                    exit_idx = j; break
            else:
                if Hm[j] + sj >= sl:
                    px = max(Om[j] + sj, sl) if j > ent and (Om[j] + sj) > sl else sl
                    r_real += rem * ((entry - px) / dist_sl)
                    exit_idx = j; break
                if Lm[j] + sj <= tp:
                    r_real += rem * ((entry - tp) / dist_sl)
                    exit_idx = j; break
                fav_r = (entry - (Lm[j] + sj)) / dist_sl
                if fav_r > max_r: max_r = fav_r
                if (not derisk) and max_r >= 1.0:
                    sl = min(sl, entry + 0.35 * dist_sl); derisk = True
                if (not parcial) and max_r >= 1.4:
                    r_real += 0.40 * 1.40; rem = 0.60; parcial = True
                    sl = min(sl, entry - 0.15 * dist_sl)
                for th, lk in [(1.8, 0.8), (2.6, 1.6), (3.5, 2.4)]:
                    if max_r >= th: sl = min(sl, entry - lk * dist_sl)
                if (j - ent + 1) >= 8 and max_r < 0.40:
                    r_real += rem * ((entry - (Cm[j] + sj)) / dist_sl)
                    exit_idx = j; break
        else:
            j = min(NM - 1, ent + 63)
            px = Cm[j] if side == 1 else (Cm[j] + sp[j])
            r_real += rem * (((px - entry) if side == 1 else (entry - px)) / dist_sl)
            exit_idx = j
        trades.append((ent, exit_idx, side, float(r_real), int(hrm[ent]), "AGIL"))
        i = exit_idx + 1
    return trades

agil_tr = run_agil_m15(1.0, False)
agil_15 = run_agil_m15(1.5, False)
agil_long = [t for t in agil_tr if t[2] == 1]
agil_short = [t for t in agil_tr if t[2] == -1]
m_ag = lg.calc_metrics(agil_tr, split_idx=SPLIT_M, total_months=25.4)
m_ag15 = lg.calc_metrics(agil_15, split_idx=SPLIT_M, total_months=25.4)
m_agl = lg.calc_metrics(agil_long, split_idx=SPLIT_M, total_months=25.4)
m_ags = lg.calc_metrics(agil_short, split_idx=SPLIT_M, total_months=25.4)
print(f"  AGIL_M15 BIDIR (1.0x) | n={m_ag['n']:4d} ({m_ag['tpm']:4.1f}/m) WR={m_ag['wr']:4.1f}% IS={m_ag['pf_is']:.3f} OOS={m_ag['pf_oos']:.3f} R={m_ag['r_tot']:+7.2f} DD={m_ag['dd']:5.2f} R/DD={m_ag['r_dd']:4.2f} G3R={m_ag['golazos']:2d} | 1.5x OOS={m_ag15['pf_oos']:.3f}")
print(f"  AGIL_M15 LONGS only   | n={m_agl['n']:4d} WR={m_agl['wr']:4.1f}% IS={m_agl['pf_is']:.3f} OOS={m_agl['pf_oos']:.3f} R={m_agl['r_tot']:+7.2f}")
print(f"  AGIL_M15 SHORTS only  | n={m_ags['n']:4d} WR={m_ags['wr']:4.1f}% IS={m_ags['pf_is']:.3f} OOS={m_ags['pf_oos']:.3f} R={m_ags['r_tot']:+7.2f}")

# ---------------------------------------------------------
# 5. Portfolio Synergy (10.2 years H1) + Year-by-Year Table
# ---------------------------------------------------------
print("\n=== 7. PORTFOLIO SYNERGY (10.2 yrs H1: DON + MOM_H1 + ORB) ===")
def combine_port(names):
    all_tr = []
    for nm in names:
        for t in cand_trades[nm]:
            all_tr.append((t[0], t[1], t[2], t[3], t[4], nm))
    all_tr.sort(key=lambda x: x[1])  # sort by exit time for equity curve
    return all_tr

def overlap_flat_pct(base_name, new_name):
    # % of new_name trades opened when base_name has NO open position
    busy = np.zeros(lg.N_H1, dtype=bool)
    for t in cand_trades[base_name]:
        busy[t[0]:t[1]+1] = True
    ntr = cand_trades[new_name]
    flat = sum(1 for t in ntr if not busy[t[0]])
    return round(100.0 * flat / max(len(ntr), 1), 1)

port_combos = [
    ("DON200_D1 solo", ["H0a_DON200_D1"]),
    ("DON + MOM_D30_LONG_24h", ["H0a_DON200_D1", "H1_MOM_D30_LONG_24h"]),
    ("DON + MOM_D30_LONG_LNNY", ["H0a_DON200_D1", "H1_MOM_D30_LONG_LNNY"]),
    ("DON + ORB_LON_LONG_MH24", ["H0a_DON200_D1", "H2_ORB_LON_LONG_MH24"]),
    ("DON + MOM_24h + ORB_MH24", ["H0a_DON200_D1", "H1_MOM_D30_LONG_24h", "H2_ORB_LON_LONG_MH24"]),
    ("DON + MOM_LNNY + ORB_MH24", ["H0a_DON200_D1", "H1_MOM_D30_LONG_LNNY", "H2_ORB_LON_LONG_MH24"]),
]
port_res = {}
for pname, nlist in port_combos:
    ptr = combine_port(nlist)
    pm = lg.calc_metrics(ptr)
    flat_info = ""
    if len(nlist) == 2:
        fp = overlap_flat_pct(nlist[0], nlist[1])
        flat_info = f"| {fp:.1f}% when DON flat"
        pm["pct_when_don_flat"] = fp
    port_res[pname] = pm
    print(f"  {pname:27s} | n={pm['n']:4d} ({pm['tpm']:4.1f}/m) IS={pm['pf_is']:.3f} OOS={pm['pf_oos']:.3f} R={pm['r_tot']:+7.2f} DD={pm['dd']:5.2f} R/DD={pm['r_dd']:5.2f} G3R={pm['golazos']:3d} {flat_info}")

print("\n=== 8. YEAR-BY-YEAR R (2017-2026) ===")
print(f"  {'YEAR':4s} | {'DON200':>8s} | {'MOM_24h':>8s} | {'MOM_LNNY':>8s} | {'ORB_MH24':>8s} | {'DON+MOM+ORB':>11s}")
yby = {}
for yr in range(2017, 2027):
    row = {}
    for k in ["H0a_DON200_D1", "H1_MOM_D30_LONG_24h", "H1_MOM_D30_LONG_LNNY", "H2_ORB_LON_LONG_MH24"]:
        row[k] = round(sum(t[3] for t in cand_trades[k] if years_h1[t[0]] == yr), 2)
    comb = round(row["H0a_DON200_D1"] + row["H1_MOM_D30_LONG_24h"] + row["H2_ORB_LON_LONG_MH24"], 2)
    row["COMBO"] = comb
    yby[str(yr)] = row
    print(f"  {yr:4d} | {row['H0a_DON200_D1']:+8.2f} | {row['H1_MOM_D30_LONG_24h']:+8.2f} | {row['H1_MOM_D30_LONG_LNNY']:+8.2f} | {row['H2_ORB_LON_LONG_MH24']:+8.2f} | {comb:+11.2f}")

# ---------------------------------------------------------
# 6. 25-Year Cross-Check on data/universo/GOLD.csv (2001-2026)
# ---------------------------------------------------------
print("\n=== 9. 25-YEAR CROSS-CHECK (data/universo/GOLD.csv, 2001-2026) ===")
dfu = pd.read_csv(os.path.join(REPO, "data", "universo", "GOLD.csv"))
dfu["time"] = pd.to_datetime(dfu["time"], unit="s")
dfu = dfu.sort_values("time").reset_index(drop=True)
# Temporarily swap lg arrays for 25y check
lg.df_h1 = dfu
lg.N_H1 = len(dfu)
lg.SPLIT_H1 = int(len(dfu) * 0.60)
lg.hours_h1 = dfu["time"].dt.hour.values
lg.dates_h1 = dfu["time"].dt.date.values
lg.O = dfu["open"].values.astype(np.float64)
lg.H = dfu["high"].values.astype(np.float64)
lg.L = dfu["low"].values.astype(np.float64)
lg.C = dfu["close"].values.astype(np.float64)
lg.SP_RAW = np.maximum(dfu["spread"].values.astype(np.float64) * 0.01, 0.35)
lg.ATR14 = lg.atr_np(lg.H, lg.L, lg.C, 14)
lg.EMA100 = lg.ema_np(lg.C, 100)
lg.EMA200 = lg.ema_np(lg.C, 200)
dfu_d1 = dfu.set_index("time")["close"].resample("1D").last().dropna()
lg.ema200_d1_h1 = dfu_d1.ewm(span=200, adjust=False).mean().shift(1).reindex(dfu["time"].dt.floor("1D")).values
lg.DON_HI[30] = lg.rolling_max_prev(lg.H, 30)
lg.DON_LO[30] = lg.rolling_min_prev(lg.L, 30)
lg.DON_HI[200] = lg.rolling_max_prev(lg.H, 200)
lg.DON_LO[200] = lg.rolling_min_prev(lg.L, 200)
# Rebuild asia hi/lo
lg.asia_hi = np.full(lg.N_H1, np.nan); lg.asia_lo = np.full(lg.N_H1, np.nan)
cd = None; ah = -1e18; al = 1e18; ab = 0
for i in range(lg.N_H1):
    d = lg.dates_h1[i]; hr = lg.hours_h1[i]
    if d != cd: cd = d; ah = -1e18; al = 1e18; ab = 0
    if hr <= 6:
        if lg.H[i] > ah: ah = lg.H[i]
        if lg.L[i] < al: al = lg.L[i]
        ab += 1
    elif ab >= 4:
        lg.asia_hi[i] = ah; lg.asia_lo[i] = al

check_25y = {}
for cname, sig_fn, kw in [
    ("DON200_D1 (25y)", lambda: lg.sig_don(200, "D1_200", False), dict(sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=0.0, max_hold=120)),
    ("MOM_D30_LONG_24h (25y)", lambda: lg.sig_don(30, "H1_100", False), dict(sl_atr=2.2, trail_atr=6.0, tp_r=12.0, be_r=1.5, be_buf=0.10, max_hold=168)),
    ("MOM_D30_LONG_LNNY (25y)", lambda: lg.sig_don(30, "H1_200", False, SESS_LN), dict(sl_atr=2.2, trail_atr=6.0, tp_r=12.0, be_r=1.5, be_buf=0.10, max_hold=168)),
    ("ORB_LON_LONG_MH24 (25y)", lambda: lg.sig_orb([7,8,9,10,11], "H1_100", False, 4.5, 0.4), dict(sl_atr=1.5, trail_atr=6.0, tp_r=12.0, be_r=1.5, be_buf=0.10, max_hold=24)),
]:
    tr25 = lg.simulate(sig_fn(), **kw)
    m25 = lg.calc_metrics(tr25, split_idx=lg.SPLIT_H1, total_months=306.0)
    check_25y[cname] = m25
    print(f"  {cname:25s} | n={m25['n']:4d} ({m25['tpm']:4.1f}/m) WR={m25['wr']:4.1f}% PF_IS={m25['pf_is']:.3f} PF_OOS={m25['pf_oos']:.3f} R={m25['r_tot']:+7.1f} DD={m25['dd']:5.1f} R/DD={m25['r_dd']:5.2f} G3R={m25['golazos']:3d}")

with open(os.path.join(OUT_DIR, "stage2_validation.json"), "w", encoding="utf-8") as f:
    json.dump({
        "stress": cand_summary,
        "monte_carlo_vs_random": mc_results,
        "h4_long_vs_short": h4_ls,
        "h4_sessions": sess_stats,
        "h4_early_be": be_test,
        "h0b_agil_m15": {"bidir": m_ag, "bidir_15x": m_ag15, "longs": m_agl, "shorts": m_ags},
        "portfolio_synergy": port_res,
        "year_by_year": yby,
        "check_25y": check_25y
    }, f, indent=2)

print(f"\nStage 2 finished in {time.time() - t0:.1f}s")
