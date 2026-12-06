"""Familias de la ronda 3 (PROTOCOLO_R3.md). Parámetros fijos; `k` escala los periodos (vecindad)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from research.oro.familias import _decisiones, _p
from research.oro.sim import Accion, atr, ema, remuestrear, rsi


def regimen_d1_en_h1(h1: pd.DataFrame, rapida: int, lenta: int) -> np.ndarray:
    """Régimen EMA rápida/lenta del último D1 COMPLETO al cierre de cada vela H1."""
    d1 = remuestrear(h1, "1D")
    reg = np.sign(ema(d1.close, rapida) - ema(d1.close, lenta)).to_numpy()
    cierres_d1 = (d1.index + pd.Timedelta(days=1)).values
    cierre_h1 = (h1.index + pd.Timedelta(hours=1)).values
    pos = np.searchsorted(cierres_d1, cierre_h1, side="right") - 1
    out = np.where(pos >= lenta, reg[np.clip(pos, 0, None)], 0)
    return out.astype(int)


class R1ReboteRegimen:
    nombre = "R1 rebote a favor del régimen D1 (RSI14 H1 60/40, TP 2R, 48 velas)"

    def __init__(self, k=1.0):
        self.f, self.s = _p(50, k), _p(200, k)
        self.rn, self.look, self.an, self.max_b = _p(14, k), _p(10, k), _p(14, k), _p(48, k)

    def decisiones(self, h1):
        reg = regimen_d1_en_h1(h1, self.f, self.s)
        r = rsi(h1.close, self.rn).to_numpy()
        at = atr(h1, self.an).to_numpy()
        c = h1.close.to_numpy()
        hh = h1.high.rolling(self.look).max().to_numpy()
        ll = h1.low.rolling(self.look).min().to_numpy()

        def fn(j, op):
            if j < self.look + 1 or not np.isfinite(at[j]):
                return Accion()
            if op is not None:
                op.barras += 1
                return Accion(salir=op.barras >= self.max_b)
            if reg[j] < 0 and r[j - 1] > 60 >= r[j]:
                stop = hh[j] + 0.5 * at[j]
                lado = -1
            elif reg[j] > 0 and r[j - 1] < 40 <= r[j]:
                stop = ll[j] - 0.5 * at[j]
                lado = 1
            else:
                return Accion()
            dist = (c[j] - stop) * lado
            if not (0.5 * at[j] <= dist <= 4 * at[j]):
                return Accion()
            return Accion(entrar=lado, stop_abs=stop, tp_r=2.0)
        return _decisiones(h1, h1, pd.Timedelta(hours=1), fn)


class R2Momentum60:
    nombre = "R2 momentum 60 días, revisión semanal, stop 4 ATR20"

    def __init__(self, k=1.0, dia_semana=4):
        self.look, self.an = _p(60, k), _p(20, k)
        self.dia = dia_semana

    def decisiones(self, h1):
        d1 = remuestrear(h1, "1D")
        c = d1.close.to_numpy()
        at = atr(d1, self.an).to_numpy()
        wd = d1.index.weekday

        def fn(j, op):
            if j < self.look or wd[j] != self.dia:
                return Accion()
            lado = int(np.sign(c[j] / c[j - self.look] - 1))
            if op is not None:
                if lado != 0 and lado != op.lado:
                    return Accion(salir=True, entrar=lado, stop_dist=4 * at[j])
                return Accion()
            return Accion(entrar=lado, stop_dist=4 * at[j]) if lado else Accion()
        return _decisiones(h1, d1, pd.Timedelta(days=1), fn)


class R3DerivaSesion:
    nombre = "R3 deriva de sesión (solo largos)"

    def __init__(self, k=1.0, entrada=1, salida=9):
        self.an = _p(14, k)
        self.entrada, self.salida = entrada, salida

    def decisiones(self, h1):
        at = atr(h1, self.an).to_numpy()
        horas = h1.index.hour
        out = {}
        for i in range(1, len(h1)):
            if horas[i] == self.entrada and np.isfinite(at[i - 1]):
                out[i] = (lambda op, a=at[i - 1]: Accion(entrar=1, stop_dist=2 * a) if op is None else Accion())
            elif horas[i] == self.salida:
                out[i] = (lambda op: Accion(salir=op is not None))
        return out


class R4RupturaRetroceso:
    """PROTOCOLO_R4.md: impulso ≥ 2 ATR que rompe el extremo de 20 velas, compra en el retroceso 50–65 %."""
    nombre = "R4 ruptura + retroceso 50-65 % (H1, TP 2R)"

    def __init__(self, k=1.0):
        self.an, self.look, self.ventana, self.max_b = _p(14, k), _p(20, k), _p(6, k), _p(48, k)

    def candidatos(self, h1: pd.DataFrame) -> list[dict]:
        o, h, l, c = (h1[x].to_numpy() for x in ("open", "high", "low", "close"))
        at = atr(h1, self.an).to_numpy()
        hh = h1.high.rolling(self.look).max().shift().to_numpy()
        ll = h1.low.rolling(self.look).min().shift().to_numpy()
        n, out = len(h1), []
        for i in range(self.look + 2, n - 1):
            a = at[i - 1]
            if not np.isfinite(a) or abs(c[i] - o[i]) < 2.0 * a:
                continue
            if c[i] > o[i] and c[i] > hh[i]:
                lado, base = 1, hh[i]
            elif c[i] < o[i] and c[i] < ll[i]:
                lado, base = -1, ll[i]
            else:
                continue
            rango = h[i] - l[i]
            if lado > 0:
                techo, suelo = h[i] - 0.50 * rango, h[i] - 0.65 * rango
                stop = base - 0.5 * a
            else:
                techo, suelo = l[i] + 0.50 * rango, l[i] + 0.65 * rango
                stop = base + 0.5 * a
            for k in range(i + 1, min(n - 1, i + 1 + self.ventana)):
                if (lado > 0 and c[k] < suelo) or (lado < 0 and c[k] > suelo):
                    break                                            # retroceso demasiado profundo: cancelada
                if (lado > 0 and l[k] <= techo) or (lado < 0 and h[k] >= techo):
                    dist = (c[k] - stop) * lado
                    if 0.5 * at[k] <= dist <= 4 * at[k]:
                        out.append({"i": k + 1, "lado": lado, "stop": stop, "t_senal": h1.index[k]})
                    break
        return out

    def decisiones(self, h1):
        out = {}
        for cand in self.candidatos(h1):
            out.setdefault(cand["i"], lambda op, cand=cand: Accion(entrar=cand["lado"], stop_abs=cand["stop"], tp_r=2.0)
                           if op is None else Accion())
        # salida por tiempo: se cuenta en cada vela H1
        cont = {}
        base = dict(out)

        def tiempo(op):
            if op is None:
                return Accion()
            cont[id(op)] = cont.get(id(op), 0) + 1
            return Accion(salir=cont[id(op)] >= self.max_b)
        todos = {}
        for i in range(1, len(h1)):
            f = base.get(i)
            todos[i] = (lambda op, f=f: (f(op) if op is None and f else tiempo(op)))
        return todos
