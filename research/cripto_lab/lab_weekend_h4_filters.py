"""Backtest IS/OOS: Weekend & H4 sideways/expansion filters on MOM_H1 and SQUEEZE_H1 (BTCUSD & ETHUSD).

Replays exact live rules (no lookahead, M15 intrabar SL/BE/Trail/TP simulation, real XM spreads,
IS 60% / OOS 40% split matching lab_climax_m15.py & verify_bsqz_m15.py).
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


def build_h4_features(df, m15_close_ts):
    """Compute strictly causal H4 features aligned onto M15 bar closes (only closed H4 bars)."""
    df_idx = df[["time", "open", "high", "low", "close"]].set_index("time")
    h4 = df_idx.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    h4_h = h4["high"].values.astype(np.float64)
    h4_l = h4["low"].values.astype(np.float64)
    h4_c = h4["close"].values.astype(np.float64)
    h4_sc = pd.Series(h4_c, index=h4.index)

    h4_atr = lab.calc_atr(h4_h, h4_l, h4_c, 14)
    h4_adx = lab.calc_adx(h4_h, h4_l, h4_c, 14)
    ema20 = h4_sc.ewm(span=20, adjust=False).mean()
    ema50 = h4_sc.ewm(span=50, adjust=False).mean()

    atr_safe = np.where(h4_atr > 0, h4_atr, np.nan)
    sep_atr = np.abs(ema20.values - ema50.values) / atr_safe
    slope3_atr = np.abs(ema20.values - ema20.shift(3).values) / atr_safe
    ema_dir = np.where(ema20.values > ema50.values, 1, np.where(ema20.values < ema50.values, -1, 0))
    h4_dir = np.where((h4_adx >= 20.0) & (ema20.values > ema50.values), 1,
             np.where((h4_adx >= 20.0) & (ema20.values < ema50.values), -1, 0))

    # Kaufman Efficiency Ratio over 10 H4 bars (40 hours)
    net_move = (h4_sc - h4_sc.shift(10)).abs()
    sum_move = h4_sc.diff().abs().rolling(10).sum()
    er10 = (net_move / sum_move.replace(0, np.nan)).values

    feat = pd.DataFrame({
        "h4_adx": h4_adx,
        "h4_sep": sep_atr,
        "h4_slope3": slope3_atr,
        "h4_ema_dir": ema_dir,
        "h4_dir": h4_dir,
        "h4_er10": er10,
    }, index=h4.index + pd.Timedelta(hours=4))

    aligned = feat.reindex(m15_close_ts, method="ffill")
    return {
        "adx": aligned["h4_adx"].fillna(0.0).values.astype(np.float64),
        "sep": aligned["h4_sep"].fillna(0.0).values.astype(np.float64),
        "slope3": aligned["h4_slope3"].fillna(0.0).values.astype(np.float64),
        "ema_dir": aligned["h4_ema_dir"].fillna(0).values.astype(np.int8),
        "h4_dir": aligned["h4_dir"].fillna(0).values.astype(np.int8),
        "er10": aligned["h4_er10"].fillna(0.0).values.astype(np.float64),
    }


def summarize_ext(trades, t_start, t_end, base_g3=None, base_g6=None):
    s = lab.summarize_trades(trades, t_start, t_end)
    rs = np.array([t[3] for t in trades], dtype=np.float64) if trades else np.array([], dtype=np.float64)
    g3 = int((rs >= 3.0).sum())
    g6 = int((rs >= 6.0).sum())
    s["golazos_3r"] = g3
    s["golazos_6r"] = g6
    if base_g3 is not None:
        s["delta_3r"] = int(g3 - base_g3)
        s["delta_6r"] = int(g6 - base_g6)
    return s


def eval_split_ext(asset, trades, base_is=None, base_oos=None):
    sp_t = asset["split_time"]
    t0 = asset["times"][600]
    t1 = asset["times"][-1]
    is_tr = [t for t in trades if t[5] < sp_t]
    oos_tr = [t for t in trades if t[5] >= sp_t]
    return {
        "IS": summarize_ext(is_tr, t0, sp_t,
                            base_g3=None if base_is is None else base_is["golazos_3r"],
                            base_g6=None if base_is is None else base_is["golazos_6r"]),
        "OOS": summarize_ext(oos_tr, sp_t, t1,
                             base_g3=None if base_oos is None else base_oos["golazos_3r"],
                             base_g6=None if base_oos is None else base_oos["golazos_6r"]),
    }


def dow_breakdown(trades, sp_t, offset_hours=0):
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    out = {}
    for split_name, trs in [("IS", [t for t in trades if t[5] < sp_t]),
                            ("OOS", [t for t in trades if t[5] >= sp_t]),
                            ("ALL", trades)]:
        by_day = {d: [] for d in range(7)}
        for t in trs:
            ts = pd.Timestamp(t[5]) + pd.Timedelta(hours=offset_hours)
            by_day[ts.dayofweek].append(t[3])
        out[split_name] = {}
        for d in range(7):
            rs = np.array(by_day[d], dtype=np.float64)
            n = len(rs)
            if n == 0:
                out[split_name][names[d]] = {"n": 0, "wr": 0.0, "pf": 0.0, "r": 0.0, "g6": 0}
            else:
                gp = float(rs[rs > 0].sum())
                gl = float(-rs[rs <= 0].sum())
                pf = gp / gl if gl > 1e-9 else (99.0 if gp > 0 else 0.0)
                out[split_name][names[d]] = {
                    "n": n,
                    "wr": round(float((rs > 0).mean() * 100.0), 1),
                    "pf": round(pf, 3),
                    "r": round(float(rs.sum()), 2),
                    "g6": int((rs >= 6.0).sum()),
                }
    return out


def main():
    btc_df = lab.load_m15(os.path.join(lab.DATA_DIR, "btcusd_m15_largo.csv"), spread_floor=30.0)
    eth_df = lab.load_m15(os.path.join(lab.OUT_DIR, "ethusd_m15_binance_xmspread.csv"), spread_floor=2.0)

    dfs = {"BTCUSD": btc_df, "ETHUSD": eth_df}
    assets = {sym: lab.prepare_asset(df, sym) for sym, df in dfs.items()}

    for sym, a in assets.items():
        t0, ts, t1 = pd.Timestamp(a["times"][0]), pd.Timestamp(a["split_time"]), pd.Timestamp(a["times"][-1])
        months = (t1 - t0).total_seconds() / (30.4375 * 86400.0)
        print(f"[DATA] {sym}: {a['n']:,} M15 bars ({a['h1_n']:,} H1), {t0} -> {t1} ({months:.1f} mo), split={ts}")

    results = {
        "meta": {
            "split": "IS 60% / OOS 40%",
            "spread_mult": 1.0,
            "btc_range": [str(assets["BTCUSD"]["times"][0]), str(assets["BTCUSD"]["times"][-1])],
            "btc_split": str(assets["BTCUSD"]["split_time"]),
            "eth_range": [str(assets["ETHUSD"]["times"][0]), str(assets["ETHUSD"]["times"][-1])],
            "eth_split": str(assets["ETHUSD"]["split_time"]),
        },
        "dow_diag": {},
        "strategies": {},
    }

    for strat in ["MOM_H1", "SQUEEZE_H1"]:
        results["strategies"][strat] = {}
        results["dow_diag"][strat] = {}

        for sym, a in assets.items():
            h1_close_ts = pd.DatetimeIndex(a["h1_times"]) + pd.Timedelta(hours=1)
            m15_close_ts = pd.DatetimeIndex(a["times"]) + pd.Timedelta(minutes=15)
            h4f = build_h4_features(dfs[sym], m15_close_ts)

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

            base_sig = (
                pd.Series(sig_h1, index=h1_close_ts)
                .reindex(m15_close_ts)
                .fillna(0)
                .values.astype(np.int8)
            )

            # Entry occurs at m15_close_ts (open of bar i+1)
            dow_utc = m15_close_ts.dayofweek.values
            dow_utc6 = (m15_close_ts - pd.Timedelta(hours=6)).dayofweek.values

            is_sun_utc = (dow_utc == 6)
            is_wknd_utc = (dow_utc >= 5)
            is_sun_u6 = (dow_utc6 == 6)
            is_wknd_u6 = (dow_utc6 >= 5)

            def run_sim(sig_arr):
                return lab.simulate_arrays(
                    a["o"], a["h"], a["l"], a["c"], a["sp"], atr_m15_aligned, a["times"], sig_arr,
                    sl_mult=2.2, tp_r=12.0, be_r=1.5, be_buf=0.10, trail_atr=trail_atr,
                    max_bars=168 * 4, spread_mult=1.0, start_idx=600,
                )

            base_tr = run_sim(base_sig)
            base_ev = eval_split_ext(a, base_tr)

            # Day of week diagnostics
            dow_u = dow_breakdown(base_tr, a["split_time"], offset_hours=0)
            dow_6 = dow_breakdown(base_tr, a["split_time"], offset_hours=-6)
            results["dow_diag"][strat][sym] = {"UTC": dow_u, "UTC-6": dow_6}

            print(f"\n--- {strat} | {sym} DOW BREAKDOWN (UTC-6) ---")
            for sp_lbl in ["IS", "OOS"]:
                parts = [f"{d}:{dow_6[sp_lbl][d]['n']}({dow_6[sp_lbl][d]['r']:+.1f}R,PF={dow_6[sp_lbl][d]['pf']:.2f},G6={dow_6[sp_lbl][d]['g6']})"
                         for d in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]]
                print(f"  {sp_lbl:<3}: " + " | ".join(parts))

            # Build filter masks (True = ALLOW trade)
            s_dir = base_sig
            filters = [
                # A: Weekend filters
                ("A_SUN_UTC",       ~is_sun_utc),
                ("A_SAT_SUN_UTC",   ~is_wknd_utc),
                ("A_SUN_UTC6",      ~is_sun_u6),
                ("A_SAT_SUN_UTC6",  ~is_wknd_u6),
                # B: H4 sideways / expansion filters
                ("B_H4_ADX>=15",    h4f["adx"] >= 15.0),
                ("B_H4_ADX>=18",    h4f["adx"] >= 18.0),
                ("B_H4_ADX>=20",    h4f["adx"] >= 20.0),
                ("B_H4_ADX>=25",    h4f["adx"] >= 25.0),
                ("B_H4_SEP>=0.20",  h4f["sep"] >= 0.20),
                ("B_H4_SEP>=0.35",  h4f["sep"] >= 0.35),
                ("B_H4_SEP>=0.50",  h4f["sep"] >= 0.50),
                ("B_H4_SLP3>=0.15", h4f["slope3"] >= 0.15),
                ("B_H4_SLP3>=0.25", h4f["slope3"] >= 0.25),
                ("B_H4_ER10>=0.20", h4f["er10"] >= 0.20),
                ("B_H4_ER10>=0.25", h4f["er10"] >= 0.25),
                ("B_H4_ER10>=0.30", h4f["er10"] >= 0.30),
                ("B_H4_ALIGN",      h4f["ema_dir"] == s_dir),
                ("B_H4_NO_CTR",     h4f["h4_dir"] != -s_dir),
                # C: Combos A + B & Weekend-only H4
                ("C_SUN6+ADX18",    (~is_sun_u6) & (h4f["adx"] >= 18.0)),
                ("C_SUN6+SEP35",    (~is_sun_u6) & (h4f["sep"] >= 0.35)),
                ("C_SUN6+ER25",     (~is_sun_u6) & (h4f["er10"] >= 0.25)),
                ("C_SUN6+NO_CTR",   (~is_sun_u6) & (h4f["h4_dir"] != -s_dir)),
                ("C_WKND6+ADX18",   (~is_wknd_u6) & (h4f["adx"] >= 18.0)),
                ("C_WKND_ONLY_ADX20", (~is_wknd_u6) | (h4f["adx"] >= 20.0)),
                ("C_WKND_ONLY_ALIGN", (~is_wknd_u6) | (h4f["ema_dir"] == s_dir)),
            ]

            sym_res = {"BASE": base_ev}
            print(f"\n=== {strat} | {sym} ===")
            hdr = f"{'Config':<18} | {'IS_N':>4} {'IS_WR':>5} {'IS_PF':>5} {'IS_R':>7} {'IS_DD':>6} {'G6':>3} | {'OOS_N':>5} {'OOS_WR':>6} {'OOS_PF':>6} {'OOS_R':>7} {'OOS_DD':>6} {'G6':>3} {'dG6':>4}"
            print(hdr)
            print("-" * len(hdr))

            def fmt_row(label, ev):
                i, o = ev["IS"], ev["OOS"]
                dg6 = "-" if "delta_6r" not in o else f"{o['delta_6r']:+d}"
                print(
                    f"{label:<18} | {i['n']:>4} {i['wr']:>5.1f} {i['pf']:>5.3f} {i['total_r']:>7.2f} {i['max_dd']:>6.2f} {i['golazos_6r']:>3} "
                    f"| {o['n']:>5} {o['wr']:>6.1f} {o['pf']:>6.3f} {o['total_r']:>7.2f} {o['max_dd']:>6.2f} {o['golazos_6r']:>3} {dg6:>4}"
                )

            fmt_row("BASE", base_ev)
            for name, mask in filters:
                sig_f = np.where(mask, base_sig, 0).astype(np.int8)
                tr = run_sim(sig_f)
                ev = eval_split_ext(a, tr, base_ev["IS"], base_ev["OOS"])
                sym_res[name] = ev
                fmt_row(name, ev)

            results["strategies"][strat][sym] = sym_res

    out_path = os.path.join(LAB_DIR, "weekend_h4_filters_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()

