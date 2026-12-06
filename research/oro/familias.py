"""Las 6 familias del PROTOCOLO.md con sus parámetros fijos. `k` escala TODOS los periodos (prueba de vecindad)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .sim import Accion, atr, ema, mapa_ejecucion, remuestrear, rsi


def _p(n: int, k: float, minimo: int = 2) -> int:
    return max(minimo, int(round(n * k)))


def _decisiones(h1, tf: pd.DataFrame, periodo: pd.Timedelta, fn) -> dict:
    """fn(j, op) para la vela j del marco `tf`; se ejecuta en la primera H1 que abre tras su cierre."""
    ejec = mapa_ejecucion(h1.index, tf.index + periodo)
    out = {}
    for j, i in enumerate(ejec):
        if 0 < i < len(h1):
            out[int(i)] = (lambda op, j=j: fn(j, op))
    return out


class F0CruceEMAH4:
    nombre = "F0 control: cruce EMA20/80 H4, SL1.5/TP3 ATR"

    def __init__(self, k=1.0):
        self.f, self.s, self.a = _p(20, k), _p(80, k), _p(14, k)

    def decisiones(self, h1):
        h4 = remuestrear(h1, "4h")
        d = np.sign(ema(h4.close, self.f) - ema(h4.close, self.s)).to_numpy()
        at = atr(h4, self.a).to_numpy()

        def fn(j, op):
            if j < self.s or op is not None or d[j] == d[j - 1] or d[j] == 0:
                return Accion()
            return Accion(entrar=int(d[j]), stop_dist=1.5 * at[j], tp_dist=3.0 * at[j])
        return _decisiones(h1, h4, pd.Timedelta(hours=4), fn)


class F1DonchianD1:
    nombre = "F1 Donchian D1 20/10, stop 2 ATR20"

    def __init__(self, k=1.0):
        self.ne, self.ns, self.a = _p(20, k), _p(10, k), _p(20, k)

    def decisiones(self, h1):
        d1 = remuestrear(h1, "1D")
        c = d1.close.to_numpy()
        hh_e = d1.high.rolling(self.ne).max().shift().to_numpy()
        ll_e = d1.low.rolling(self.ne).min().shift().to_numpy()
        hh_s = d1.high.rolling(self.ns).max().shift().to_numpy()
        ll_s = d1.low.rolling(self.ns).min().shift().to_numpy()
        at = atr(d1, self.a).to_numpy()

        def fn(j, op):
            if j < self.ne + self.a:
                return Accion()
            if op is not None:
                salir = (op.lado > 0 and c[j] < ll_s[j]) or (op.lado < 0 and c[j] > hh_s[j])
                return Accion(salir=salir)
            lado = 1 if c[j] > hh_e[j] else -1 if c[j] < ll_e[j] else 0
            return Accion(entrar=lado, stop_dist=2.0 * at[j])
        return _decisiones(h1, d1, pd.Timedelta(days=1), fn)


class F2TendenciaD1:
    nombre = "F2 EMA50/200 D1 + chandelier 3 ATR22"

    def __init__(self, k=1.0):
        self.f, self.s, self.a, self.nb = _p(50, k), _p(200, k), _p(22, k), _p(20, k)

    def decisiones(self, h1):
        d1 = remuestrear(h1, "1D")
        c, h, l = d1.close.to_numpy(), d1.high.to_numpy(), d1.low.to_numpy()
        reg = np.sign(ema(d1.close, self.f) - ema(d1.close, self.s)).to_numpy()
        at = atr(d1, self.a).to_numpy()
        hh = d1.high.rolling(self.nb).max().shift().to_numpy()
        ll = d1.low.rolling(self.nb).min().shift().to_numpy()
        estado = {"ext": None}

        def fn(j, op):
            if j < self.s:
                return Accion()
            if op is not None:
                ext = estado["ext"]
                ext = max(ext, h[j]) if op.lado > 0 else min(ext, l[j])
                estado["ext"] = ext
                if reg[j] != op.lado:                      # régimen cambió: salir y dar la vuelta
                    estado["ext"] = c[j]
                    return Accion(salir=True, entrar=int(reg[j]), stop_dist=3.0 * at[j])
                return Accion(nuevo_stop=ext - op.lado * 3.0 * at[j])
            cambio = reg[j] != reg[j - 1]
            nuevo_ext = (reg[j] > 0 and c[j] > hh[j]) or (reg[j] < 0 and c[j] < ll[j])
            if reg[j] != 0 and (cambio or nuevo_ext):
                estado["ext"] = c[j]
                return Accion(entrar=int(reg[j]), stop_dist=3.0 * at[j])
            return Accion()
        return _decisiones(h1, d1, pd.Timedelta(days=1), fn)


class _RSI2:
    regla, periodo_td, sl_atr = "4h", pd.Timedelta(hours=4), 2.0

    def __init__(self, k=1.0):
        self.reg, self.r, self.sma, self.a, self.max_b = _p(200, k), _p(2, k), _p(5, k), _p(14, k), _p(10, k)

    def decisiones(self, h1):
        tf = remuestrear(h1, self.regla)
        c = tf.close.to_numpy()
        base = (tf.close.rolling(self.reg).mean() if self.regla == "1D" else ema(tf.close, self.reg)).to_numpy()
        rs = rsi(tf.close, self.r).to_numpy()
        s5 = tf.close.rolling(self.sma).mean().to_numpy()
        at = atr(tf, self.a).to_numpy()

        def fn(j, op):
            if j < self.reg:
                return Accion()
            if op is not None:
                op.barras += 1
                salir = op.barras >= self.max_b or (op.lado > 0 and c[j] > s5[j]) or (op.lado < 0 and c[j] < s5[j])
                return Accion(salir=salir)
            lado = 1 if (c[j] > base[j] and rs[j] < 10) else -1 if (c[j] < base[j] and rs[j] > 90) else 0
            return Accion(entrar=lado, stop_dist=self.sl_atr * at[j])
        return _decisiones(h1, tf, self.periodo_td, fn)


class F3RetrocesoH4(_RSI2):
    nombre = "F3 RSI2 H4 a favor de EMA200, stop 2 ATR"


class F4ReversionD1(_RSI2):
    nombre = "F4 RSI2 D1 a favor de SMA200, stop 2.5 ATR"
    regla, periodo_td, sl_atr = "1D", pd.Timedelta(days=1), 2.5


class F5RangoAsiatico:
    nombre = "F5 ruptura rango asiático 01-09h, TP 1.5R, cierre 22h"
    cierre_forzado = 22

    def __init__(self, k=1.0):
        self.a = _p(14, k)

    def decisiones(self, h1):
        d1 = remuestrear(h1, "1D")
        at_d = atr(d1, self.a).shift()                  # ATR del día anterior completo
        idx = h1.index
        c = h1.close.to_numpy()
        out = {}
        for dia, g in h1.groupby(idx.date):
            rango = g[(g.index.hour >= 1) & (g.index.hour <= 8)]
            if len(rango) < 6:
                continue
            a = at_d.get(pd.Timestamp(dia), np.nan)
            alto, bajo = rango.high.max(), rango.low.min()
            if not np.isfinite(a) or not (0.25 * a <= alto - bajo <= 2.0 * a):
                continue
            estado = {"hecho": False}
            for t in g.index[(g.index.hour >= 9) & (g.index.hour <= 13)]:
                i = idx.get_loc(t)
                if i + 1 >= len(h1) or idx[i + 1].date() != dia:
                    continue

                def fn(op, i=i, alto=alto, bajo=bajo, estado=estado):
                    if op is not None or estado["hecho"]:
                        return Accion()
                    if c[i] > alto:
                        estado["hecho"] = True
                        return Accion(entrar=1, stop_abs=bajo, tp_r=1.5)
                    if c[i] < bajo:
                        estado["hecho"] = True
                        return Accion(entrar=-1, stop_abs=alto, tp_r=1.5)
                    return Accion()
                out[i + 1] = fn
        return out


FAMILIAS = [F0CruceEMAH4, F1DonchianD1, F2TendenciaD1, F3RetrocesoH4, F4ReversionD1, F5RangoAsiatico]
