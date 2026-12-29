
import os, json
import numpy as np
import pandas as pd
import sys
sys.path.insert(0, r"C:\Users\Shaken\Documents\mesa_trading_btc\research\cripto_lab")
from lab_cripto import load_data, calc_indicators, simulate_signals, summarize_trades, gen_squeeze, gen_sweep, gen_don_rapido

REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
OUT_DIR = os.path.join(REPO, "research", "cripto_lab")

btc_df = load_data("btcusd_h1_multi.csv", "2021-01-01", "2026-12-06", spread_floor=30.0)
eth_df = load_data("ethusd_h1_multi.csv", "2021-01-01", "2026-12-06", spread_floor=2.0)
btc_ind = calc_indicators(btc_df)
eth_ind = calc_indicators(eth_df)
btc_split = int(btc_ind["n"] * 0.60)
eth_split = int(eth_ind["n"] * 0.60)

# Add extra Donchian windows (25, 35, 45, 60, 72)
for ind in (btc_ind, eth_ind):
    s_h = pd.Series(ind["h"])
    s_l = pd.Series(ind["l"])
    for w in [25, 35, 45, 60, 72]:
        ind["don_h"][w] = s_h.rolling(w).max().shift(1).values
        ind["don_l"][w] = s_l.rolling(w).min().shift(1).values

# 1. Deep grid on C_DON_RAPIDO (MOM_H1)
print("=== 1. DEEP SCAN: C_DON_RAPIDO (MOM_H1) ===")
c_rows = []
for n_don in [20, 25, 30, 35, 40, 50, 60, 72]:
    for ema_f in [0, 100, 200]:
        for sl_m in [1.5, 1.8, 2.0, 2.2]:
            for be_r in [0.0, 1.5, 2.0]:
                for tr_m in [4.5, 5.0, 6.0]:
                    # Apply spread/ATR <= 0.15 quality guard (standard Edge407 in mesa)
                    def make_sig(ind):
                        s = gen_don_rapido(ind, n_don, ema_f, 0, max_chase_atr=2.0, dir_mode="both")
                        bad_sp = (ind["sp"] / np.where(ind["atr14"] > 0, ind["atr14"], 1e-9)) > 0.15
                        s[bad_sp] = 0
                        return s
                    sb = make_sig(btc_ind)
                    se = make_sig(eth_ind)
                    tb = simulate_signals(btc_ind, sb, "atr", sl_m, 12.0, be_r, 0.10, tr_m, 168)
                    te = simulate_signals(eth_ind, se, "atr", sl_m, 12.0, be_r, 0.10, tr_m, 168)
                    rb = summarize_trades(tb, btc_split, btc_ind["n"])
                    re = summarize_trades(te, eth_split, eth_ind["n"])
                    c_rows.append({
                        "p": {"n": n_don, "ema": ema_f, "sl": sl_m, "be": be_r, "tr": tr_m},
                        "BTC": rb, "ETH": re
                    })

all4 = [x for x in c_rows if x["BTC"]["IS"]["pf"] > 1.0 and x["BTC"]["OOS"]["pf"] > 1.0 and x["ETH"]["IS"]["pf"] > 1.0 and x["ETH"]["OOS"]["pf"] > 1.0]
all4_strong = [x for x in all4 if min(x["BTC"]["IS"]["pf"], x["BTC"]["OOS"]["pf"], x["ETH"]["IS"]["pf"], x["ETH"]["OOS"]["pf"]) >= 1.10]
print(f"Total grid: {len(c_rows)} | 4/4 PF>1.0: {len(all4)} ({100*len(all4)/len(c_rows):.1f}%) | 4/4 PF>=1.10: {len(all4_strong)} ({100*len(all4_strong)/len(c_rows):.1f}%)")

def rank_c(x):
    b, e = x["BTC"], x["ETH"]
    pfs = [b["IS"]["pf"], b["OOS"]["pf"], e["IS"]["pf"], e["OOS"]["pf"]]
    calmar = (b["ALL"]["tot_r"] / max(b["ALL"]["dd"], 1.0)) + (e["ALL"]["tot_r"] / max(e["ALL"]["dd"], 1.0))
    return (min(pfs), calmar, sum(pfs)/4.0)

ranked_c = sorted(c_rows, key=rank_c, reverse=True)
for k, x in enumerate(ranked_c[:10]):
    b, e = x["BTC"], x["ETH"]
    cal_b = b["ALL"]["tot_r"] / max(b["ALL"]["dd"], 1.0)
    cal_e = e["ALL"]["tot_r"] / max(e["ALL"]["dd"], 1.0)
    print(f"  #{k+1} {x['p']} | minPF={min(b['IS']['pf'],b['OOS']['pf'],e['IS']['pf'],e['OOS']['pf']):.3f}")
    print(f"     BTC: n={b['ALL']['n']} ({b['ALL']['tpm']}/m) WR={b['ALL']['wr']}% PF_IS={b['IS']['pf']} PF_OOS={b['OOS']['pf']} R={b['ALL']['tot_r']} DD={b['ALL']['dd']} (R/DD={cal_b:.2f}) G3={b['ALL']['g3']} PW={b['ALL']['pw']}%")
    print(f"     ETH: n={e['ALL']['n']} ({e['ALL']['tpm']}/m) WR={e['ALL']['wr']}% PF_IS={e['IS']['pf']} PF_OOS={e['OOS']['pf']} R={e['ALL']['tot_r']} DD={e['ALL']['dd']} (R/DD={cal_e:.2f}) G3={e['ALL']['g3']} PW={e['ALL']['pw']}%")

# 2. Check LONG vs SHORT breakdown of top candidate
top_p = ranked_c[0]["p"]
print(f"\n=== 2. LONG vs SHORT BREAKDOWN FOR TOP CANDIDATE {top_p} ===")
for sym, ind, sp_idx in [("BTCUSD", btc_ind, btc_split), ("ETHUSD", eth_ind, eth_split)]:
    for dm in ["both", "long", "short"]:
        s = gen_don_rapido(ind, top_p["n"], top_p["ema"], 0, 2.0, dir_mode=dm)
        s[(ind["sp"] / np.where(ind["atr14"] > 0, ind["atr14"], 1e-9)) > 0.15] = 0
        t = simulate_signals(ind, s, "atr", top_p["sl"], 12.0, top_p["be"], 0.10, top_p["tr"], 168)
        r = summarize_trades(t, sp_idx, ind["n"])
        print(f"  {sym} [{dm:5s}]: n={r['ALL']['n']} ({r['ALL']['tpm']}/m) PF_IS={r['IS']['pf']} PF_OOS={r['OOS']['pf']} R={r['ALL']['tot_r']} DD={r['ALL']['dd']} G3={r['ALL']['g3']}")

# 3. Quick M15 check on BTCUSD (2024-02-07 -> 2026-12-06) for B_SWEEP and A_SQUEEZE
print("\n=== 3. BTCUSD M15 CHECK (2024-02-07 -> 2026-12-06) ===")
m15_df = load_data("btcusd_m15_largo.csv", "2024-02-07", "2026-12-06", spread_floor=30.0)
m15_ind = calc_indicators(m15_df)
m15_split = int(m15_ind["n"] * 0.60)
print(f"BTC_M15: {m15_ind['n']} bars | IS < {m15_df['time'].iloc[m15_split]} | OOS >=")
for lb in [15, 20, 30]:
    s, csl = gen_sweep(m15_ind, lb, 0.40, 100)
    t = simulate_signals(m15_ind, s, "custom", 1.5, 4.0, 1.5, 0.10, 0.0, 96, custom_sl=csl)
    r = summarize_trades(t, m15_split, m15_ind["n"], bars_per_month=2880)
    print(f"  M15 SWEEP lb={lb}: n={r['ALL']['n']} ({r['ALL']['tpm']}/m) PF_IS={r['IS']['pf']} PF_OOS={r['OOS']['pf']} R={r['ALL']['tot_r']} DD={r['ALL']['dd']}")
for brk_n in [15, 20]:
    s = gen_squeeze(m15_ind, "bb_kc", 1.5, 4, brk_n, 100)
    t = simulate_signals(m15_ind, s, "atr", 1.8, 12.0, 2.0, 0.10, 5.0, 192)
    r = summarize_trades(t, m15_split, m15_ind["n"], bars_per_month=2880)
    print(f"  M15 SQUEEZE brk={brk_n}: n={r['ALL']['n']} ({r['ALL']['tpm']}/m) PF_IS={r['IS']['pf']} PF_OOS={r['OOS']['pf']} R={r['ALL']['tot_r']} DD={r['ALL']['dd']}")

with open(os.path.join(OUT_DIR, "stage2_deep.json"), "w", encoding="utf-8") as fh:
    json.dump({"top15_c": ranked_c[:15], "total_grid": len(c_rows), "all4_pos": len(all4), "all4_strong": len(all4_strong)}, fh, indent=2, default=str)
