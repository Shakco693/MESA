import os, json, glob, csv, re
from collections import Counter

REPO = r"C:\Users\Shaken\Documents\mesa_trading_btc"
MT5 = r"C:\Users\Shaken\AppData\Roaming\MetaQuotes\Terminal\BB16F565FAAA6B23A20C26C49416FF05"

print("=== 1. GOLD DATASETS ===")
for rel in ["data/universo/GOLD.csv", "data/gold_h1_multi.csv", "data/gold_m15.csv"]:
    p = os.path.join(REPO, rel)
    if not os.path.exists(p):
        print(rel, "MISSING")
        continue
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        header = f.readline().strip()
        first = f.readline().strip()
        lines = 1
        last = first
        for line in f:
            if line.strip():
                lines += 1
                last = line.strip()
    print(f"{rel}: rows={lines} | cols={header}")
    print(f"  first: {first}")
    print(f"  last : {last}")

print("\n=== 2. CRIPTO_LAB FILES ===")
cl = os.path.join(REPO, "research", "cripto_lab")
if os.path.exists(cl):
    for fn in sorted(os.listdir(cl)):
        fp = os.path.join(cl, fn)
        print(f"  {fn} ({os.path.getsize(fp)} bytes)")

print("\n=== 3. MESA PY FILES ===")
for fn in sorted(os.listdir(os.path.join(REPO, "mesa"))):
    if fn.endswith(".py"):
        print(" ", fn)

print("\n=== 4. OPERACIONES CERRADAS (GOLD) ===")
op_path = os.path.join(REPO, "data", "operaciones_cerradas.jsonl")
if os.path.exists(op_path):
    ops = [json.loads(l) for l in open(op_path, encoding="utf-8") if l.strip()]
    print(f"Total closed ops: {len(ops)}")
    gold_ops = [o for o in ops if "GOLD" in str(o.get("simbolo", o.get("symbol", ""))).upper()]
    print(f"GOLD closed ops: {len(gold_ops)}")
    for o in gold_ops[-20:]:
        print(" ", json.dumps(o, ensure_ascii=False))

print("\n=== 5. DECISIONES.CSV (GOLD recent) ===")
dec_path = os.path.join(REPO, "data", "decisiones.csv")
if os.path.exists(dec_path):
    with open(dec_path, encoding="utf-8", errors="replace") as f:
        r = csv.DictReader(f)
        print("Cols:", r.fieldnames)
        gold_rows = []
        for row in r:
            sym = (row.get("simbolo") or row.get("symbol") or "").upper()
            if sym == "GOLD":
                gold_rows.append(row)
    print(f"Total GOLD decision rows: {len(gold_rows)}")
    recent = gold_rows[-5000:]
    if recent:
        ts_col = [c for c in recent[0].keys() if "fecha" in c.lower() or "time" in c.lower() or "ts" in c.lower()][0]
        print(f"Recent 5000 GOLD rows range: {recent[0].get(ts_col)} -> {recent[-1].get(ts_col)}")
        for cname in ["accion", "decision", "estrategia", "motivo", "razon", "bloqueo", "estado"]:
            if cname in recent[0]:
                print(f"  {cname}:", Counter(x.get(cname) for x in recent).most_common(12))
        sp_cols = [c for c in recent[0].keys() if "spread" in c.lower()]
        for sc in sp_cols:
            sps = []
            for x in recent:
                try:
                    v = float(x.get(sc, ""))
                    if v > 0: sps.append(v)
                except: pass
            if sps:
                sps.sort()
                print(f"  Spread ({sc}): n={len(sps)} min={sps[0]:.3f} p25={sps[len(sps)//4]:.3f} med={sps[len(sps)//2]:.3f} p75={sps[3*len(sps)//4]:.3f} p95={sps[int(len(sps)*0.95)]:.3f} max={sps[-1]:.3f}")

print("\n=== 6. GRAFICO_GOLD.JSON ===")
gg = os.path.join(REPO, "data", "grafico_GOLD.json")
if os.path.exists(gg):
    d = json.load(open(gg, encoding="utf-8"))
    print("Keys:", list(d.keys()))
    for k in ["precio", "bid", "ask", "spread", "spread_max", "estrategias", "tendencias", "plan"]:
        if k in d:
            print(f"  {k}:", json.dumps(d[k], ensure_ascii=False)[:300])

print("\n=== 7. GOLD_NEXUS LOGS (Dec 21-26) ===")
log_dir = os.path.join(MT5, "MQL5", "Logs")
gn_events = Counter()
gn_samples = []
for fn in sorted(os.listdir(log_dir)):
    if fn >= "20261221.log" and fn.endswith(".log"):
        fp = os.path.join(log_dir, fn)
        try:
            txt = open(fp, encoding="utf-16-le", errors="replace").read()
        except:
            txt = open(fp, encoding="utf-8", errors="replace").read()
        gn_lines = [l for l in txt.splitlines() if "GOLD_NEXUS" in l]
        print(f"  {fn}: {len(gn_lines)} GOLD_NEXUS lines")
        for l in gn_lines:
            if any(k in l for k in ["OPEN", "BUY", "SELL", "CLOSE", "SL", "TP", "BE", "TRAIL", "BLOCK", "BLOQ", "SKIP", "REJECT", "ERROR", "V4.", "INIT", "SIGNAL", "ENTRADA", "SALIDA"]):
                # normalize timestamp and numbers for grouping
                body = l.split("GOLD_NEXUS")[-1][:90]
                gn_events[re.sub(r"[0-9]+\.?[0-9]*", "#", body)] += 1
                if len(gn_samples) < 40 and any(k in l for k in ["OPEN", "CLOSE", "BUY", "SELL", "BLOCK", "BLOQ", "ENTRADA", "SALIDA", "V4.", "INIT"]):
                    gn_samples.append(f"[{fn}] {l[:180]}")
print("Top GOLD_NEXUS event patterns:")
for k, v in gn_events.most_common(25):
    print(f"  {v:5d} | {k}")
print("Sample lines:")
for s in gn_samples[:25]:
    print(" ", s)
