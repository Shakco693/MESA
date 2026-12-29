import os, sys, numpy as np, pandas as pd
sys.path.insert(0, r"C:\Users\Shaken\Documents\mesa_trading_btc\research\cripto_lab")
import lab_intradia_4fam as lab

btc_df = lab.load_m15(os.path.join(lab.DATA_DIR, "btcusd_m15_largo.csv"), spread_floor=30.0)
eth_df = lab.load_m15(os.path.join(lab.OUT_DIR, "ethusd_m15_binance_xmspread.csv"), spread_floor=2.0)
assets = {"BTCUSD": lab.prepare_asset(btc_df, "BTCUSD"), "ETHUSD": lab.prepare_asset(eth_df, "ETHUSD")}

for sym, a in assets.items():
    sig_h1 = lab.sig_fam_b_squeeze(a, don_n=12, comp_mode="BB_COMP", trend="NONE", side="BOTH")
    h1_close_ts = pd.DatetimeIndex(a["h1_times"]) + pd.Timedelta(hours=1)
    m15_close_ts = pd.DatetimeIndex(a["times"]) + pd.Timedelta(minutes=15)
    sig_m15 = pd.Series(sig_h1, index=h1_close_ts).reindex(m15_close_ts).fillna(0).values.astype(np.int8)
    for sm in [1.0, 1.5]:
        tr = lab.simulate_arrays(a["o"], a["h"], a["l"], a["c"], a["sp"], a["atr_h1_m15"], a["times"], sig_m15,
                                 sl_mult=2.2, tp_r=12.0, be_r=1.5, be_buf=0.10, trail_atr=5.5,
                                 max_bars=168*4, spread_mult=sm, start_idx=600)
        ev = lab.eval_split(a, tr, tf="M15")
        is_s, oos_s = ev["IS"], ev["OOS"]
        print(f"{sym} M15-intrabar (sp {sm}x): IS PF={is_s['pf']} (n={is_s['n']}, R={is_s['total_r']}) | OOS PF={oos_s['pf']} (n={oos_s['n']}, {oos_s['tpm']}/m, R={oos_s['total_r']}, DD={oos_s['max_dd']}, R/DD={oos_s['r_dd']})")
