"""Selección SOLO con IS; el OOS se mira una vez, al final. Para aprobar: funcionar en >=2 instrumentos."""
import json, sys, collections
sys.stdout.reconfigure(encoding="utf-8")
R = json.load(open("research/busqueda/resultados.json", encoding="utf-8"))
MIN_N = 100

# --- 1) por familia+SL/TP, ¿en cuántos instrumentos funciona EN IS? ---
agr = collections.defaultdict(list)
for x in R:
    agr[(x["fam"], x["sl"], x["tp"])].append(x)

cand = []
for k, xs in agr.items():
    ok = [x for x in xs if x["IS"]["n"] >= MIN_N and x["IS"]["pf"] > 1.0 and x["IS"]["t"] > 1.0]
    if len(ok) >= 2:
        cand.append((k, len(ok), sum(x["IS"]["pf"] for x in xs) / len(xs),
                     sum(x["IS"]["t"] for x in xs) / len(xs), xs))
cand.sort(key=lambda c: (-c[1], -c[3]))

print(f"=== DENTRO DE MUESTRA (65 % más antiguo) · {len(agr)} configuraciones probadas ===")
print(f"configuraciones que funcionan en >=2 instrumentos (n>={MIN_N}, PF>1, t>1): {len(cand)}\n")
if not cand:
    print("NINGUNA. Ni una sola de las 132 configuraciones supera el listón en dos instrumentos a la vez.\n")
print(f"{'familia':13} {'SL':>4} {'TP':>4} {'inst':>5} | " + " ".join(f"{s:>22}" for s in ("GOLD","US100Cash","EURUSD")))
for (fam, sl, tp), n_ok, pf_m, t_m, xs in cand[:12]:
    por = {x["sym"]: x for x in xs}
    cel = []
    for s in ("GOLD", "US100Cash", "EURUSD"):
        x = por.get(s)
        cel.append(f"PF{x['IS']['pf']:>5.2f} t{x['IS']['t']:>+5.2f} n{x['IS']['n']:>4}" if x else " " * 22)
    print(f"{fam:13} {sl:>4} {tp:>4} {n_ok:>5} | " + " ".join(cel))

print(f"\n=== FUERA DE MUESTRA (35 % final) · solo para los candidatos de arriba ===")
print(f"{'familia':13} {'SL':>4} {'TP':>4} | " + " ".join(f"{s:>22}" for s in ("GOLD","US100Cash","EURUSD")) + "  veredicto")
sobreviven = []
for (fam, sl, tp), n_ok, pf_m, t_m, xs in cand[:12]:
    por = {x["sym"]: x for x in xs}
    cel = []; buenos = 0
    for s in ("GOLD", "US100Cash", "EURUSD"):
        x = por.get(s)
        o = x["OOS"]
        if o["n"] >= 30 and o["pf"] > 1.0 and o["r"] > 0:
            buenos += 1
        cel.append(f"PF{o['pf']:>5.2f} t{o['t']:>+5.2f} n{o['n']:>4}")
    v = "SOBREVIVE" if buenos >= 2 else ("parcial" if buenos == 1 else "se cae")
    if buenos >= 2:
        sobreviven.append(((fam, sl, tp), por))
    print(f"{fam:13} {sl:>4} {tp:>4} | " + " ".join(cel) + f"  {v}")

print(f"\n>>> configuraciones que sobreviven al fuera de muestra: {len(sobreviven)}")
for (fam, sl, tp), por in sobreviven:
    print(f"\n--- {fam}  SL {sl} ATR  TP {tp} R ---")
    for s, x in por.items():
        i, o = x["IS"], x["OOS"]
        print(f"   {s:10} IS  n{i['n']:>5} PF {i['pf']:>5.2f} acierto {i['win']:>4.1f}% R {i['r']:>+6.3f} "
              f"total {i['total']:>+7.1f} caída {i['dd']:>5.1f} t {i['t']:>+5.2f}")
        print(f"   {'':10} OOS n{o['n']:>5} PF {o['pf']:>5.2f} acierto {o['win']:>4.1f}% R {o['r']:>+6.3f} "
              f"total {o['total']:>+7.1f} caída {o['dd']:>5.1f} t {o['t']:>+5.2f}")

# --- panorama: cuántas configuraciones son positivas por puro azar ---
pos_is = sum(1 for x in R if x["IS"]["n"] >= MIN_N and x["IS"]["r"] > 0)
pos_oos = sum(1 for x in R if x["OOS"]["n"] >= 30 and x["OOS"]["r"] > 0)
tot_is = sum(1 for x in R if x["IS"]["n"] >= MIN_N)
tot_oos = sum(1 for x in R if x["OOS"]["n"] >= 30)
print(f"\n=== panorama ===")
print(f"backtests con muestra suficiente: IS {tot_is}/396 · OOS {tot_oos}/396")
print(f"con expectativa positiva: IS {pos_is}/{tot_is} ({100*pos_is/max(1,tot_is):.0f}%) · "
      f"OOS {pos_oos}/{tot_oos} ({100*pos_oos/max(1,tot_oos):.0f}%)")
