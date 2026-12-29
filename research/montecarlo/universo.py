"""Ampliar el UNIVERSO, no la estrategia.

Ya esta medido que la diversificacion convierte 108,8 R de caidas individuales en 39,7 R de cartera. Con
mas instrumentos bajo LA MISMA regla ya validada esa matematica mejora sin descubrir nada nuevo, y sin el
riesgo de sobreajuste que tiene inventar una regla.

Nota: el terminal rechaza peticiones de mas de ~20.000 velas con «Invalid params» y devuelve cero, no un
error. Hay que paginar hacia atras o se concluye por error que no hay historia.

Filtro para entrar: >=8 anios, >=100 operaciones, t >= 2,0 y percentil >= 95 contra 300 carteras al azar
en el mismo regimen alcista. Es el mismo liston que pasaron los cuatro que ya operan.
"""
import MetaTrader5 as mt5, datetime as dt, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, "research/montecarlo")
sys.stdout.reconfigure(encoding="utf-8")
from base import met

CAND = ["GER40Cash", "UK100Cash", "JP225Cash", "FRA40Cash", "EU50Cash", "AUS200Cash", "US30Cash",
        "US500Cash", "SILVER", "OILCash", "BRENTCash", "XRPUSD", "LTCUSD", "SOLUSD", "BCHUSD"]
N_AZAR = 300
rng = np.random.default_rng(53)
mt5.initialize()


def velas(n):
    if not mt5.symbol_select(n, True):
        return None
    info = mt5.symbol_info(n)
    trozos, fin = [], dt.datetime.now()
    for _ in range(40):
        r = mt5.copy_rates_from(n, mt5.TIMEFRAME_H1, fin, 20000)
        if r is None or len(r) == 0:
            break
        trozos.append(pd.DataFrame(r))
        nuevo = dt.datetime.fromtimestamp(r["time"][0])
        if nuevo >= fin:
            break
        fin = nuevo - dt.timedelta(hours=1)
    if not trozos:
        return None
    d = pd.concat(trozos).drop_duplicates("time").sort_values("time")
    d["t"] = pd.to_datetime(d.time, unit="s"); d = d.set_index("t")
    d["spread"] = d["spread"].replace(0, np.nan).fillna(d["spread"].median()) * info.point
    h, l, c = d.high, d.low, d.close
    d["atr"] = pd.concat([h-l, (h-c.shift()).abs(), (l-c.shift()).abs()], axis=1).max(axis=1).rolling(14).mean()
    d["ema200"] = c.ewm(span=200, adjust=False).mean()
    return d.dropna()


def simular(d, lad, sl_atr=1.5, trail=6.0, max_hold=120):
    o, h, l, c = d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy()
    atr, sp = d.atr.to_numpy(), d.spread.to_numpy()
    n = len(d); out = []; i = 1
    while i < n - 1:
        if lad[i-1] <= 0 or atr[i-1] <= 0:
            i += 1; continue
        ent, a0 = o[i], atr[i-1]; rpx = sl_atr * a0
        if rpx <= 0:
            i += 1; continue
        stop = ent - rpx; pico = ent; res = None; j = i
        for j in range(i, min(i + max_hold, n)):
            if l[j] <= stop:
                res = (stop - ent)/rpx; break
            pico = max(pico, h[j]); stop = max(stop, pico - trail*a0)
        if res is None:
            res = (c[j] - ent)/rpx
        out.append((d.index[i], d.index[j], res - sp[i]/rpx)); i = j + 1
    return out


print(f"{'simbolo':12} {'años':>5} {'n':>5} {'PF':>6} {'R medio':>9} {'caída':>8} {'racha':>6} {'t':>7} "
      f"{'azar':>9} {'pct':>5}  veredicto")
buenos, trades = [], {}
for s in CAND:
    d = velas(s)
    if d is None or len(d) < 6000:
        print(f"{s:12} sin historia suficiente"); continue
    an = (d.index[-1] - d.index[0]).days / 365
    if an < 8:
        print(f"{s:12} {an:>5.1f}  historia corta"); continue
    lad = ((d.close > d.high.rolling(200).max().shift()) & (d.close > d.ema200)).to_numpy().astype(int)
    ops = simular(d, lad)
    if len(ops) < 100:
        print(f"{s:12} {an:>5.1f} {len(ops):>5}  pocas operaciones"); continue
    rs = [x[2] for x in ops]; m = met(rs)
    pool = np.flatnonzero((d.close > d.ema200).to_numpy())
    az = np.empty(N_AZAR)
    for k in range(N_AZAR):
        x = np.zeros(len(d), dtype=int)
        x[rng.choice(pool, size=min(len(ops), len(pool)), replace=False)] = 1
        oo = simular(d, x)
        az[k] = np.mean([y[2] for y in oo]) if oo else 0.0
    pct = 100.0 * (m["r"] > az).mean()
    ok = m["r"] > 0 and m["t"] >= 2.0 and pct >= 95
    if ok:
        buenos.append(s); trades[s] = pd.DataFrame(ops, columns=["t_ent", "t_sal", "r"])
    print(f"{s:12} {an:>5.1f} {m['n']:>5} {m['pf']:>6.2f} {m['r']:>+8.3f}R {m['dd']:>7.1f}R {m['racha']:>6} "
          f"{m['t']:>+7.2f} {az.mean():>+8.3f}R {pct:>4.0f}%  {'ENTRA' if ok else 'no'}")

print(f"\n=== pasan el filtro completo: {buenos or 'ninguno'} ===")
if buenos:
    print("\n=== ¿qué le haría a la cartera añadirlos? ===")
    sys.path.insert(0, "research/montecarlo")
    from base import carga, senal, operaciones, BROKER
    base_ops = {b: operaciones(carga(sy), senal(carga(sy))) for sy, b in BROKER.items()}
    def resumen(dic, etiqueta):
        todo = pd.concat([o.assign(inst=b) for b, o in dic.items()])
        desde = max(o.t_ent.min() for o in dic.values())
        c = todo[todo.t_ent >= desde].sort_values("t_ent")
        m = met(list(c.r)); an = (c.t_ent.max()-c.t_ent.min()).days/365
        print(f"  {etiqueta:28} desde {desde:%Y} · {m['n']:>4} ops ({m['n']/an:>3.0f}/año) · PF {m['pf']:.2f} · "
              f"R {m['r']:+.3f} · caída {m['dd']:>5.1f}R · t {m['t']:+.2f}")
        return m
    a = resumen(base_ops, "los 4 actuales")
    b = resumen({**base_ops, **trades}, f"los 4 + {len(buenos)} nuevos")
    print(f"\n  caída: {a['dd']:.1f} R -> {b['dd']:.1f} R   ({(b['dd']-a['dd'])/a['dd']*100:+.0f} %)")
    print(f"  R medio: {a['r']:+.3f} -> {b['r']:+.3f}   ·  operaciones/año: "
          f"{a['n']/9.9:.0f} -> {b['n']/9.9:.0f}")
mt5.shutdown()
