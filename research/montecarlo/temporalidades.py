"""¿La ventaja de DON es de H1 o es de la IDEA? Si la ruptura de 200 velas con regimen alcista
funciona tambien en H4 y D1, no es un parametro afortunado: es un comportamiento del mercado.

Y si funciona, H4 es una SEGUNDA familia: menos operaciones, mas largas, poco solapadas con H1.
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd, sqlite3
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, senal, operaciones, met, BROKER, DB

c = sqlite3.connect("file:"+DB+"?mode=ro", uri=True)
disp = pd.read_sql("select symbol,tf,count(*) n,min(ts) a,max(ts) b from bars group by symbol,tf", c); c.close()
print("=== lo que hay en BRAIN ===")
for s in BROKER:
    r = disp[disp.symbol == s]
    print(f"  {s:8} " + "  ".join(f"{x.tf}:{x.n//1000}k" for x in r.itertuples()))

rng = np.random.default_rng(11)
def dd(r):
    eq = np.cumsum(r); return float((np.maximum.accumulate(np.concatenate([[0.],eq]))[1:]-eq).max())

# el horizonte se escala con la temporalidad: 120 velas H1 = 5 dias; en H4 serian 30
HOLD = {"H1": 120, "H4": 60, "M30": 240}
for tf in ("H4", "M30"):
    print(f"\n=== DON en {tf} (misma regla: Donchian 200 + EMA200, solo compras, SL 1,5 / trail 6 ATR) ===")
    print(f"{'instrumento':10} {'años':>5} {'n':>5} {'PF':>6} {'R medio':>9} {'caída':>8} {'racha':>6} {'t':>7}")
    acc = []
    for s, b in BROKER.items():
        d = carga(s, tf)
        if len(d) < 1000:
            print(f"  {b:10} sin datos suficientes ({len(d)} velas)"); continue
        o = operaciones(d, senal(d), max_hold=HOLD[tf])
        if len(o) < 20:
            print(f"  {b:10} solo {len(o)} operaciones"); continue
        m = met(list(o.r)); acc.append(o.assign(inst=b))
        print(f"  {b:10} {(d.index[-1]-d.index[0]).days/365:>5.1f} {m['n']:>5} {m['pf']:>6.2f} "
              f"{m['r']:>+8.3f}R {m['dd']:>7.1f}R {m['racha']:>6} {m['t']:>+7.2f}")
    if acc:
        cart = pd.concat(acc).sort_values("t_ent")
        desde = max(x.t_ent.min() for x in acc); cart = cart[cart.t_ent >= desde]
        m = met(list(cart.r))
        print(f"  {'CARTERA':10} desde {desde:%Y} · {m['n']} ops · PF {m['pf']:.2f} · "
              f"R {m['r']:+.3f} · caída {m['dd']:.1f}R · t {m['t']:+.2f}")

print("\n=== ¿H4 aporta algo que H1 no tenga ya? Solapamiento temporal ===")
for s, b in BROKER.items():
    o1 = operaciones(carga(s, "H1"), senal(carga(s, "H1")))
    d4 = carga(s, "H4")
    if len(d4) < 1000: continue
    o4 = operaciones(d4, senal(d4), max_hold=60)
    if len(o4) < 20: continue
    # ¿cuántas señales H4 caen dentro de una posición H1 ya abierta?
    iv = list(zip(o1.t_ent, o1.t_sal))
    dentro = sum(any(a <= t <= z for a, z in iv) for t in o4.t_ent)
    print(f"  {b:10} {len(o4):>4} señales H4, {dentro:>4} ({100*dentro/len(o4):>4.0f} %) coinciden con una posición H1 abierta")
