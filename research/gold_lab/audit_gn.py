import os, re
MT5 = r"C:\Users\Shaken\AppData\Roaming\MetaQuotes\Terminal\BB16F565FAAA6B23A20C26C49416FF05"
GN = os.path.join(MT5, "MQL5", "Experts", "GOLD_NEXUS")

# Read GOLD_NEXUS.mq5 header + inputs (search for sinput or input or #define)
txt = open(os.path.join(GN, "GOLD_NEXUS.mq5"), encoding="utf-8", errors="replace").read()
print("=== GOLD_NEXUS.mq5 HEADER & INPUTS ===")
for l in txt.splitlines()[:120]:
    if l.strip():
        print(" ", l[:130])

# Find version/changelog comments for v4.18-v4.20
print("\n=== GOLD_NEXUS v4.18-v4.20 REFERENCES ===")
for i, l in enumerate(txt.splitlines(), 1):
    if any(v in l for v in ["v4.20", "v4.19", "v4.18", "4.20", "V420", "V419"]):
        print(f"  L{i}: {l.strip()[:120]}")

# Check all Dec 22-26 [ABRE] and [CIERRA] or close events in logs
print("\n=== GOLD_NEXUS LOGS DEC 22-26 OPENS/CLOSES/ERRORS ===")
log_dir = os.path.join(MT5, "MQL5", "Logs")
for fn in sorted(os.listdir(log_dir)):
    if fn >= "20261222.log" and fn.endswith(".log"):
        ltxt = open(os.path.join(log_dir, fn), encoding="utf-16-le", errors="replace").read()
        evs = [l for l in ltxt.splitlines() if "GOLD_NEXUS" in l and any(k in l for k in ["[ABRE]", "[CIERRA]", "[CERR", "SL=", "BE ", "TRAIL", "PARCIAL", "V4.20", "Inicializado", "ERROR", "FAIL"])]
        print(f"  {fn}: {len(evs)} key events")
        for e in evs[:15]:
            print("   ", e.split("GOLD_NEXUS")[-1].strip()[:145])
