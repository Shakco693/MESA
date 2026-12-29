"""Backtest IS/OOS: H1 Breakout Candle Quality filters on MOM_H1 (BTCUSD & ETHUSD).

Uses the exact same dataset (33.9 months, 2024-02-07 -> 2026-12-06, ~99k M15 bars, IS 60% / OOS 40%
split at 2025-10-19), real XM spreads, no-lookahead H1->M15 causal alignment, and M15 intrabar
simulation as research/cripto_lab/lab_weekend_h4_filters.py.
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


def sig_mom_h1_with_features(asset):
    """Exact live MOM_H1 signal generator + strictly causal H1 breakout candle quality features."""
    o = asset["h1_o"]
    h = asset["h1_h"]
    l = asset["h1_l"]
    c = asset["h1_c"]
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

    rng = h - l
    rng_safe = np.where(rng > 1e-12, rng, np.nan)
    atr_safe = np.where(atr_sma > 1e-12, atr_sma, np.nan)

    # Directional body/range: positive when candle closes in breakout direction
    dir_body_ratio = np.where(sig == 1, (c - o) / rng_safe,
                     np.where(sig == -1, (o - c) / rng_safe, np.nan))
    # Wick against breakout direction: upper wick for BUY, lower wick for SELL
    wick_against = np.where(sig == 1, (h - np.maximum(o, c)) / rng_safe,
                   np.where(sig == -1, (np.minimum(o, c) - l) / rng_safe, np.nan))
    # Close Location Value in breakout direction (1.0 = closed right at extreme)
    clv = np.where(sig == 1, (c - l) / rng_safe,
          np.where(sig == -1, (h - c) / rng_safe, np.nan))
    # Breakout margin beyond Donchian channel in ATR_H1 units
    margin_atr = np.where(sig == 1, (c - don_h) / atr_safe,
                 np.where(sig == -1, (don_l - c) / atr_safe, np.nan))
    # H1 bar range in ATR_H1 units (anti-climax)
    range_atr = rng / atr_safe

    feats = {
        "body_ratio": dir_body_ratio,
        "wick_against": wick_against,
        "clv": clv,
        "margin_atr": margin_atr,
        "range_atr": range_atr,
    }
    return sig, atr_sma, feats


def summarize_ext(trades, t_start, t_end, base=None):
    s = lab.summarize_trades(trades, t_start, t_end)
    rs = np.array([t[3] for t in trades], dtype=np.float64) if trades else np.array([], dtype=np.float64)
    g3 = int((rs >= 3.0).sum())
    g6 = int((rs >= 6.0).sum())
    s["golazos_3r"] = g3
    s["golazos_6r"] = g6
    if base is not None:
        s["freq_pct"] = round(100.0 * s["n"] / base["n"], 1) if base["n"] > 0 else 0.0
        s["delta_3r"] = int(g3 - base["golazos_3r"])
        s["delta_6r"] = int(g6 - base["golazos_6r"])
    else:
        s["freq_pct"] = 100.0
        s["delta_3r"] = 0
        s["delta_6r"] = 0
    return s


def eval_split_ext(asset, trades, base_ev=None):
    sp_t = asset["split_time"]
    t0 = asset["times"][600]
    t1 = asset["times"][-1]
    is_tr = [t for t in trades if t[5] < sp_t]
    oos_tr = [t for t in trades if t[5] >= sp_t]
    return {
        "IS": summarize_ext(is_tr, t0, sp_t, base=None if base_ev is None else base_ev["IS"]),
        "OOS": summarize_ext(oos_tr, sp_t, t1, base=None if base_ev is None else base_ev["OOS"]),
    }


def yearly_breakdown(trades):
    out = {}
    for yr in [2024, 2025, 2026]:
        tr = [t for t in trades if pd.Timestamp(t[5]).year == yr]
        rs = np.array([t[3] for t in tr], dtype=np.float64) if tr else np.array([], dtype=np.float64)
        n = len(rs)
        if n == 0:
            out[str(yr)] = {"n": 0, "wr": 0.0, "pf": 0.0, "r": 0.0, "g3": 0, "g6": 0}
        else:
            gp = float(rs[rs > 0].sum())
            gl = float(-rs[rs <= 0].sum())
            pf = gp / gl if gl > 1e-9 else (99.0 if gp > 0 else 0.0)
            out[str(yr)] = {
                "n": n,
                "wr": round(float((rs > 0).mean() * 100.0), 1),
                "pf": round(pf, 3),
                "r": round(float(rs.sum()), 2),
                "g3": int((rs >= 3.0).sum()),
                "g6": int((rs >= 6.0).sum()),
            }
    return out


def build_filters(f):
    b = f["body_ratio"]
    w = f["wick_against"]
    c = f["clv"]
    m = f["margin_atr"]
    r = f["range_atr"]
    return [
        # 1. Body / Range
        ("BODY>=0.35",     b >= 0.35),
        ("BODY>=0.45",     b >= 0.45),
        ("BODY>=0.55",     b >= 0.55),
        # 2. Wick against breakout
        ("WICK<=0.35",     w <= 0.35),
        ("WICK<=0.25",     w <= 0.25),
        ("WICK<=0.15",     w <= 0.15),
        # 3. Close Location Value (extreme third/quarter)
        ("CLV>=0.65",      c >= 0.65),
        ("CLV>=0.70",      c >= 0.70),
        ("CLV>=0.75",      c >= 0.75),
        ("CLV>=0.80",      c >= 0.80),
        # 4. Breakout margin beyond Donchian (in ATR_H1)
        ("MARG>=0.05",     m >= 0.05),
        ("MARG>=0.10",     m >= 0.10),
        ("MARG>=0.15",     m >= 0.15),
        ("MARG>=0.20",     m >= 0.20),
        # 5. Anti-climax H1 range ceiling (in ATR_H1)
        ("RNG<=3.0",       r <= 3.0),
        ("RNG<=2.6",       r <= 2.6),
        ("RNG<=2.2",       r <= 2.2),
        ("RNG<=2.0",       r <= 2.0),
        # 6. Clean 2-filter combos
        ("MARG05+BODY35",  (m >= 0.05) & (b >= 0.35)),
        ("MARG10+BODY35",  (m >= 0.10) & (b >= 0.35)),
        ("MARG10+BODY45",  (m >= 0.10) & (b >= 0.45)),
        ("MARG05+CLV70",   (m >= 0.05) & (c >= 0.70)),
        ("MARG10+CLV70",   (m >= 0.10) & (c >= 0.70)),
        ("MARG05+WICK25",  (m >= 0.05) & (w <= 0.25)),
        ("MARG10+WICK25",  (m >= 0.10) & (w <= 0.25)),
        ("MARG05+RNG26",   (m >= 0.05) & (r <= 2.6)),
        ("MARG10+RNG26",   (m >= 0.10) & (r <= 2.6)),
        ("BODY35+RNG26",   (b >= 0.35) & (r <= 2.6)),
        ("BODY45+RNG26",   (b >= 0.45) & (r <= 2.6)),
        ("CLV70+RNG26",    (c >= 0.70) & (r <= 2.6)),
        ("WICK25+RNG26",   (w <= 0.25) & (r <= 2.6)),
        ("BODY35+RNG22",   (b >= 0.35) & (r <= 2.2)),
        ("CLV70+RNG22",    (c >= 0.70) & (r <= 2.2)),
    ]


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
            "strategy": "MOM_H1",
            "split": "IS 60% / OOS 40%",
            "btc_range": [str(assets["BTCUSD"]["times"][0]), str(assets["BTCUSD"]["times"][-1])],
            "btc_split": str(assets["BTCUSD"]["split_time"]),
            "eth_range": [str(assets["ETHUSD"]["times"][0]), str(assets["ETHUSD"]["times"][-1])],
            "eth_split": str(assets["ETHUSD"]["split_time"]),
        },
        "stage1": {},
        "stage2_robustness": {},
    }

    # Cache per-symbol runners & masks
    sym_ctx = {}
    for sym, a in assets.items():
        h1_close_ts = pd.DatetimeIndex(a["h1_times"]) + pd.Timedelta(hours=1)
        m15_close_ts = pd.DatetimeIndex(a["times"]) + pd.Timedelta(minutes=15)
        sig_h1, atr_h1_sma, feats = sig_mom_h1_with_features(a)
        atr_m15_aligned = (
            pd.Series(atr_h1_sma, index=h1_close_ts)
            .reindex(m15_close_ts, method="ffill")
            .fillna(0.0)
            .values.astype(np.float64)
        )

        def make_m15_sig(h1_sig_arr, _h1_close_ts=h1_close_ts, _m15_close_ts=m15_close_ts):
            return (
                pd.Series(h1_sig_arr, index=_h1_close_ts)
                .reindex(_m15_close_ts)
                .fillna(0)
                .values.astype(np.int8)
            )

        def run_sim(h1_sig_arr, spread_mult=1.0, _a=a, _atr=atr_m15_aligned, _mk=make_m15_sig):
            sig_m15 = _mk(h1_sig_arr)
            return lab.simulate_arrays(
                _a["o"], _a["h"], _a["l"], _a["c"], _a["sp"], _atr, _a["times"], sig_m15,
                sl_mult=2.2, tp_r=12.0, be_r=1.5, be_buf=0.10, trail_atr=6.0,
                max_bars=168 * 4, spread_mult=spread_mult, start_idx=600,
            )

        base_tr = run_sim(sig_h1, spread_mult=1.0)
        base_ev = eval_split_ext(a, base_tr)
        filters = build_filters(feats)
        sym_ctx[sym] = {
            "a": a, "sig_h1": sig_h1, "feats": feats, "filters": filters,
            "run_sim": run_sim, "base_ev": base_ev, "base_tr": base_tr,
        }

        sym_res = {"BASE": base_ev}
        print(f"\n=== MOM_H1 | {sym} (spread 1.0x) ===")
        hdr = f"{'Config':<16} | {'IS_N':>4} {'Freq':>5} {'WR':>5} {'PF':>6} {'RetR':>7} {'DD':>6} {'G3':>3} {'G6':>3} | {'OOS_N':>5} {'Freq':>5} {'WR':>5} {'PF':>6} {'RetR':>7} {'DD':>6} {'G3':>3} {'G6':>3}"
        print(hdr)
        print("-" * len(hdr))

        def fmt_row(label, ev):
            i, o = ev["IS"], ev["OOS"]
            print(
                f"{label:<16} | {i['n']:>4} {i['freq_pct']:>4.0f}% {i['wr']:>5.1f} {i['pf']:>6.3f} {i['total_r']:>7.2f} {i['max_dd']:>6.2f} {i['golazos_3r']:>3} {i['golazos_6r']:>3} "
                f"| {o['n']:>5} {o['freq_pct']:>4.0f}% {o['wr']:>5.1f} {o['pf']:>6.3f} {o['total_r']:>7.2f} {o['max_dd']:>6.2f} {o['golazos_3r']:>3} {o['golazos_6r']:>3}"
            )

        fmt_row("BASE", base_ev)
        for name, mask in filters:
            sig_f = np.where((sig_h1 != 0) & mask, sig_h1, 0).astype(np.int8)
            tr = run_sim(sig_f, spread_mult=1.0)
            ev = eval_split_ext(a, tr, base_ev=base_ev)
            sym_res[name] = ev
            fmt_row(name, ev)

        results["stage1"][sym] = sym_res

    # Rank candidates that improve or maintain both assets
    all_names = [name for name, _ in sym_ctx["BTCUSD"]["filters"]]
    scored = []
    for name in all_names:
        b_ev = results["stage1"]["BTCUSD"][name]
        e_ev = results["stage1"]["ETHUSD"][name]
        b_base = results["stage1"]["BTCUSD"]["BASE"]
        e_base = results["stage1"]["ETHUSD"]["BASE"]
        # Check criteria
        min_freq = min(b_ev["IS"]["freq_pct"], b_ev["OOS"]["freq_pct"],
                       e_ev["IS"]["freq_pct"], e_ev["OOS"]["freq_pct"])
        d_pf_btc_is = b_ev["IS"]["pf"] - b_base["IS"]["pf"]
        d_pf_btc_oos = b_ev["OOS"]["pf"] - b_base["OOS"]["pf"]
        d_pf_eth_is = e_ev["IS"]["pf"] - e_base["IS"]["pf"]
        d_pf_eth_oos = e_ev["OOS"]["pf"] - e_base["OOS"]["pf"]
        score = d_pf_btc_is + 1.5 * d_pf_btc_oos + d_pf_eth_is + 2.0 * d_pf_eth_oos
        scored.append((score, name, min_freq, d_pf_btc_is, d_pf_btc_oos, d_pf_eth_is, d_pf_eth_oos))

    scored.sort(reverse=True)
    print("\n=== TOP CANDIDATES (COMBINED BTC+ETH DELTA PF) ===")
    for sc, name, mf, bi, bo, ei, eo in scored[:12]:
        print(f"  {name:<16} | score={sc:+.3f} | minFreq={mf:>4.1f}% | BTC dPF IS={bi:+.3f} OOS={bo:+.3f} | ETH dPF IS={ei:+.3f} OOS={eo:+.3f}")

    # Stage 2: Robustness (1.5x spread + yearly 2024/2025/2026) on BASE + top 6 candidates
    top_names = ["BASE"] + [x[1] for x in scored[:6]]
    print("\n=== STAGE 2: ROBUSTNESS (SPREAD 1.5x + YEARLY 2024/2025/2026) ===")
    for name in top_names:
        results["stage2_robustness"][name] = {}
        print(f"\n--- {name} ---")
        for sym in ["BTCUSD", "ETHUSD"]:
            ctx = sym_ctx[sym]
            if name == "BASE":
                sig_f = ctx["sig_h1"]
            else:
                mask = dict(ctx["filters"])[name]
                sig_f = np.where((ctx["sig_h1"] != 0) & mask, ctx["sig_h1"], 0).astype(np.int8)
            tr10 = ctx["run_sim"](sig_f, spread_mult=1.0)
            tr15 = ctx["run_sim"](sig_f, spread_mult=1.5)
            ev15 = eval_split_ext(ctx["a"], tr15, base_ev=ctx["base_ev"])
            yr10 = yearly_breakdown(tr10)
            results["stage2_robustness"][name][sym] = {
                "spread_1_5x": ev15,
                "yearly_1_0x": yr10,
            }
            i15, o15 = ev15["IS"], ev15["OOS"]
            yr_str = " | ".join(
                f"{y}: n={yr10[y]['n']} PF={yr10[y]['pf']:.2f} R={yr10[y]['r']:+.1f} G3={yr10[y]['g3']} G6={yr10[y]['g6']}"
                for y in ["2024", "2025", "2026"]
            )
            print(f"  {sym} 1.5x: IS PF={i15['pf']:.3f} R={i15['total_r']:+.1f} DD={i15['max_dd']:.1f} G6={i15['golazos_6r']} | OOS PF={o15['pf']:.3f} R={o15['total_r']:+.1f} DD={o15['max_dd']:.1f} G6={o15['golazos_6r']}")
            print(f"  {sym} YRs : {yr_str}")

    out_path = os.path.join(LAB_DIR, "mom_candle_quality_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()

