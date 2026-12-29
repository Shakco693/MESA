import sys
sys.path.insert(0, "."); sys.path.insert(0, "research/montecarlo")
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
import numpy as np, pandas as pd
from base import carga
from research.familias.bitcoin import correr, met, wf

N = 400
print("CONTRA EL AZAR, CON LA MISMA SALIDA  (la prueba que tumbó el cambio de trailing)\n")
print("Un stop más ancho y una salida por canal dejan correr más a las ganadoras. Eso captura más")
print("deriva del mercado, no necesariamente más ventaja. La única forma de distinguirlo: comparar")
print("contra entradas AL AZAR gestionadas EXACTAMENTE IGUAL.\n")
d = carga("BTCUSD")
reg = (d.close > d.ema200).to_numpy()
pool = np.flatnonzero(reg & np.isfinite(d.atr.to_numpy()) & (d.atr.to_numpy() > 0))
pool = pool[(pool > 0) & (pool < len(d)-1)]

def azar_mismo(kw, n_ops, semilla=11):
    """Carteras al azar en el mismo régimen, gestionadas con la MISMA regla de salida."""
    rng = np.random.default_rng(semilla)
    o_, a_ = d.open.to_numpy(), d.atr.to_numpy()
    out = []
    for _ in range(N):
        el = np.sort(rng.choice(pool, size=min(n_ops, len(pool)), replace=False))
        dd = d.copy()
        # se fabrica una señal falsa reemplazando la condición de ruptura
        mask = np.zeros(len(d), dtype=bool); mask[el] = True
        dd["_falsa"] = mask
        t = _correr_con_mascara(dd, mask, kw)
        if len(t): out.append(t.r.mean())
    return np.array(out)

def _correr_con_mascara(dd, mask, kw):
    import research.familias.bitcoin as B
    o, h, l, c = (dd.open.to_numpy(), dd.high.to_numpy(), dd.low.to_numpy(), dd.close.to_numpy())
    atr, sp, idx = dd.atr.to_numpy(), dd.spread.to_numpy(), dd.index
    sl_atr = kw.get("sl_atr", B.SL_BASE); trail = kw.get("trail", B.TRAIL_BASE)
    cs = kw.get("canal_salida"); mh = kw.get("max_hold", B.MAX_HOLD)
    suelo = dd.low.rolling(cs).min().shift().to_numpy() if cs else None
    n = len(dd); out = []; i = 1
    while i < n-1:
        if not mask[i-1] or not np.isfinite(atr[i-1]) or atr[i-1] <= 0: i += 1; continue
        a0 = atr[i-1]; rpx = sl_atr*a0
        if rpx <= 0: i += 1; continue
        ent = o[i]; stop = ent-rpx; pico = ent; res = None; j = i
        for j in range(i, min(i+mh, n)):
            if l[j] <= stop: res = (stop-ent)/rpx; break
            if cs is not None and np.isfinite(suelo[j]) and l[j] <= suelo[j]:
                px = min(o[j], suelo[j]); res = (px-ent)/rpx; break
            pico = max(pico, h[j])
            if cs is None: stop = max(stop, pico-trail*a0)
        if res is None: res = (c[j]-ent)/rpx
        out.append(dict(t_ent=idx[i], t_sal=idx[j], r=res-sp[i]/rpx)); i = j+1
    return pd.DataFrame(out)

pruebas = [("base: SL 1,5 trail 6", dict()), ("B1 SL 2,0 ATR", dict(sl_atr=2.0)),
           ("B1 SL 2,5 ATR", dict(sl_atr=2.5)), ("B4 salida canal 50", dict(canal_salida=50)),
           ("B4 salida canal 100", dict(canal_salida=100))]
print(f"{'variante':24} {'R real':>9} {'R azar':>9} {'ventaja neta':>14} {'percentil':>11}")
for et, kw in pruebas:
    t = correr(d, **kw)
    az = azar_mismo(kw, len(t))
    pct = 100.0*(t.r.mean() > az).mean()
    print(f"{et:24} {t.r.mean():>+9.3f} {az.mean():>+9.3f} {t.r.mean()-az.mean():>+13.3f}R {pct:>10.1f} %")
