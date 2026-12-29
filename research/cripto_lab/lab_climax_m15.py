"""Backtest M15 anti-climax filter on MOM_H1 and SQUEEZE_H1 (BTCUSD & ETHUSD).

Replays exact live rules (no lookahead, M15 intrabar SL/BE/Trail/TP simulation, real XM spreads,
IS 60% / OOS 40% split matching verify_bsqz_m15.py).
Tests baseline vs M15 anti-climax filter on the last closed M15 candle of the triggering H1 bar:
  - Range/ATR14_M15 > thr for thr in [1.8, 2.0, 2.2, 2.5, 3.0]
  - Body/ATR14_M15  > thr for thr in [1.5, 1.8, 2.0, 2.2, 2.5]
"""
import json
import os
import sys
import numpy as np
import pandas as pd

REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
LAB_DIR = os.path.join(REPO, "research", "cripto_lab")
sys.path.insert(0, LAB_DIR)
import lab_intradia_4fam as lab


def calc_atr_sma(h, l, c, n=14):
    """Exact SMA(n) of True Range matching mesa/estrategia_mom.py."""
    s_h = pd.Series(h)
    s_l = pd.Series(l)
    s_c = pd.Series(c)
    tr = pd.concat([s_h - s_l, (s_h - s_c.shift()).abs(), (s_l - s_c.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean().values.astype(np.float64)


def sig_mom_h1_live(asset):
    """Exact live MOM_H1 signal generator (mesa/estrategia_mom.py): Donchian 30, EMA100, SMA ATR14, chase <= 2.0."""
    h, l, c = asset["h1_h"], asset["h1_l"], asset["h1_c"]
    atr_sma = calc_atr_sma(h, l, c, 14)
    ema100 = asset["h1_ema100"]
    don_h = pd.Series(h).rolling(30).max().shift(1).values
    don_l = pd.Series(l).rolling(30).min().shift(1).values
    n = len(c)
    sig = np.zeros(n, dtype=np.int8)
    valid = np.isfinite(atr_sma) & (atr_sma > 0) & np.isfinite(don_h) & np.isfinite(ema100)
    buy = valid & (c > don_h) & (c > ema100) & ((c - don_h) <= 2.0 * atr_sma)
    sell = valid & (c < don_l) & (c < ema100) & ((don_l - c) <= 2.0 * atr_sma)
    sig[buy] = 1
    sig[sell] = -1
    sig[:150] = 0
    return sig, atr_sma


def summarize_with_golazos(trades, t_start, t_end, base_g3=None, base_g6=None):
    s = lab.summarize_trades(trades, t_start, t_end)
    rs = np.array([t[3] for t in trades], dtype=np.float64) if trades else np.array([], dtype=np.float64)
    g3 = int((rs >= 3.0).sum())
    g6 = int((rs >= 6.0).sum())
    s["golazos_3r"] = g3
    s["golazos_6r"] = g6
    if base_g3 is not None:
        s["filtered_3r"] = int(base_g3 - g3)
        s["filtered_6r"] = int(base_g6 - g6)
    return s


def eval_split_ext(asset, trades, base_is=None, base_oos=None):
    sp_t = asset["split_time"]
    t0 = asset["times"][600]
    t1 = asset["times"][-1]
    is_tr = [t for t in trades if t[5] < sp_t]
    oos_tr = [t for t in trades if t[5] >= sp_t]
    return {
        "IS": summarize_with_golazos(
            is_tr, t0, sp_t,
            base_g3=None if base_is is None else base_is["golazos_3r"],
            base_g6=None if base_is is None else base_is["golazos_6r"],
        ),
        "OOS": summarize_with_golazos(
            oos_tr, sp_t, t1,
            base_g3=None if base_oos is None else base_oos["golazos_3r"],
            base_g6=None if base_oos is None else base_oos["golazos_6r"],
        ),
    }


def main():
    btc_df = lab.load_m15(os.path.join(lab.DATA_DIR, "btcusd_m15_largo.csv"), spread_floor=30.0)
    eth_df = lab.load_m15(os.path.join(lab.OUT_DIR, "ethusd_m15_binance_xmspread.csv"), spread_floor=2.0)
    assets = {
        "BTCUSD": lab.prepare_asset(btc_df, "BTCUSD"),
        "ETHUSD": lab.prepare_asset(eth_df, "ETHUSD"),
    }

    range_thrs = [1.8, 2.0, 2.2, 2.5, 3.0]
    body_thrs = [1.5, 1.8, 2.0, 2.2, 2.5]

    results = {
        "meta": {
            "split": "IS 60% / OOS 40% (same as verify_bsqz_m15.py)",
            "spread_mult": 1.0,
            "btc_range": [str(assets["BTCUSD"]["times"][0]), str(assets["BTCUSD"]["times"][-1])],
            "btc_split": str(assets["BTCUSD"]["split_time"]),
            "eth_range": [str(assets["ETHUSD"]["times"][0]), str(assets["ETHUSD"]["times"][-1])],
            "eth_split": str(assets["ETHUSD"]["split_time"]),
        },
        "strategies": {},
    }

    for strat in ["MOM_H1", "SQUEEZE_H1"]:
        results["strategies"][strat] = {}
        for sym, a in assets.items():
            h1_close_ts = pd.DatetimeIndex(a["h1_times"]) + pd.Timedelta(hours=1)
            m15_close_ts = pd.DatetimeIndex(a["times"]) + pd.Timedelta(minutes=15)

            if strat == "MOM_H1":
                sig_h1, atr_h1_sma = sig_mom_h1_live(a)
                atr_m15_aligned = (
                    pd.Series(atr_h1_sma, index=h1_close_ts)
                    .reindex(m15_close_ts, method="ffill")
                    .fillna(0.0)
                    .values.astype(np.float64)
                )
                trail_atr = 6.0
            else:
                sig_h1 = lab.sig_fam_b_squeeze(a, don_n=12, comp_mode="BB_COMP", trend="NONE", side="BOTH")
                atr_m15_aligned = a["atr_h1_m15"]
                trail_atr = 5.5

            base_sig_m15 = (
                pd.Series(sig_h1, index=h1_close_ts)
                .reindex(m15_close_ts)
                .fillna(0)
                .values.astype(np.int8)
            )

            atr_m15 = a["atr_m15"]
            valid_atr = np.isfinite(atr_m15) & (atr_m15 > 0)
            m15_range_ratio = np.where(valid_atr, (a["h"] - a["l"]) / np.where(valid_atr, atr_m15, 1.0), 0.0)
            m15_body_ratio = np.where(valid_atr, np.abs(a["c"] - a["o"]) / np.where(valid_atr, atr_m15, 1.0), 0.0)

            def run_sim(sig_arr):
                return lab.simulate_arrays(
                    a["o"], a["h"], a["l"], a["c"], a["sp"], atr_m15_aligned, a["times"], sig_arr,
                    sl_mult=2.2, tp_r=12.0, be_r=1.5, be_buf=0.10, trail_atr=trail_atr,
                    max_bars=168 * 4, spread_mult=1.0, start_idx=600,
                )

            base_tr = run_sim(base_sig_m15)
            base_ev = eval_split_ext(a, base_tr)
            sym_res = {"baseline": base_ev, "range_atr": {}, "body_atr": {}}

            for thr in range_thrs:
                sig_f = np.where(m15_range_ratio > thr, 0, base_sig_m15).astype(np.int8)
                tr = run_sim(sig_f)
                sym_res["range_atr"][str(thr)] = eval_split_ext(a, tr, base_ev["IS"], base_ev["OOS"])

            for thr in body_thrs:
                sig_f = np.where(m15_body_ratio > thr, 0, base_sig_m15).astype(np.int8)
                tr = run_sim(sig_f)
                sym_res["body_atr"][str(thr)] = eval_split_ext(a, tr, base_ev["IS"], base_ev["OOS"])

            results["strategies"][strat][sym] = sym_res

            # Print concise table
            print(f"\n=== {strat} | {sym} ===")
            hdr = f"{'Config':<14} | {'IS_N':>4} {'IS_WR':>5} {'IS_PF':>5} {'IS_R':>7} {'IS_DD':>6} {'IS_RDD':>6} {'G3/G6':>6} | {'OOS_N':>5} {'OOS_WR':>6} {'OOS_PF':>6} {'OOS_R':>7} {'OOS_DD':>6} {'OOS_RDD':>7} {'G3/G6':>6} {'Filt3/6':>7}"
            print(hdr)
            print("-" * len(hdr))

            def fmt_row(label, ev):
                i, o = ev["IS"], ev["OOS"]
                f3 = o.get("filtered_3r", 0)
                f6 = o.get("filtered_6r", 0)
                fstr = "-" if "filtered_3r" not in o else f"{f3:+d}/{f6:+d}"
                print(
                    f"{label:<14} | {i['n']:>4} {i['wr']:>5.1f} {i['pf']:>5.3f} {i['total_r']:>7.2f} {i['max_dd']:>6.2f} {i['r_dd']:>6.2f} {i['golazos_3r']:>2}/{i['golazos_6r']:<3} "
                    f"| {o['n']:>5} {o['wr']:>6.1f} {o['pf']:>6.3f} {o['total_r']:>7.2f} {o['max_dd']:>6.2f} {o['r_dd']:>7.2f} {o['golazos_3r']:>2}/{o['golazos_6r']:<3} {fstr:>7}"
                )

            fmt_row("BASE", base_ev)
            for thr in range_thrs:
                fmt_row(f"RNG>{thr:.1f}", sym_res["range_atr"][str(thr)])
            for thr in body_thrs:
                fmt_row(f"BDY>{thr:.1f}", sym_res["body_atr"][str(thr)])

    out_path = os.path.join(LAB_DIR, "climax_m15_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()
