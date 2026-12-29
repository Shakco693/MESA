
import os, math
import numpy as np
import pandas as pd

DATA_DIR = r"C:\Users\Shaken\Documents\mesa_trading_btc\data"
H1_PATH = os.path.join(DATA_DIR, "us100cash_h1_multi.csv")
M15_PATH = os.path.join(DATA_DIR, "us100cash_m15.csv")

def load_csv(path):
    df = pd.read_csv(path)
    df['time'] = pd.to_datetime(df['time'])
    df = df.sort_values('time').reset_index(drop=True)
    # US100Cash has 2 digits -> 1 point = 0.01 price
    nz = df.loc[df['spread'] > 0, 'spread']
    med_spr = float(nz.median()) if len(nz) > 0 else 290.0
    df['spr_px'] = np.where(df['spread'] > 0, df['spread'] * 0.01, med_spr * 0.01)
    return df, med_spr

h1, h1_med = load_csv(H1_PATH)
m15, m15_med = load_csv(M15_PATH)
print(f"H1: {len(h1)} bars ({h1['time'].iloc[0]} .. {h1['time'].iloc[-1]}), median nonzero spread={h1_med:.1f} pts ({h1_med*0.01:.2f} px)")
print(f"M15: {len(m15)} bars ({m15['time'].iloc[0]} .. {m15['time'].iloc[-1]}), median nonzero spread={m15_med:.1f} pts ({m15_med*0.01:.2f} px)")

# Check hourly range profile on M15 to identify server timezone & active Nasdaq hours
m15['hour'] = m15['time'].dt.hour
m15['rng'] = m15['high'] - m15['low']
hr_prof = m15.groupby('hour')['rng'].mean()
print("\nM15 avg bar range by server hour:")
print(" ".join(f"{h:02d}:{v:.1f}" for h, v in hr_prof.items()))

def calc_tr(df):
    h, l, c = df['high'].values, df['low'].values, df['close'].values
    pc = np.roll(c, 1); pc[0] = c[0]
    return np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))

def sma(arr, n):
    return pd.Series(arr).rolling(n).mean().values

def ema(arr, n):
    return pd.Series(arr).ewm(span=n, adjust=False).mean().values

def summarize(trades, label=""):
    if not trades:
        return dict(label=label, n=0, wr=0, pf=0, netR=0, maxDD=0, g3=0, g4=0, maxR=0)
    rs = np.array([t['r'] for t in trades], dtype=float)
    wins = rs[rs > 0].sum()
    losses = -rs[rs < 0].sum()
    pf = wins / losses if losses > 1e-9 else (99.0 if wins > 0 else 0.0)
    eq = np.cumsum(rs)
    peak = np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]
    dd = float((peak - eq).max()) if len(eq) else 0.0
    return dict(
        label=label,
        n=len(rs),
        wr=100.0 * (rs > 0).mean(),
        pf=pf,
        netR=float(rs.sum()),
        maxDD=dd,
        g3=int((rs >= 3.0).sum()),
        g4=int((rs >= 4.0).sum()),
        maxR=float(rs.max()),
    )

def fmt(st):
    return (f"{st['label']:<34} | n={st['n']:4d} | WR={st['wr']:4.1f}% | PF={st['pf']:5.2f} | "
            f"NetR={st['netR']:+7.2f}R | DD={st['maxDD']:5.2f}R | >=3R:{st['g3']:3d} >=4R:{st['g4']:3d} max:{st['maxR']:+5.2f}R")

# ==============================================================================
# PART 1: H1 CORE (S1 + S4 + S6) on 60,000 H1 bars (60/40 IS/OOS)
# ==============================================================================
print("\n================ PART 1: H1 CORE (S1/S4/S6) ================")
h1['tr'] = calc_tr(h1)
h1['atr14'] = sma(h1['tr'].values, 14)
h1['atr100'] = sma(h1['tr'].values, 100)
h1['sma800'] = sma(h1['close'].values, 800)
h1['sma1200'] = sma(h1['close'].values, 1200)
for p in (72, 120, 200):
    h1[f'hi{p}'] = pd.Series(h1['high'].values).shift(1).rolling(p).max().values
    h1[f'lo{p}'] = pd.Series(h1['low'].values).shift(1).rolling(p).min().values

# Align signals at closed bar i, enter at open of bar i+1
def run_h1_core(df, start_i, end_i, dir_mode="BOTH", spr_mult=1.0,
                use_s1=True, use_s4=True, use_s6=True,
                slope_bars=24, trend_mode=1, trend_atr=1.0,
                s1_sl=1.5, s1_tr=6.0, s1_mb=120,
                s4_sl=1.5, s4_tr=4.0,
                s6_sl=1.5, s6_tr=4.0,
                be_r=1.0, be_lock=0.10, single_pos=True,
                hour_allow=None):
    O = df['open'].values; H = df['high'].values; L = df['low'].values; C = df['close'].values
    SPR = df['spr_px'].values * spr_mult
    ATR14 = df['atr14'].values; ATR100 = df['atr100'].values
    SM800 = df['sma800'].values; SM1200 = df['sma1200'].values
    HI200, LO200 = df['hi200'].values, df['lo200'].values
    HI120, LO120 = df['hi120'].values, df['lo120'].values
    HI72, LO72 = df['hi72'].values, df['lo72'].values
    HRS = df['time'].dt.hour.values

    trades = []
    # open positions list of dicts
    pos = None  # single_pos=True matches NEXUS cap of 1 open pos on symbol

    for i in range(max(start_i, 1250), end_i - 1):
        # 1. Manage open position on bar i
        if pos is not None:
            pos['bars'] += 1
            d = pos['dir']
            r0 = pos['r0']
            # Check SL hit during bar i (conservative: SL checked before trail update)
            if d == 1:
                if L[i] <= pos['sl']:
                    exit_px = pos['sl']
                    r = (exit_px - pos['entry']) / r0
                    trades.append({'r': r, 's': pos['s'], 'dir': d})
                    pos = None
                else:
                    # Update BE and trailing on bar close
                    if be_r > 0 and not pos['be'] and (H[i] - pos['entry']) >= be_r * r0:
                        ns = pos['entry'] + be_lock * r0
                        if ns > pos['sl']:
                            pos['sl'] = ns
                        pos['be'] = True
                    # NEXUS H1 trailing: Close - trk * ATR14 (only moves favorably)
                    ns = C[i] - pos['trk'] * ATR14[i]
                    if ns > pos['sl']:
                        pos['sl'] = ns
                    if pos['mb'] > 0 and pos['bars'] >= pos['mb']:
                        r = (C[i] - pos['entry']) / r0
                        trades.append({'r': r, 's': pos['s'], 'dir': d})
                        pos = None
            else:
                if H[i] + SPR[i] >= pos['sl']:
                    exit_px = pos['sl']
                    r = (pos['entry'] - exit_px) / r0
                    trades.append({'r': r, 's': pos['s'], 'dir': d})
                    pos = None
                else:
                    if be_r > 0 and not pos['be'] and (pos['entry'] - (L[i] + SPR[i])) >= be_r * r0:
                        ns = pos['entry'] - be_lock * r0
                        if ns < pos['sl']:
                            pos['sl'] = ns
                        pos['be'] = True
                    ns = C[i] + SPR[i] + pos['trk'] * ATR14[i]
                    if ns < pos['sl']:
                        pos['sl'] = ns
                    if pos['mb'] > 0 and pos['bars'] >= pos['mb']:
                        r = (pos['entry'] - (C[i] + SPR[i])) / r0
                        trades.append({'r': r, 's': pos['s'], 'dir': d})
                        pos = None

        if pos is not None and single_pos:
            continue

        if hour_allow is not None and HRS[i+1] not in hour_allow:
            continue

        c = C[i]; sm = SM800[i]; smp = SM800[i - slope_bars]; atr = ATR14[i]
        if np.isnan(sm) or np.isnan(smp) or np.isnan(atr) or atr <= 0 or np.isnan(ATR100[i]) or ATR100[i] <= 0:
            continue

        bull = (sm > smp) or (trend_mode >= 1 and c > sm + trend_atr * atr)
        bear = (sm < smp) or (trend_mode >= 1 and c < sm - trend_atr * atr)
        vexp = (atr / ATR100[i]) > 1.2

        sig = 0; strat = 0; slk = 1.5; trk = 4.0; mb = 0
        # Priority S1 -> S4 -> S6 (matching NEXUS OnTick order)
        if use_s1:
            if c > HI200[i] and bull and vexp:
                sig, strat, slk, trk, mb = 1, 1, s1_sl, s1_tr, s1_mb
            elif c < LO200[i] and bear and vexp:
                sig, strat, slk, trk, mb = -1, 1, s1_sl, s1_tr, s1_mb
        if sig == 0 and use_s4:
            if c > HI120[i] and bull:
                sig, strat, slk, trk, mb = 1, 4, s4_sl, s4_tr, 0
            elif c < LO120[i] and bear:
                sig, strat, slk, trk, mb = -1, 4, s4_sl, s4_tr, 0
        if sig == 0 and use_s6:
            if c > HI72[i] and bull:
                sig, strat, slk, trk, mb = 1, 6, s6_sl, s6_tr, 0
            elif c < LO72[i] and bear:
                sig, strat, slk, trk, mb = -1, 6, s6_sl, s6_tr, 0

        if sig == 0:
            continue

        if dir_mode == "BUY_ONLY" and sig < 0:
            continue
        if dir_mode == "SELL_D1_BEAR" and sig < 0:
            if not (c < SM1200[i] and sm < smp):
                continue

        # Enter at open of bar i+1
        dist = slk * atr
        if sig == 1:
            entry = O[i+1] + SPR[i+1]
            sl = entry - dist
        else:
            entry = O[i+1]
            sl = entry + dist
        pos = {'dir': sig, 's': strat, 'entry': entry, 'sl': sl, 'r0': dist, 'trk': trk, 'mb': mb, 'bars': 0, 'be': False}

    return trades

split_h1 = 1250 + int((len(h1) - 1250) * 0.60)
print(f"H1 Split 60/40: IS={h1['time'].iloc[1250]}..{h1['time'].iloc[split_h1]} | OOS={h1['time'].iloc[split_h1]}..{h1['time'].iloc[-1]}")

for mode in ["BOTH", "BUY_ONLY", "SELL_D1_BEAR"]:
    tr_is = run_h1_core(h1, 1250, split_h1, dir_mode=mode, spr_mult=1.0)
    tr_oos = run_h1_core(h1, split_h1, len(h1), dir_mode=mode, spr_mult=1.0)
    tr_oos15 = run_h1_core(h1, split_h1, len(h1), dir_mode=mode, spr_mult=1.5)
    print(fmt(summarize(tr_is, f"H1 {mode} IS 1.0x")))
    print(fmt(summarize(tr_oos, f"H1 {mode} OOS 1.0x")))
    print(fmt(summarize(tr_oos15, f"H1 {mode} OOS 1.5x")))
    # Also breakdown by direction in BOTH
    if mode == "BOTH":
        tr_all = tr_is + tr_oos
        print("   -> Breakdown ALL:", fmt(summarize([t for t in tr_all if t['dir']==1], "H1 BUY only in BOTH")))
        print("   -> Breakdown ALL:", fmt(summarize([t for t in tr_all if t['dir']==-1], "H1 SELL only in BOTH")))

# Test H1 trailing variations for best mode
print("\n--- H1 Trail & Strategy Subset Sweep (BUY_ONLY vs SELL_D1_BEAR) ---")
for mode in ["BUY_ONLY", "SELL_D1_BEAR"]:
    for s4_tr, s6_tr in [(4.0, 4.0), (5.0, 5.0), (6.0, 5.0)]:
        tr_is = run_h1_core(h1, 1250, split_h1, dir_mode=mode, s4_tr=s4_tr, s6_tr=s6_tr)
        tr_oos = run_h1_core(h1, split_h1, len(h1), dir_mode=mode, s4_tr=s4_tr, s6_tr=s6_tr)
        tr_oos15 = run_h1_core(h1, split_h1, len(h1), dir_mode=mode, s4_tr=s4_tr, s6_tr=s6_tr, spr_mult=1.5)
        st_i = summarize(tr_is); st_o = summarize(tr_oos); st_s = summarize(tr_oos15)
        print(f"H1 {mode:12s} TR({s4_tr:.0f}/{s6_tr:.0f}) | IS: n={st_i['n']:3d} PF={st_i['pf']:.2f} {st_i['netR']:+6.1f}R DD={st_i['maxDD']:4.1f}R >=4R:{st_i['g4']:2d} | OOS1.0x: n={st_o['n']:3d} PF={st_o['pf']:.2f} {st_o['netR']:+6.1f}R DD={st_o['maxDD']:4.1f}R >=4R:{st_o['g4']:2d} | OOS1.5x: PF={st_s['pf']:.2f} {st_s['netR']:+6.1f}R")

# ==============================================================================
# PART 2: M15 INTRADAY RUNNER (S8) on 50,000 M15 bars (60/40 IS/OOS)
# ==============================================================================
print("\n================ PART 2: M15 S8 RUNNER ================")
# Build H1 indicators resampled from M15 (strictly closed H1 bars!)
m15_idx = m15.set_index('time')
h1_r = m15_idx.resample('1h').agg({'open':'first','high':'max','low':'min','close':'last'}).dropna()
h1_r['tr'] = calc_tr(h1_r)
h1_r['atr14'] = sma(h1_r['tr'].values, 14)
h1_r['ema20'] = ema(h1_r['close'].values, 20)
h1_r['ema50'] = ema(h1_r['close'].values, 50)
h1_r['sma20'] = sma(h1_r['close'].values, 20)
# Shift H1 by 1 bar so at any M15 bar inside hour H, we only see the CLOSED H1 bar of hour H-1
h1_closed = h1_r[['close','atr14','ema20','ema50','sma20']].shift(1)
h1_closed.columns = ['h1_close','h1_atr14','h1_ema20','h1_ema50','h1_sma20']

# Map closed H1 bar to each M15 bar via floor('1h')
m15['h1_ts'] = m15['time'].dt.floor('1h')
m15 = m15.merge(h1_closed, left_on='h1_ts', right_index=True, how='left')
m15['tr_m15'] = calc_tr(m15)
m15['atr14_m15'] = sma(m15['tr_m15'].values, 14)
m15['ema20_m15'] = ema(m15['close'].values, 20)
m15['hi32'] = pd.Series(m15['high'].values).shift(1).rolling(32).max().values
m15['lo32'] = pd.Series(m15['low'].values).shift(1).rolling(32).min().values

def run_s8(df, start_i, end_i, spr_mult=1.0,
           dir_mode="BOTH", align_h1_ema=True,
           sl_atr=2.0, be_r=1.0, be_lock=0.10,
           trail_start_r=1.5, trail_atr=2.5,
           max_hold_h=72, climax_atr=2.5, max_ext=0.65, max_dist_sma=2.5,
           stag_h=6, stag_min_r=0.5, max_per_day=4,
           hour_allow=None):
    O = df['open'].values; H = df['high'].values; L = df['low'].values; C = df['close'].values
    SPR = df['spr_px'].values * spr_mult
    H1_C = df['h1_close'].values; H1_ATR = df['h1_atr14'].values
    H1_E20 = df['h1_ema20'].values; H1_E50 = df['h1_ema50'].values; H1_S20 = df['h1_sma20'].values
    M15_ATR = df['atr14_m15'].values; M15_E20 = df['ema20_m15'].values
    HI32 = df['hi32'].values; LO32 = df['lo32'].values
    HRS = df['time'].dt.hour.values
    DAYS = df['time'].dt.floor('D').values

    trades = []
    pos = None
    day_key = None; day_cnt = 0
    max_hold_bars = max_hold_h * 4
    stag_bars = stag_h * 4

    for i in range(max(start_i, 300), end_i - 1):
        if DAYS[i] != day_key:
            day_key = DAYS[i]; day_cnt = 0

        # Manage open S8 position
        if pos is not None:
            pos['bars'] += 1
            d = pos['dir']; r0 = pos['r0']; atrh = H1_ATR[i]
            closed = False
            if d == 1:
                if L[i] <= pos['sl']:
                    trades.append({'r': (pos['sl'] - pos['entry']) / r0, 'dir': d})
                    pos = None; closed = True
                else:
                    if be_r > 0 and not pos['be'] and (H[i] - pos['entry']) >= be_r * r0:
                        ns = pos['entry'] + be_lock * r0
                        if ns > pos['sl']: pos['sl'] = ns
                        pos['be'] = True
                    # M15 close trailing runner
                    cur_r = (C[i] - pos['entry']) / r0
                    if trail_start_r > 0 and trail_atr > 0 and cur_r >= trail_start_r and not np.isnan(atrh) and atrh > 0:
                        ns = C[i] - trail_atr * atrh
                        if ns > pos['sl']: pos['sl'] = ns
                    # Stagnation + H1&M15 structure against
                    if stag_h > 0 and pos['bars'] >= stag_bars and cur_r < stag_min_r:
                        if C[i] < M15_E20[i] and H1_C[i] < H1_E20[i]:
                            trades.append({'r': cur_r, 'dir': d})
                            pos = None; closed = True
                    if not closed and pos['bars'] >= max_hold_bars:
                        trades.append({'r': (C[i] - pos['entry']) / r0, 'dir': d})
                        pos = None; closed = True
            else:
                if H[i] + SPR[i] >= pos['sl']:
                    trades.append({'r': (pos['entry'] - pos['sl']) / r0, 'dir': d})
                    pos = None; closed = True
                else:
                    if be_r > 0 and not pos['be'] and (pos['entry'] - (L[i] + SPR[i])) >= be_r * r0:
                        ns = pos['entry'] - be_lock * r0
                        if ns < pos['sl']: pos['sl'] = ns
                        pos['be'] = True
                    cur_r = (pos['entry'] - (C[i] + SPR[i])) / r0
                    if trail_start_r > 0 and trail_atr > 0 and cur_r >= trail_start_r and not np.isnan(atrh) and atrh > 0:
                        ns = C[i] + SPR[i] + trail_atr * atrh
                        if ns < pos['sl']: pos['sl'] = ns
                    if stag_h > 0 and pos['bars'] >= stag_bars and cur_r < stag_min_r:
                        if C[i] > M15_E20[i] and H1_C[i] > H1_E20[i]:
                            trades.append({'r': cur_r, 'dir': d})
                            pos = None; closed = True
                    if not closed and pos['bars'] >= max_hold_bars:
                        trades.append({'r': (pos['entry'] - (C[i] + SPR[i])) / r0, 'dir': d})
                        pos = None; closed = True

        if pos is not None:
            continue
        if day_cnt >= max_per_day:
            continue
        if hour_allow is not None and HRS[i+1] not in hour_allow:
            continue

        atrh = H1_ATR[i]; atrm = M15_ATR[i]
        if np.isnan(atrh) or atrh <= 0 or np.isnan(atrm) or atrm <= 0 or np.isnan(HI32[i]):
            continue

        c = C[i]
        sig = 1 if c > HI32[i] else (-1 if c < LO32[i] else 0)
        if sig == 0:
            continue
        if dir_mode == "BUY_ONLY" and sig < 0:
            continue

        # Climax filter
        if climax_atr > 0 and (H[i] - L[i]) > climax_atr * atrm:
            continue
        # H1 EMA alignment
        if align_h1_ema:
            if sig == 1 and not (H1_E20[i] > H1_E50[i]): continue
            if sig == -1 and not (H1_E20[i] < H1_E50[i]): continue
        # Anti-tarde extension & dist SMA20 H1
        brk = HI32[i] if sig == 1 else LO32[i]
        ext_atr = abs(c - brk) / atrh
        if max_ext > 0 and ext_atr > max_ext:
            continue
        dist_sma = abs(c - H1_S20[i]) / atrh
        if max_dist_sma > 0 and dist_sma > max_dist_sma:
            continue

        dist = sl_atr * atrh
        if sig == 1:
            entry = O[i+1] + SPR[i+1]
            sl = entry - dist
        else:
            entry = O[i+1]
            sl = entry + dist
        pos = {'dir': sig, 'entry': entry, 'sl': sl, 'r0': dist, 'bars': 0, 'be': False}
        day_cnt += 1

    return trades

split_m15 = 300 + int((len(m15) - 300) * 0.60)
print(f"M15 Split 60/40: IS={m15['time'].iloc[300]}..{m15['time'].iloc[split_m15]} | OOS={m15['time'].iloc[split_m15]}..{m15['time'].iloc[-1]}")

# Server hours to test:
# Note: XM server is UTC+2/UTC+3. Let's test 24h vs London+NY windows
sessions = {
    "24H": None,
    "SRV_08_22": set(range(8, 23)),
    "SRV_09_22": set(range(9, 23)),
    "SRV_10_22": set(range(10, 23)),
    "SRV_13_22": set(range(13, 23)),
    "NO_ASIA_01_07": set(range(0, 24)) - set(range(1, 8)),
}

for sname, hrs in sessions.items():
    tr_i = run_s8(m15, 300, split_m15, hour_allow=hrs)
    tr_o = run_s8(m15, split_m15, len(m15), hour_allow=hrs)
    tr_s = run_s8(m15, split_m15, len(m15), hour_allow=hrs, spr_mult=1.5)
    si, so, ss = summarize(tr_i), summarize(tr_o), summarize(tr_s)
    print(f"S8 {sname:14s} | IS: n={si['n']:3d} PF={si['pf']:.2f} {si['netR']:+6.1f}R DD={si['maxDD']:4.1f}R >=3R:{si['g3']:2d} | OOS1.0x: n={so['n']:3d} PF={so['pf']:.2f} {so['netR']:+6.1f}R DD={so['maxDD']:4.1f}R >=3R:{so['g3']:2d} | OOS1.5x: PF={ss['pf']:.2f} {ss['netR']:+6.1f}R")

print("\n--- S8 Trailing & Direction Sweep ---")
for sname in ["24H", "SRV_09_22", "SRV_10_22", "NO_ASIA_01_07"]:
    hrs = sessions[sname]
    for dm in ["BOTH", "BUY_ONLY"]:
        for t_start, t_atr in [(1.5, 2.0), (1.5, 2.5), (1.5, 3.0), (2.0, 2.5)]:
            tr_i = run_s8(m15, 300, split_m15, hour_allow=hrs, dir_mode=dm, trail_start_r=t_start, trail_atr=t_atr)
            tr_o = run_s8(m15, split_m15, len(m15), hour_allow=hrs, dir_mode=dm, trail_start_r=t_start, trail_atr=t_atr)
            tr_s = run_s8(m15, split_m15, len(m15), hour_allow=hrs, dir_mode=dm, trail_start_r=t_start, trail_atr=t_atr, spr_mult=1.5)
            si, so, ss = summarize(tr_i), summarize(tr_o), summarize(tr_s)
            if si['pf'] >= 1.05 and so['pf'] >= 1.05:
                print(f"S8 {sname:13s} {dm:8s} T({t_start:.1f}/{t_atr:.1f}) | IS: n={si['n']:3d} PF={si['pf']:.2f} {si['netR']:+6.1f}R DD={si['maxDD']:4.1f}R >=3R:{si['g3']:2d} >=4R:{si['g4']:2d} | OOS1.0x: n={so['n']:3d} PF={so['pf']:.2f} {so['netR']:+6.1f}R DD={so['maxDD']:4.1f}R >=3R:{so['g3']:2d} >=4R:{so['g4']:2d} | OOS1.5x: PF={ss['pf']:.2f} {ss['netR']:+6.1f}R")
