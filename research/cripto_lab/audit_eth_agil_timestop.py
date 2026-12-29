
import numpy as np
import pandas as pd
from mesa import estrategia_agil as agil

df = pd.read_csv("research/cripto_lab/ethusd_m15_binance_xmspread.csv")
df["time"] = pd.to_datetime(df["time"])
df = df.sort_values("time").drop_duplicates("time").set_index("time")
# spread column is in points (e.g. 300 = $3.00 for ETHUSD with 2 digits)
df["spread_usd"] = df["spread"].astype(float) / 100.0

h1 = df.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
h4 = df.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()

# Precompute H1 and H4 trend (EMA20 vs EMA50) and ATR14 H1
h1_ema20 = h1["close"].ewm(span=20, adjust=False).mean()
h1_ema50 = h1["close"].ewm(span=50, adjust=False).mean()
h1_tr = pd.concat([
    h1["high"] - h1["low"],
    (h1["high"] - h1["close"].shift(1)).abs(),
    (h1["low"] - h1["close"].shift(1)).abs(),
], axis=1).max(axis=1)
h1["atr14"] = h1_tr.ewm(alpha=1/14, adjust=False).mean()
h1["tend"] = np.where(h1_ema20 > h1_ema50, 1, np.where(h1_ema20 < h1_ema50, -1, 0))

h4_ema20 = h4["close"].ewm(span=20, adjust=False).mean()
h4_ema50 = h4["close"].ewm(span=50, adjust=False).mean()
h4["tend"] = np.where(h4_ema20 > h4_ema50, 1, np.where(h4_ema20 < h4_ema50, -1, 0))

# M15 indicators for PULLBACK_M15 (and RUPTURA_M15) aligned with H1 & H4
m15_ema20 = df["close"].ewm(span=20, adjust=False).mean()
m15_ema50 = df["close"].ewm(span=50, adjust=False).mean()
m15_tr = pd.concat([
    df["high"] - df["low"],
    (df["high"] - df["close"].shift(1)).abs(),
    (df["low"] - df["close"].shift(1)).abs(),
], axis=1).max(axis=1)
m15_atr = m15_tr.ewm(alpha=1/14, adjust=False).mean()

# Map closed H1 and H4 bar onto each M15 bar (shift by 1 bar to avoid lookahead)
h1_shift = h1[["atr14", "tend"]].shift(1)
h4_shift = h4[["tend"]].shift(1).rename(columns={"tend": "tend_h4"})
m = df.copy()
m["ema20"] = m15_ema20
m["ema50"] = m15_ema50
m["atr15"] = m15_atr
m = m.join(h1_shift, how="left").ffill()
m = m.join(h4_shift, how="left").ffill()
m = m.dropna().iloc[200:]

# Detect PULLBACK_M15 signals (exact logic from estrategia_agil.py: touch EMA20 and close in direction of H1/H4 trend)
o = m["open"].values
h = m["high"].values
l = m["low"].values
c = m["close"].values
e20 = m["ema20"].values
e50 = m["ema50"].values
atr15 = m["atr15"].values
atr_h1 = m["atr14"].values
th1 = m["tend"].values
th4 = m["tend_h4"].values
spr = m["spread_usd"].values
times = m.index.values

signals = []
n = len(m)
for i in range(5, n - 1):
    if th1[i] == 0 or th1[i] != th4[i]:
        continue
    lado = int(th1[i])
    # Pullback to EMA20 M15: candle touches/crosses EMA20 and closes cleanly in trend direction
    body = abs(c[i] - o[i])
    rng = max(h[i] - l[i], 1e-9)
    if lado == 1:
        if e20[i] > e50[i] and l[i] <= e20[i] + 0.15 * atr15[i] and c[i] > e20[i] and c[i] > o[i] and body >= 0.35 * rng:
            signals.append((i, 1))
    else:
        if e20[i] < e50[i] and h[i] >= e20[i] - 0.15 * atr15[i] and c[i] < e20[i] and c[i] < o[i] and body >= 0.35 * rng:
            signals.append((i, -1))

split_idx = int(n * 0.60)
print(f"Total M15 bars: {n} | Split IS/OOS at idx {split_idx} ({pd.Timestamp(times[split_idx])}) | Raw PB signals: {len(signals)}")

def sim(spread_mult=1.0, timestop_bars=0, timestop_min_r=0.40, be_r=2.0, trail_atr_h1=5.0, sl_atr_h1=1.50, tp_r=12.0):
    trades_is, trades_oos = [], []
    next_free = 0
    for idx, lado in signals:
        if idx < next_free:
            continue
        ent_idx = idx + 1
        if ent_idx >= n:
            break
        sp = spr[ent_idx] * spread_mult
        entry = o[ent_idx] + (sp * 0.5 if lado == 1 else -sp * 0.5)
        ah1 = atr_h1[idx]
        dist_sl = max(sl_atr_h1 * ah1, 4.0 * sp)
        sl = entry - lado * dist_sl
        tp = entry + lado * tp_r * dist_sl
        max_px = entry
        max_r = 0.0
        exit_r = None
        exit_j = ent_idx
        for j in range(ent_idx, min(ent_idx + 960, n)): # up to 10 days
            # Check SL/TP intrabar (conservative: SL first)
            if lado == 1:
                if l[j] - sp * 0.5 <= sl:
                    exit_r = (sl - entry) / dist_sl
                    exit_j = j
                    break
                if h[j] - sp * 0.5 >= tp:
                    exit_r = tp_r
                    exit_j = j
                    break
                cur_fav = h[j] - sp * 0.5
                if cur_fav > max_px:
                    max_px = cur_fav
                cur_r = (c[j] - sp * 0.5 - entry) / dist_sl
            else:
                if h[j] + sp * 0.5 >= sl:
                    exit_r = (entry - sl) / dist_sl
                    exit_j = j
                    break
                if l[j] + sp * 0.5 <= tp:
                    exit_r = tp_r
                    exit_j = j
                    break
                cur_fav = l[j] + sp * 0.5
                if cur_fav < max_px:
                    max_px = cur_fav
                cur_r = (entry - (c[j] + sp * 0.5)) / dist_sl
            max_r = max(max_r, (max_px - entry) * lado / dist_sl)
            bars_held = j - ent_idx + 1
            # Time-stop check
            if timestop_bars > 0 and bars_held >= timestop_bars and cur_r < timestop_min_r and cur_r < be_r:
                exit_r = cur_r
                exit_j = j
                break
            # BE + trailing H1
            if max_r >= be_r:
                be_sl = entry + lado * 0.15 * dist_sl
                if (lado == 1 and be_sl > sl) or (lado == -1 and be_sl < sl):
                    sl = be_sl
            if trail_atr_h1 > 0:
                tr_sl = max_px - lado * trail_atr_h1 * ah1
                if (lado == 1 and tr_sl > sl and tr_sl < c[j] - sp * 0.5) or (lado == -1 and tr_sl < sl and tr_sl > c[j] + sp * 0.5):
                    sl = tr_sl
        if exit_r is None:
            j = min(ent_idx + 959, n - 1)
            exit_r = ((c[j] - sp * 0.5 - entry) if lado == 1 else (entry - (c[j] + sp * 0.5))) / dist_sl
            exit_j = j
        next_free = exit_j + 1
        if ent_idx < split_idx:
            trades_is.append(exit_r)
        else:
            trades_oos.append(exit_r)
    def stats(arr):
        if not arr: return (0, 0, 0, 0, 0, 0)
        a = np.array(arr)
        w = a[a > 0].sum()
        ls = abs(a[a < 0].sum())
        pf = w / ls if ls > 0 else 99.0
        eq = np.cumsum(a)
        dd = float(np.max(np.maximum.accumulate(np.insert(eq, 0, 0.0)) - np.insert(eq, 0, 0.0)))
        gol = int((a >= 3.0).sum())
        wr = float((a > 0).mean() * 100)
        return (len(a), pf, float(a.sum()), dd, gol, wr)
    return stats(trades_is), stats(trades_oos)

configs = [
    ("BUG_TS2h (8 bars <0.4R)", dict(timestop_bars=8, timestop_min_r=0.40, be_r=2.0, trail_atr_h1=5.0)),
    ("H1_GOLAZO_BASE (no TS)",  dict(timestop_bars=0, be_r=2.0, trail_atr_h1=5.0)),
    ("H1_GOLAZO_BE1.5_TR5",     dict(timestop_bars=0, be_r=1.5, trail_atr_h1=5.0)),
    ("H1_GOLAZO_BE2.0_TR4",     dict(timestop_bars=0, be_r=2.0, trail_atr_h1=4.0)),
    ("H1_GOLAZO_TS24h (<0.4R)", dict(timestop_bars=96, timestop_min_r=0.40, be_r=2.0, trail_atr_h1=5.0)),
    ("H1_GOLAZO_TS48h (<0.4R)", dict(timestop_bars=192, timestop_min_r=0.40, be_r=2.0, trail_atr_h1=5.0)),
]

for sm in (1.0, 1.5):
    print(f"\n=== SPREAD {sm}x ===")
    print(f"{'Config':<26} | {'IS N':>4} {'PF':>5} {'TotR':>7} {'DD':>5} {'G>=3R':>5} | {'OOS N':>5} {'PF':>5} {'TotR':>7} {'DD':>5} {'G>=3R':>5} {'WR%':>5}")
    for name, kw in configs:
        s_is, s_oos = sim(spread_mult=sm, **kw)
        print(f"{name:<26} | {s_is[0]:4d} {s_is[1]:5.2f} {s_is[2]:+7.1f} {s_is[3]:5.1f} {s_is[4]:5d} | {s_oos[0]:5d} {s_oos[1]:5.2f} {s_oos[2]:+7.1f} {s_oos[3]:5.1f} {s_oos[4]:5d} {s_oos[5]:5.1f}")
