import os, re, json
from collections import Counter
import pandas as pd

REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
MT5 = r"C:\Users\Shaken\AppData\Roaming\MetaQuotes\Terminal\BB16F565FAAA6B23A20C26C49416FF05"

print("=== 1. .ENV (GOLD / STRATEGY SETTINGS ONLY) ===")
env_path = os.path.join(REPO, ".env")
if os.path.exists(env_path):
    for line in open(env_path, encoding="utf-8", errors="replace"):
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s: continue
        k = s.split("=", 1)[0].strip().upper()
        if any(sec in k for sec in ["TOKEN", "KEY", "PASS", "SECRET", "LOGIN", "SERVER", "CHAT", "WEBHOOK", "TELEGRAM", "API", "URL", "CRED"]):
            continue
        if any(w in k for w in ["GOLD", "DON", "AGIL", "MOM", "SIMBOL", "RIESGO", "SPREAD", "MODO", "GRUPO", "MAX_", "HORA", "SESION", "CONSENSO", "F2", "PA", "LH"]):
            print(" ", s)

print("\n=== 2. GOLD_H1_MULTI.CSV & UNIVERSO/GOLD.CSV STATS ===")
df = pd.read_csv(os.path.join(REPO, "data", "gold_h1_multi.csv"))
df["time"] = pd.to_datetime(df["time"])
diffs = df["time"].diff().dropna()
print(f"gold_h1_multi: {len(df)} rows, {df['time'].min()} -> {df['time'].max()}")
print("  median bar diff:", diffs.median(), "| spread pts min/med/p90/max:", df["spread"].min(), df["spread"].median(), df["spread"].quantile(0.9), df["spread"].max())
df["year"] = df["time"].dt.year
for y, g in df.groupby("year"):
    ret = (g["close"].iloc[-1] / g["open"].iloc[0] - 1) * 100
    print(f"  {y}: bars={len(g):4d}, open={g['open'].iloc[0]:7.2f}, close={g['close'].iloc[-1]:7.2f}, ret={ret:+6.1f}%, med_spread={g['spread'].median():.0f}pts")

dfu = pd.read_csv(os.path.join(REPO, "data", "universo", "GOLD.csv"))
dfu["time"] = pd.to_datetime(dfu["time"], unit="s")
print(f"universo/GOLD.csv: {len(dfu)} rows, {dfu['time'].min()} -> {dfu['time'].max()}, med_diff={dfu['time'].diff().dropna().median()}")

dfm = pd.read_csv(os.path.join(REPO, "data", "gold_m15.csv"))
dfm["time"] = pd.to_datetime(dfm["time"])
print(f"gold_m15.csv: {len(dfm)} rows, {dfm['time'].min()} -> {dfm['time'].max()}, med_diff={dfm['time'].diff().dropna().median()}, med_spread={dfm['spread'].median():.0f}pts")

print("\n=== 3. GOLD_NEXUS.MQ5 AUDIT ===")
gn_path = os.path.join(MT5, "MQL5", "Experts", "GOLD_NEXUS", "GOLD_NEXUS.mq5")
gn_txt = open(gn_path, encoding="utf-8", errors="replace").read()
print("GOLD_NEXUS.mq5 length:", len(gn_txt), "lines:", gn_txt.count("\n"))
for pat in [r'#propertys+version.*', r'strings+VERSION.*', r'inputs+.*']:
    matches = re.findall(pat, gn_txt)
    if pat.startswith("input"):
        print(f"Total inputs: {len(matches)}")
        for m in matches[:80]:
            if any(k in m.lower() for k in ["magic", "risk", "lot", "sl", "tp", "be", "trail", "score", "sess", "hour", "hora", "spread", "atr", "dir", "buy", "sell", "short", "long", "trend", "h4", "h1", "m15", "max", "anti", "hedge", "lock", "asia", "lond", "ny", "dist"]):
                print(" ", m.strip()[:120])
    else:
        for m in matches[:5]:
            print(" ", m.strip())

print("\n=== 4. GOLD_NEXUS LOGS TRADES & BLOCKS (Dec 17-26) ===")
log_dir = os.path.join(MT5, "MQL5", "Logs")
bloq = Counter()
trades = []
for fn in sorted(os.listdir(log_dir)):
    if fn >= "20261217.log" and fn.endswith(".log"):
        fp = os.path.join(log_dir, fn)
        txt = open(fp, encoding="utf-16-le", errors="replace").read()
        for l in txt.splitlines():
            if "GOLD_NEXUS" not in l: continue
            m = re.search(r"\[BLOQ\]\s+([A-Z0-9_]+)", l)
            if m:
                bloq[m.group(1)] += 1
            if any(k in l for k in ["[ABRE]", "[CIERRA]", "[BE]", "[TRAIL]", "[PARCIAL]", "[SL]", "[TP]", "CLOSED", "ORDEN", "DEAL"]):
                if len(trades) < 60:
                    trades.append(f"[{fn[:8]}] {l.split('GOLD_NEXUS')[-1].strip()[:150]}")
print("GOLD_NEXUS [BLOQ] counts (Dec 17-26):")
for k, v in bloq.most_common(25):
    print(f"  {k:22s}: {v}")
print(f"GOLD_NEXUS trade/mgmt events ({len(trades)} shown):")
for t in trades[:35]:
    print(" ", t)
