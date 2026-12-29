"""Robustness check for B_H4_NO_CTR and A_SUN_UTC6 on MOM_H1 and SQUEEZE_H1."""
import os, sys, json
import numpy as np
import pandas as pd

REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
LAB_DIR = os.path.join(REPO, "research", "cripto_lab")
sys.path.insert(0, LAB_DIR)
import lab_intradia_4fam as lab
from lab_weekend_h4_filters import sig_mom_h1_live, build_h4_features, eval_split_ext


def yearly_r(trades):
    out = {}
    for yr in [2024, 2025, 2026]:
        rs = [t[3] for t in trades if pd.Timestamp(t[5]).year == yr]
        out[yr] = (len(rs), round(sum(rs), 2))
    return out


def main():
    btc_df = lab.load_m15(os.path.join(lab.DATA_DIR, "btcusd_m15_largo.csv"), spread_floor=30.0)
    eth_df = lab.load_m15(os.path.join(lab.OUT_DIR, "ethusd_m15_binance_xmspread.csv"), spread_floor=2.0)
    dfs = {"BTCUSD": btc_df, "ETHUSD": eth_df}
    assets = {sym: lab.prepare_asset(df, sym) for sym, df in dfs.items()}

    for strat in ["MOM_H1", "SQUEEZE_H1"]:
        for sym, a in assets.items():
            h1_close_ts = pd.DatetimeIndex(a["h1_times"]) + pd.Timedelta(hours=1)
            m15_close_ts = pd.DatetimeIndex(a["times"]) + pd.Timedelta(minutes=15)
            h4f = build_h4_features(dfs[sym], m15_close_ts)

            if strat == "MOM_H1":
                sig_h1, atr_h1_sma = sig_mom_h1_live(a)
                atr_m15_aligned = (
                    pd.Series(atr_h1_sma, index=h1_close_ts)
                    .reindex(m15_close_ts, method="ffill")
                    .fillna(0.0).values.astype(np.float64)
                )
                trail_atr = 6.0
            else:
                sig_h1 = lab.sig_fam_b_squeeze(a, don_n=12, comp_mode="BB_COMP", trend="NONE", side="BOTH")
                atr_m15_aligned = a["atr_h1_m15"]
                trail_atr = 5.5

            base_sig = (
                pd.Series(sig_h1, index=h1_close_ts)
                .reindex(m15_close_ts).fillna(0).values.astype(np.int8)
            )
            dow_u6 = (m15_close_ts - pd.Timedelta(hours=6)).dayofweek.values
            not_sun6 = (dow_u6 != 6)

            def run(sig_arr, sp_mult=1.0):
                return lab.simulate_arrays(
                    a["o"], a["h"], a["l"], a["c"], a["sp"], atr_m15_aligned, a["times"], sig_arr,
                    sl_mult=2.2, tp_r=12.0, be_r=1.5, be_buf=0.10, trail_atr=trail_atr,
                    max_bars=168 * 4, spread_mult=sp_mult, start_idx=600,
                )

            print(f"\n=== ROBUSTNESS: {strat} | {sym} ===")
            print(f"{'Config':<20} {'Sp':>3} | {'IS_PF':>5} {'IS_R':>7} {'IS_DD':>5} | {'OOS_PF':>6} {'OOS_R':>7} {'OOS_DD':>6} {'G6':>2} | {'2024':>11} {'2025':>11} {'2026':>11}")
            print("-" * 110)

            configs = [("BASE", np.ones(len(base_sig), dtype=bool))]
            for adx_thr in [18.0, 20.0, 22.0, 25.0]:
                h4_d = np.where((h4f["adx"] >= adx_thr) & (h4f["ema_dir"] == 1), 1,
                       np.where((h4f["adx"] >= adx_thr) & (h4f["ema_dir"] == -1), -1, 0))
                configs.append((f"NO_CTR_ADX{int(adx_thr)}", h4_d != -base_sig))
            # Also SUN6 + NO_CTR_ADX20
            h4_d20 = np.where((h4f["adx"] >= 20.0) & (h4f["ema_dir"] == 1), 1,
                     np.where((h4f["adx"] >= 20.0) & (h4f["ema_dir"] == -1), -1, 0))
            configs.append(("SUN6+NO_CTR20", not_sun6 & (h4_d20 != -base_sig)))

            for name, mask in configs:
                sig_f = np.where(mask, base_sig, 0).astype(np.int8)
                for sp_m in [1.0, 1.5]:
                    if sp_m == 1.5 and name not in ("BASE", "NO_CTR_ADX20", "SUN6+NO_CTR20"):
                        continue
                    tr = run(sig_f, sp_mult=sp_m)
                    ev = eval_split_ext(a, tr)
                    yr = yearly_r(tr)
                    i, o = ev["IS"], ev["OOS"]
                    print(
                        f"{name:<20} {sp_m:>3.1f} | {i['pf']:>5.3f} {i['total_r']:>7.2f} {i['max_dd']:>5.1f} "
                        f"| {o['pf']:>6.3f} {o['total_r']:>7.2f} {o['max_dd']:>6.1f} {o['golazos_6r']:>2} "
                        f"| {yr[2024][0]:>3}({yr[2024][1]:>+6.1f}) {yr[2025][0]:>3}({yr[2025][1]:>+6.1f}) {yr[2026][0]:>3}({yr[2026][1]:>+6.1f})"
                    )


if __name__ == "__main__":
    main()

