"""Busqueda disciplinada de una estrategia que funcione en Oro, Nasdaq y EURUSD.

Reglas del juego, fijadas ANTES de mirar resultados:
  - 10 anos de velas H1 por instrumento.
  - IS = 65 % mas antiguo. OOS = 35 % final. Se ELIGE mirando solo IS; el OOS se mira una vez, al final.
  - Entrada al OPEN de la vela siguiente a la senal (nada de entrar al cierre que la genero).
  - SL y TP fijados al entrar. Si una vela toca los dos, manda el SL (conservador).
  - Se descuenta el spread real de la columna `spread` del CSV.
  - Familias clasicas y con POCOS parametros: cuantos menos knobs, menos sobreajuste.
  - Para aprobar hay que funcionar en al menos 2 de los 3 instrumentos, tambien en OOS.
"""
import sys, itertools, json
import numpy as np, pandas as pd
sys.stdout.reconfigure(encoding="utf-8")

INSTR = {"GOLD": "gold_h1_multi.csv", "US100Cash": "us100cash_h1_multi.csv", "EURUSD": "eurusd_h1_multi.csv"}
# La columna `spread` de MT5 viene en PUNTOS, no en precio. Sin esta conversión el coste por operación salía
# de hasta 7 R y los 396 backtests daban negativo: 0 de 396 positivos es imposible por azar, y eso delató el
# fallo. point = 10^-digits (GOLD y US100Cash 2 decimales, EURUSD 5).
PUNTO = {"GOLD": 0.01, "US100Cash": 0.01, "EURUSD": 0.00001}
IS_PCT, MAX_HOLD = 0.65, 48


def cargar(f, punto):
    d = pd.read_csv("data/" + f)
    d["spread"] = d["spread"] * punto                 # puntos -> precio
    d["time"] = pd.to_datetime(d["time"])
    d = d.set_index("time")
    h, l, c = d.high, d.low, d.close
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(14).mean()
    d["ema20"], d["ema50"], d["ema200"] = (c.ewm(span=n, adjust=False).mean() for n in (20, 50, 200))
    delta = c.diff()
    up = delta.clip(lower=0).rolling(14).mean()
    dn = (-delta.clip(upper=0)).rolling(14).mean()
    d["rsi"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    m, sd = c.rolling(20).mean(), c.rolling(20).std()
    d["bb_m"], d["bb_u"], d["bb_l"] = m, m + 2 * sd, m - 2 * sd
    d["reg"] = np.where(c > d.ema200, 1, np.where(c < d.ema200, -1, 0))
    return d.dropna()


# ------------------------------------------------------------------ familias (devuelven lado por vela)
def fam_donchian(d, n=20, con_tendencia=True):
    alto, bajo = d.high.rolling(n).max().shift(), d.low.rolling(n).min().shift()
    s = np.where(d.close > alto, 1, np.where(d.close < bajo, -1, 0))
    return s * ((d.reg.to_numpy() == s) | (not con_tendencia)) if con_tendencia else s


def fam_ema_cruce(d, f=20, l=50):
    ef, el = d.close.ewm(span=f, adjust=False).mean(), d.close.ewm(span=l, adjust=False).mean()
    dif = np.sign(ef - el)
    return np.where((dif != dif.shift()) & (dif != 0), dif, 0)


def fam_bb_reversion(d, con_tendencia=False):
    fuera_a = (d.close.shift() > d.bb_u) & (d.close <= d.bb_u)
    fuera_b = (d.close.shift() < d.bb_l) & (d.close >= d.bb_l)
    s = np.where(fuera_b, 1, np.where(fuera_a, -1, 0))
    return s * (d.reg.to_numpy() == s) if con_tendencia else s


def fam_rsi(d, bajo=30, alto=70, con_tendencia=True):
    s = np.where((d.rsi.shift() < bajo) & (d.rsi >= bajo), 1,
                 np.where((d.rsi.shift() > alto) & (d.rsi <= alto), -1, 0))
    return s * (d.reg.to_numpy() == s) if con_tendencia else s


def fam_pullback(d):
    toco = (d.low <= d.ema20) & (d.close > d.ema20) & (d.reg == 1)
    toco_b = (d.high >= d.ema20) & (d.close < d.ema20) & (d.reg == -1)
    return np.where(toco, 1, np.where(toco_b, -1, 0))


def fam_impulso(d, k=0.5):
    s = np.where(d.close > d.high.shift() + k * d.atr, 1,
                 np.where(d.close < d.low.shift() - k * d.atr, -1, 0))
    return s * (d.reg.to_numpy() == s)


FAMILIAS = {
    "DON20-tend":  lambda d: fam_donchian(d, 20, True),
    "DON50-tend":  lambda d: fam_donchian(d, 50, True),
    "DON20-libre": lambda d: fam_donchian(d, 20, False),
    "EMA20/50":    lambda d: fam_ema_cruce(d, 20, 50),
    "EMA50/200":   lambda d: fam_ema_cruce(d, 50, 200),
    "BB-rev":      lambda d: fam_bb_reversion(d, False),
    "BB-rev-tend": lambda d: fam_bb_reversion(d, True),
    "RSI-tend":    lambda d: fam_rsi(d, 30, 70, True),
    "RSI-libre":   lambda d: fam_rsi(d, 30, 70, False),
    "Pullback20":  fam_pullback,
    "Impulso":     lambda d: fam_impulso(d, 0.5),
}


def simular(d, lados, sl_atr, tp_r):
    """Devuelve la lista de R de cada operacion. Una posicion a la vez."""
    o, h, l, c = (d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy())
    atr, sp = d.atr.to_numpy(), d.spread.to_numpy()
    n = len(d); rs = []; i = 1
    while i < n - 1:
        lado = lados[i - 1]
        if lado == 0 or atr[i - 1] <= 0:
            i += 1; continue
        ent = o[i]
        rpx = sl_atr * atr[i - 1]
        if rpx <= 0:
            i += 1; continue
        stop, tp = ent - lado * rpx, ent + lado * rpx * tp_r
        res = None
        j = i
        for j in range(i, min(i + MAX_HOLD, n)):
            if (l[j] <= stop) if lado > 0 else (h[j] >= stop):
                res = -1.0; break
            if (h[j] >= tp) if lado > 0 else (l[j] <= tp):
                res = tp_r; break
        if res is None:
            res = (c[j] - ent) * lado / rpx
        rs.append(res - sp[i] / rpx)          # el spread se paga al entrar
        i = j + 1                              # no se solapan operaciones
    return rs


def met(rs):
    if not rs:
        return dict(n=0, pf=0, r=0, total=0, dd=0, t=0, win=0)
    a = np.array(rs)
    g, p = a[a > 0].sum(), -a[a < 0].sum()
    eq = np.cumsum(a)
    dd = float((np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:] - eq).max())
    sd = a.std(ddof=1) if len(a) > 1 else 0
    return dict(n=len(a), pf=float(g / p) if p > 0 else float("inf"), r=float(a.mean()),
                total=float(a.sum()), dd=dd, t=float(a.mean() / sd * np.sqrt(len(a))) if sd > 0 else 0.0,
                win=float((a > 0).mean() * 100))


DATOS = {k: cargar(v, PUNTO[k]) for k, v in INSTR.items()}
REJILLA = list(itertools.product((1.0, 1.5, 2.0), (1.0, 1.5, 2.0, 3.0)))
print(f"{len(FAMILIAS)} familias x {len(REJILLA)} combinaciones SL/TP x {len(DATOS)} instrumentos "
      f"= {len(FAMILIAS)*len(REJILLA)*len(DATOS)} backtests sobre ~10 años de H1\n")

res = []
for nom, f in FAMILIAS.items():
    for sym, d in DATOS.items():
        lados = np.asarray(f(d)).astype(int)
        corte = int(len(d) * IS_PCT)
        for sl_atr, tp_r in REJILLA:
            is_ = met(simular(d.iloc[:corte], lados[:corte], sl_atr, tp_r))
            oos = met(simular(d.iloc[corte:], lados[corte:], sl_atr, tp_r))
            res.append(dict(fam=nom, sym=sym, sl=sl_atr, tp=tp_r, IS=is_, OOS=oos))
json.dump(res, open("research/busqueda/resultados.json", "w"), default=float)
print("backtests terminados ->", len(res))
