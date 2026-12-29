#!/usr/bin/env python3
"""Portfolio & live-spread ($0.55) verification for GOLD:
Does adding AGIL PULLBACK_M15 (BUY+SELL, RUPTURA_M15 OFF) to the H1 trident
improve or degrade GOLD expectancy, DD, and golazos under 1-position-per-symbol?
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd

from lab_gold_buy_sell import (
    DATA, load_csv, prepare_h1, prepare_m15,
    run_don, run_mom, run_orb, run_agil_gold,
    summarize_trades, Trade,
)


def merge_single_position(trades_by_fam: list[tuple[str, list[Trade]]]) -> tuple[list[Trade], dict[str, int]]:
    """Simulate 1-position-per-symbol lock on GOLD: chronological by entry_idx."""
    tagged = []
    for fam, ts in trades_by_fam:
        for t in ts:
            tagged.append((t.entry_idx, fam, t))
    tagged.sort(key=lambda x: x[0])
    accepted: list[Trade] = []
    counts: dict[str, int] = {}
    busy_until = -1
    for ei, fam, t in tagged:
        if ei <= busy_until:
            continue
        accepted.append(t)
        counts[fam] = counts.get(fam, 0) + 1
        busy_until = t.exit_idx
    return accepted, counts


def map_h1_trades_to_m15_idx(h1_trades: list[Trade], h1_idx: pd.DatetimeIndex, m15_idx: pd.DatetimeIndex, split_m15: int) -> list[Trade]:
    out = []
    for t in h1_trades:
        t_in = h1_idx[t.entry_idx]
        t_out = h1_idx[min(t.exit_idx, len(h1_idx) - 1)]
        m_in = int(m15_idx.searchsorted(t_in))
        m_out = int(m15_idx.searchsorted(t_out))
        if m_in < len(m15_idx):
            out.append(Trade(m_in, min(m_out, len(m15_idx) - 1), t.side, t.r_net, m_in >= split_m15))
    return out


def main():
    df_m15 = load_csv(DATA / "gold_m15.csv")
    split_m15 = int(len(df_m15) * 0.60)
    arr_m15 = prepare_m15(df_m15)

    # Also build H1 over the exact same 2024-10 -> 2026-12 window (with warmup from gold_h1_multi.csv)
    df_h1_full = load_csv(DATA / "gold_h1_multi.csv")
    start_m15 = df_m15.index[0]
    arr_h1 = prepare_h1(df_h1_full)
    split_ts = df_m15.index[split_m15]
    split_h1_win = int(df_h1_full.index.searchsorted(split_ts))
    start_h1_win = int(df_h1_full.index.searchsorted(start_m15))

    def filter_win(ts: list[Trade]) -> list[Trade]:
        return [t for t in ts if t.entry_idx >= start_h1_win]

    for label, sm, floor_usd in [("CSV_1.0x", 1.0, 0.35), ("CSV_1.5x", 1.5, 0.35), ("LIVE_$0.55_1.0x", 1.0, 0.55), ("LIVE_$0.55_1.5x", 1.5, 0.55)]:
        if floor_usd > 0.35:
            arr_m15_c = dict(arr_m15)
            arr_m15_c["sp"] = np.maximum(arr_m15["sp"], floor_usd)
            arr_h1_c = dict(arr_h1)
            arr_h1_c["sp"] = np.maximum(arr_h1["sp"], floor_usd)
        else:
            arr_m15_c, arr_h1_c = arr_m15, arr_h1

        don_t = map_h1_trades_to_m15_idx(filter_win(run_don(arr_h1_c, split_h1_win, True, False, "none", sm)), df_h1_full.index, df_m15.index, split_m15)
        mom_t = map_h1_trades_to_m15_idx(filter_win(run_mom(arr_h1_c, split_h1_win, True, False, "none", sm)), df_h1_full.index, df_m15.index, split_m15)
        orb_t = map_h1_trades_to_m15_idx(filter_win(run_orb(arr_h1_c, split_h1_win, True, False, "none", sm)), df_h1_full.index, df_m15.index, split_m15)

        agil_pb_bidir = run_agil_gold(arr_m15_c, split_m15, {"PULLBACK"}, True, True, "non_contra", False, sm)
        agil_pb_short = run_agil_gold(arr_m15_c, split_m15, {"PULLBACK"}, False, True, "non_contra", False, sm)
        agil_pg_bidir = run_agil_gold(arr_m15_c, split_m15, {"PULLBACK", "GIRO"}, True, True, "non_contra", False, sm)

        print(f"\n=== {label} (2024-10 -> 2026-12, 1-pos/symbol lock) ===")
        for pname, fams in [
            ("1. BASE_TRIDENT_H1 (LONG only)", [("DON", don_t), ("MOM", mom_t), ("ORB", orb_t)]),
            ("2. TRIDENT + AGIL_PB_BIDIR", [("DON", don_t), ("MOM", mom_t), ("ORB", orb_t), ("AGIL_PB", agil_pb_bidir)]),
            ("3. TRIDENT + AGIL_PB_SHORT_ONLY", [("DON", don_t), ("MOM", mom_t), ("ORB", orb_t), ("AGIL_PB_S", agil_pb_short)]),
            ("4. TRIDENT + AGIL_PB_GIRO_BIDIR", [("DON", don_t), ("MOM", mom_t), ("ORB", orb_t), ("AGIL_PG", agil_pg_bidir)]),
            ("5. STANDALONE AGIL_PB_BIDIR", [("AGIL_PB", agil_pb_bidir)]),
            ("6. STANDALONE AGIL_PB_GIRO_BIDIR", [("AGIL_PG", agil_pg_bidir)]),
        ]:
            acc, cnts = merge_single_position(fams)
            s = summarize_trades(acc, split_m15)
            a, i, o = s["all"], s["is"], s["oos"]
            print(
                f"{pname:<33} | n={a['n']:>3} (IS {i['n']:>3}/OOS {o['n']:>3}) | "
                f"PF IS={i['pf']:>5.3f} OOS={o['pf']:>5.3f} | R={a['r']:>+6.1f} (IS {i['r']:>+5.1f}/OOS {o['r']:>+5.1f}) | "
                f"DD={a['dd']:>4.1f} | >=4R:{a['g4']:>2} >=6R:{a['g6']:>2} | mix={cnts}"
            )


if __name__ == "__main__":
    main()
