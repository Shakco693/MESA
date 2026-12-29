"""¿Existe una SEGUNDA familia en el lado corto? La imagen especular exacta de DON.

DON solo compra, asi que no gana nada en mercados bajistas: es media cartera parada. Si la ruptura a la baja
funcionara igual, seria la diversificacion de verdad (correlacion negativa con DON por construccion).

Regla espejo: cierre por DEBAJO del minimo de 200 velas Y por debajo de la EMA200. Solo ventas.
Y la misma prueba contra el azar, pero con carteras de VENTAS aleatorias en regimen bajista.
"""
import sys
sys.path.insert(0, "research/montecarlo")
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")
from base import carga, met, BROKER, PUNTO

N_AZAR = 300
rng = np.random.default_rng(31)


def senal_corta(d, n=200):
    return ((d.close < d.low.rolling(n).min().shift()) & (d.close < d.ema200)).to_numpy().astype(int)


def ops_corto(d, lados, sl_atr=1.5, trail=6.0, max_hold=120):
    o, h, l, c = d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy()
    atr, sp = d.atr.to_numpy(), d.spread.to_numpy()
    n = len(d); out = []; i = 1
    while i < n - 1:
        if lados[i-1] <= 0 or atr[i-1] <= 0:
            i += 1; continue
        ent, a0 = o[i], atr[i-1]; rpx = sl_atr * a0
        if rpx <= 0: i += 1; continue
        stop = ent + rpx; suelo = ent; res = None; j = i
        for j in range(i, min(i + max_hold, n)):
            if h[j] >= stop: res = (ent - stop)/rpx; break
            suelo = min(suelo, l[j]); stop = min(stop, suelo + trail*a0)
        if res is None: res = (ent - c[j])/rpx
        out.append(dict(t_ent=d.index[i], t_sal=d.index[j], r=res - sp[i]/rpx))
        i = j + 1
    return pd.DataFrame(out)


print("=== la imagen especular de DON: ruptura bajista de 200 velas, solo ventas ===")
print(f"{'instrumento':10} {'n':>5} {'PF':>6} {'R medio':>9} {'acierto':>8} {'caída':>8} {'t':>7} "
      f"{'azar':>9} {'percentil':>10}")
acc = []
for s, b in BROKER.items():
    d = carga(s)
    lad = senal_corta(d); n_sen = int(lad.sum())
    o = ops_corto(d, lad)
    if len(o) < 20:
        print(f"  {b:10} solo {len(o)} operaciones"); continue
    m = met(list(o.r)); acc.append(o.assign(inst=b))
    pool = np.flatnonzero((d.close < d.ema200).to_numpy())
    az = np.empty(N_AZAR)
    for k in range(N_AZAR):
        x = np.zeros(len(d), dtype=int)
        x[rng.choice(pool, size=min(n_sen, len(pool)), replace=False)] = 1
        oa = ops_corto(d, x); az[k] = oa.r.mean() if len(oa) else 0.0
    print(f"  {b:10} {m['n']:>5} {m['pf']:>6.2f} {m['r']:>+8.3f}R {m['win']:>7.1f}% {m['dd']:>7.1f}R "
          f"{m['t']:>+7.2f} {az.mean():>+8.3f}R {100*(m['r']>az).mean():>9.0f}%")
if acc:
    cart = pd.concat(acc).sort_values("t_ent"); m = met(list(cart.r))
    print(f"  {'CARTERA':10} {m['n']:>5} {m['pf']:>6.2f} {m['r']:>+8.3f}R {m['win']:>7.1f}% {m['dd']:>7.1f}R "
          f"{m['t']:>+7.2f}")
    print(f"\n  veredicto: {'HAY ventaja corta' if m['r']>0 and m['t']>2 else 'NO hay ventaja en el lado corto'}")
