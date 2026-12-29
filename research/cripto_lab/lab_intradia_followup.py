import os, json, time
import numpy as np
import pandas as pd
import sys
sys.path.insert(0, r"C:\Users\Shaken\Documents\mesa_trading_btc\research\cripto_lab")
import lab_intradia_4fam as lab

t0 = time.time()
btc_df = lab.load_m15(os.path.join(lab.DATA_DIR, "btcusd_m15_largo.csv"), spread_floor=30.0)
eth_df = lab.load_m15(os.path.join(lab.OUT_DIR, "ethusd_m15_binance_xmspread.csv"), spread_floor=2.0)
assets = {"BTCUSD": lab.prepare_asset(btc_df, "BTCUSD"), "ETHUSD": lab.prepare_asset(eth_df, "ETHUSD")}

mom_iv = {}
mom_oos_tr = {}
for sym, a in assets.items():
    tr = lab.simulate_mom_h1(a, spread_mult=1.0)
    ev = lab.eval_split(a, tr, tf="H1")
    mom_iv[sym] = [(t[5], t[6]) for t in tr]
    mom_oos_tr[sym] = ev["oos_trades"]

specs = lab.build_grid()
sig_cache = {sym: {} for sym in assets}
both_pos = []
fam_a_comp = []

for sp in specs:
    ecfg_key = (sp["fam"], sp["tf"], tuple(sorted(sp["ecfg"].items())))
    res = {}
    for sym, a in assets.items():
        if ecfg_key not in sig_cache[sym]:
            if sp["fam"] == "A_AGIL_PB": s_arr, c_sl = lab.sig_fam_a(a, **sp["ecfg"]), None
            elif sp["fam"] == "B_DON_SHORT": s_arr, c_sl = lab.sig_fam_b_don(a, **sp["ecfg"]), None
            elif sp["fam"] == "B_SQUEEZE": s_arr, c_sl = lab.sig_fam_b_squeeze(a, **sp["ecfg"]), None
            elif sp["fam"] == "C_SWEEP": s_arr, c_sl = lab.sig_fam_c_sweep(a, tf=sp["tf"], **sp["ecfg"])
            elif sp["fam"] == "D_H1_PB": s_arr, c_sl = lab.sig_fam_d_pb(a, **sp["ecfg"]), None
            sig_cache[sym][ecfg_key] = (s_arr, c_sl)
        s_arr, c_sl = sig_cache[sym][ecfg_key]
        xcfg = sp["xcfg"]
        if sp["tf"] == "M15":
            atr = a["atr_m15"] if xcfg.get("atr_ref", "H1") == "M15" else a["atr_h1_m15"]
            tr = lab.simulate_arrays(a["o"], a["h"], a["l"], a["c"], a["sp"], atr, a["times"], s_arr,
                                     sl_mult=xcfg["sl_mult"], tp_r=xcfg["tp_r"], be_r=xcfg["be_r"], be_buf=0.10,
                                     trail_atr=xcfg["trail_atr"], max_bars=xcfg["max_bars"], spread_mult=1.0,
                                     start_idx=400, custom_sl_arr=c_sl)
        else:
            tr = lab.simulate_arrays(a["h1_o"], a["h1_h"], a["h1_l"], a["h1_c"], a["h1_sp"], a["h1_atr"],
                                     a["h1_times"], s_arr,
                                     sl_mult=xcfg["sl_mult"], tp_r=xcfg["tp_r"], be_r=xcfg["be_r"], be_buf=0.10,
                                     trail_atr=xcfg["trail_atr"], max_bars=xcfg["max_bars"], spread_mult=1.0,
                                     start_idx=150, custom_sl_arr=c_sl)
        res[sym] = lab.eval_split(a, tr, tf=sp["tf"])

    b_is, b_oos = res["BTCUSD"]["IS"], res["BTCUSD"]["OOS"]
    e_is, e_oos = res["ETHUSD"]["IS"], res["ETHUSD"]["OOS"]

    if sp["fam"] == "A_AGIL_PB" and sp["ecfg"]["side"] == "BOTH" and sp["xcfg"]["sl_mult"] in (1.5, 1.8, 2.0):
        fam_a_comp.append((sp["id"], b_is["pf"], b_oos["pf"], b_oos["tpm"], e_is["pf"], e_oos["pf"], e_oos["tpm"]))

    if b_is["pf"] >= 1.05 and e_is["pf"] >= 1.05 and b_oos["pf"] >= 1.05 and e_oos["pf"] >= 1.05 and min(b_oos["n"], e_oos["n"]) >= 30:
        both_pos.append({
            "id": sp["id"], "fam": sp["fam"], "fg": sp["family_group"], "spec": sp,
            "b_is": b_is["pf"], "b_oos": b_oos["pf"], "b_n": b_oos["n"], "b_r": b_oos["total_r"],
            "e_is": e_is["pf"], "e_oos": e_oos["pf"], "e_n": e_oos["n"], "e_r": e_oos["total_r"],
            "comb_tpm": round(b_oos["tpm"] + e_oos["tpm"], 2),
            "min_all": min(b_is["pf"], e_is["pf"], b_oos["pf"], e_oos["pf"]),
            "min_oos": min(b_oos["pf"], e_oos["pf"]),
        })

both_pos.sort(key=lambda x: (x["min_all"], x["min_oos"], x["b_r"] + x["e_r"]), reverse=True)
print(f"Configs with ALL 4 PFs (BTC/ETH IS & OOS) >= 1.05 and OOS n>=30: {len(both_pos)}")
for x in both_pos[:15]:
    print(f"  {x['id']} | BTC {x['b_is']}/{x['b_oos']} (n={x['b_n']}, R={x['b_r']}) | ETH {x['e_is']}/{x['e_oos']} (n={x['e_n']}, R={x['e_r']}) | tpm={x['comb_tpm']} | min4={x['min_all']}")

print("\n=== FAMILY A: H4 vs NO_H4 (BOTH, RUN_H1_15_45 & FIX_H1_18_25R) ===")
for row in fam_a_comp:
    if "RUN_H1_15_45" in row[0] or "FIX_H1_18_25R" in row[0]:
        print(f"  {row[0]:38s} | BTC IS/OOS={row[1]:.3f}/{row[2]:.3f} ({row[3]}/m) | ETH IS/OOS={row[4]:.3f}/{row[5]:.3f} ({row[6]}/m)")

# Deep validate top 4 from both_pos (especially B_SQZ and B_DON_SHORT)
deep_targets = []
seen_fams = set()
for x in both_pos:
    if len(deep_targets) < 4:
        deep_targets.append(x["spec"])
        seen_fams.add(x["fam"])

# Ensure best B_DON_SHORT is included if not already
b_don_pos = [x for x in both_pos if x["fam"] == "B_DON_SHORT"]
if b_don_pos and all(t["fam"] != "B_DON_SHORT" for t in deep_targets):
    deep_targets.append(b_don_pos[0]["spec"])

print(f"\n=== DEEP VALIDATION OF TOP IS+OOS CONSISTENT CANDIDATES ({len(deep_targets)}) ===")
deep_out = []
for sp in deep_targets:
    d_out = {"id": sp["id"], "fam": sp["fam"], "tf": sp["tf"], "ecfg": sp["ecfg"], "xcfg": sp["xcfg"], "assets": {}}
    cand_oos_tr = {}
    for sym, a in assets.items():
        sig, c_sl, tr_10 = lab.run_config(a, sp, spread_mult=1.0)
        ev_10 = lab.eval_split(a, tr_10, tf=sp["tf"])
        _, _, tr_15 = lab.run_config(a, sp, spread_mult=1.5)
        ev_15 = lab.eval_split(a, tr_15, tf=sp["tf"])
        _, _, tr_00 = lab.run_config(a, sp, spread_mult=0.0)
        ev_00 = lab.eval_split(a, tr_00, tf=sp["tf"])
        ov = lab.overlap_stats(ev_10["oos_trades"], mom_iv[sym])
        perm = lab.permutation_test(a, sp, sig, c_sl, ev_10["OOS"]["pf"], ev_10["OOS"]["total_r"], n_perm=300, seed=42)
        cand_oos_tr[sym] = ev_10["oos_trades"]
        d_out["assets"][sym] = {"IS": ev_10["IS"], "OOS": ev_10["OOS"], "OOS_15x": ev_15["OOS"], "OOS_00x": ev_00["OOS"], "overlap_mom_h1": ov, "perm_oos": perm}
    stand = lab.portfolio_oos_stats([cand_oos_tr["BTCUSD"], cand_oos_tr["ETHUSD"]], assets["BTCUSD"]["split_time"], assets["BTCUSD"]["times"][-1])
    port = lab.portfolio_oos_stats([mom_oos_tr["BTCUSD"], mom_oos_tr["ETHUSD"], cand_oos_tr["BTCUSD"], cand_oos_tr["ETHUSD"]], assets["BTCUSD"]["split_time"], assets["BTCUSD"]["times"][-1])
    plat = lab.neighbor_plateau_check(assets, sp)
    d_out["standalone_comb_oos"] = stand
    d_out["portfolio_mom_plus_cand_oos"] = port
    d_out["plateau"] = plat
    deep_out.append(d_out)
    b, e = d_out["assets"]["BTCUSD"], d_out["assets"]["ETHUSD"]
    print(f"\n>> {sp['id']}")
    print(f"   BTC: IS PF={b['IS']['pf']} (n={b['IS']['n']}, R={b['IS']['total_r']}) | OOS PF={b['OOS']['pf']} (n={b['OOS']['n']}, {b['OOS']['tpm']}/m, R={b['OOS']['total_r']}, DD={b['OOS']['max_dd']}, g3={b['OOS']['golazos_3r']}) | 1.5x={b['OOS_15x']['pf']} | 0x={b['OOS_00x']['pf']} | perm p_pf={b['perm_oos']['p_pf']} p_r={b['perm_oos']['p_r']} | flat={b['overlap_mom_h1']['when_flat_pct']}%")
    print(f"   ETH: IS PF={e['IS']['pf']} (n={e['IS']['n']}, R={e['IS']['total_r']}) | OOS PF={e['OOS']['pf']} (n={e['OOS']['n']}, {e['OOS']['tpm']}/m, R={e['OOS']['total_r']}, DD={e['OOS']['max_dd']}, g3={e['OOS']['golazos_3r']}) | 1.5x={e['OOS_15x']['pf']} | 0x={e['OOS_00x']['pf']} | perm p_pf={e['perm_oos']['p_pf']} p_r={e['perm_oos']['p_r']} | flat={e['overlap_mom_h1']['when_flat_pct']}%")
    print(f"   Standalone OOS: {stand['tpm']}/m, PF={stand['pf']}, R={stand['total_r']}, DD={stand['max_dd']}, R/DD={stand['r_dd']}")
    print(f"   MOM+Cand OOS:   {port['tpm']}/m, PF={port['pf']}, R={port['total_r']}, DD={port['max_dd']}, R/DD={port['r_dd']}")
    print(f"   Plateau: {plat['pass_ge_110']}/{plat['total']} ({plat['pct']}%)")

# Append to intradia_4fam_results.json
out_path = os.path.join(lab.OUT_DIR, "intradia_4fam_results.json")
with open(out_path, "r", encoding="utf-8") as f:
    main_j = json.load(f)
main_j["is_oos_consistent_ge_105"] = [{k: v for k, v in x.items() if k != "spec"} for x in both_pos[:25]]
main_j["deep_validation_is_oos_consistent"] = deep_out
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(main_j, f, indent=2, default=str)
print(f"\nUpdated {out_path} in {time.time() - t0:.1f}s")
