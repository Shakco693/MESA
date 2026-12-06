"""ILMS-PA mecánico sobre M15 (research/ilms/PROTOCOLO.md). Sin lookahead: cada decisión usa velas cerradas."""
from __future__ import annotations

import numpy as np
import pandas as pd

from research.oro.familias import _p
from research.oro.sim import Accion, atr, ema, remuestrear

SESIONES = {   # (ventana de nivel de sesión, ventana de barridos) en horas servidor [ini, fin)
    "GOLD": dict(nivel=(1, 9), barrido=(9, 20)),
    "EURUSD": dict(nivel=(1, 9), barrido=(9, 20)),
    "US100Cash": dict(nivel=(11, 16.5), barrido=(16.5, 22)),
    "BTCUSD": dict(nivel=None, barrido=(0, 24)),
}
UMBRAL_A, UMBRAL_A_MAS = 80, 90


def _hora(idx: pd.DatetimeIndex) -> np.ndarray:
    return idx.hour.to_numpy() + idx.minute.to_numpy() / 60


def _al_marco(idx: pd.DatetimeIndex, tf_idx: pd.DatetimeIndex, periodo: pd.Timedelta, valores: np.ndarray) -> np.ndarray:
    """Valor del último periodo `tf` CERRADO al cierre de cada vela M15."""
    pos = np.searchsorted((tf_idx + periodo).values, (idx + pd.Timedelta(minutes=15)).values, side="right") - 1
    return np.where(pos >= 0, valores[np.clip(pos, 0, None)], 0)


class ILMSPA:
    nombre = "ILMS-PA M15 (barrido + CHOCH + desplazamiento + FVG/OB, TP 2R, score>=80)"

    def __init__(self, sym: str, k: float = 1.0, umbral: int = UMBRAL_A):
        self.sym, self.umbral = sym, umbral
        self.atr_n, self.v_choch, self.v_ent, self.max_b = _p(14, k), _p(12, k), _p(8, k), _p(48, k)
        self.v24 = _p(96, k)
        self.cierre_forzado = None if sym == "BTCUSD" else 22.75

    # ------------------------------------------------------------------ niveles
    def _niveles(self, m: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """(niveles altos, niveles bajos) por vela: arrays (n, 2) con NaN donde no hay nivel."""
        idx, n = m.index, len(m)
        d1 = remuestrear(m, "1D")
        prev_h = pd.Series(d1.high.shift(1).to_numpy(), index=d1.index.date)
        prev_l = pd.Series(d1.low.shift(1).to_numpy(), index=d1.index.date)
        fechas = idx.date
        alto, bajo = np.full((n, 2), np.nan), np.full((n, 2), np.nan)
        alto[:, 0] = prev_h.reindex(fechas).to_numpy()
        bajo[:, 0] = prev_l.reindex(fechas).to_numpy()
        ses = SESIONES[self.sym]["nivel"]
        hr = _hora(idx)
        if ses is None:     # BTC: 24 h previas (sin la vela actual)
            alto[:, 1] = m.high.rolling(self.v24).max().shift().to_numpy()
            bajo[:, 1] = m.low.rolling(self.v24).min().shift().to_numpy()
        else:
            en = (hr >= ses[0]) & (hr < ses[1])
            s = m[en]
            sh = s.high.groupby(s.index.date).max()
            sl = s.low.groupby(s.index.date).min()
            disponible = hr >= ses[1]                  # el rango de sesión solo existe cuando terminó
            alto[:, 1] = np.where(disponible, sh.reindex(fechas).to_numpy(), np.nan)
            bajo[:, 1] = np.where(disponible, sl.reindex(fechas).to_numpy(), np.nan)
        return alto, bajo

    # ------------------------------------------------------------------ candidatos
    def candidatos(self, m: pd.DataFrame) -> list[dict]:
        idx, n = m.index, len(m)
        o, h, l, c = (m[x].to_numpy() for x in ("open", "high", "low", "close"))
        at = atr(m, self.atr_n).to_numpy()
        cuerpo = np.abs(c - o)
        hr = _hora(idx)
        fechas = idx.date
        alto, bajo = self._niveles(m)
        h1 = remuestrear(m, "1h")
        t1 = np.sign(ema(h1.close, 50) - ema(h1.close, 200)).to_numpy()
        t1m = _al_marco(idx, h1.index, pd.Timedelta(hours=1), t1)
        h4 = remuestrear(m, "4h")
        e4 = ema(h4.close, 50)
        s4 = np.where((h4.close > e4) & (e4 > e4.shift(3)), 1, np.where((h4.close < e4) & (e4 < e4.shift(3)), -1, 0))
        s4m = _al_marco(idx, h4.index, pd.Timedelta(hours=4), s4)
        # fractales 2+2 confirmados (valor conocido al cierre de la vela j)
        fh, fl = np.full(n, np.nan), np.full(n, np.nan)
        uh = ul = np.nan
        for j in range(4, n):
            f = j - 2
            if h[f] > max(h[f - 2], h[f - 1], h[f + 1], h[f + 2]):
                uh = h[f]
            if l[f] < min(l[f - 2], l[f - 1], l[f + 1], l[f + 2]):
                ul = l[f]
            fh[j], fl[j] = uh, ul
        b_ini, b_fin = SESIONES[self.sym]["barrido"]
        out = []
        for j in range(self.atr_n + 5, n - 2):
            a = at[j]
            if not np.isfinite(a) or not (b_ini <= hr[j] < b_fin):
                continue
            for lado in (1, -1):
                niv = bajo[j] if lado > 0 else alto[j]
                niv = niv[np.isfinite(niv)]
                if lado > 0:
                    barrido = any(l[j] < x < c[j] for x in niv)
                    ref = fh[j - 1]                              # CHOCH alcista: cierre sobre el último fractal alto
                else:
                    barrido = any(h[j] > x > c[j] for x in niv)
                    ref = fl[j - 1]
                if not barrido or not np.isfinite(ref):
                    continue
                cand = self._seguir(j, lado, ref, o, h, l, c, at, cuerpo, fechas, hr)
                if cand is None:
                    continue
                k, zona, borde, es_fvg, choch, stop = cand
                # score
                score = 65 + (10 if es_fvg else 5)
                tramo_ini = l[j] if lado > 0 else h[j]
                tramo_fin = h[j:choch + 1].max() if lado > 0 else l[j:choch + 1].min()
                rango = abs(tramo_fin - tramo_ini)
                if rango > 0:
                    ret = (tramo_fin - zona) * lado / rango
                    score += 5 if 0.5 <= ret <= 0.79 else 0
                score += 10 if t1m[k] == lado else 0
                score += 10 if s4m[k] == lado else 0
                score += 5 if abs(c[k] - zona) <= at[k] else 0
                dist = (c[k] - stop) * lado
                if not (0.5 * at[k] <= dist <= 3 * at[k]):
                    continue
                out.append({"i": k + 1, "lado": lado, "stop": stop, "fecha": fechas[k], "t_senal": idx[k],
                            "score": int(min(score, 100))})
        return out

    def _seguir(self, j, lado, ref, o, h, l, c, at, cuerpo, fechas, hr):
        n = len(c)
        choch, despl = None, None
        for k in range(j + 1, min(n, j + 1 + self.v_choch)):
            if fechas[k] != fechas[j] and self.sym != "BTCUSD":
                return None
            if (c[k] - o[k]) * lado > 0 and cuerpo[k] >= 1.0 * at[k - 1]:
                despl = k if despl is None else despl
            if (lado > 0 and c[k] > ref) or (lado < 0 and c[k] < ref):
                choch = k
                break
        if choch is None or despl is None:
            return None
        # zona: FVG en el tramo (de atrás hacia adelante), si no Order Block antes del desplazamiento
        zona = borde = None
        es_fvg = False
        for k in range(choch, j + 1, -1):
            if k - 2 < j:
                break
            if cuerpo[k - 1] < 0.8 * at[k - 1]:
                continue
            if lado > 0 and l[k] > h[k - 2]:
                zona, borde, es_fvg = (h[k - 2] + l[k]) / 2, h[k - 2], True
                break
            if lado < 0 and h[k] < l[k - 2]:
                zona, borde, es_fvg = (l[k - 2] + h[k]) / 2, l[k - 2], True
                break
        if zona is None:
            for k in range(despl - 1, j - 1, -1):
                if (c[k] - o[k]) * lado < 0:
                    zona = (h[k] + l[k]) / 2
                    borde = l[k] if lado > 0 else h[k]
                    break
        if zona is None:
            return None
        stop = (l[j:choch + 1].min() - 0.1 * at[j]) if lado > 0 else (h[j:choch + 1].max() + 0.1 * at[j])
        for k in range(choch + 1, min(n - 1, choch + 1 + self.v_ent)):
            if self.cierre_forzado is not None and (fechas[k] != fechas[j] or hr[k] >= self.cierre_forzado - 0.5):
                return None
            if lado > 0 and l[k] < stop or lado < 0 and h[k] > stop:
                return None
            toca = (l[k] <= zona and c[k] > o[k] and c[k] > borde) if lado > 0 else \
                   (h[k] >= zona and c[k] < o[k] and c[k] < borde)
            if toca:
                return k, zona, borde, es_fvg, choch, stop
        return None

    # ------------------------------------------------------------------ simulador
    def decisiones(self, m: pd.DataFrame) -> dict:
        cands = [x for x in self.candidatos(m) if x["score"] >= self.umbral]
        por_i: dict = {}
        for x in cands:
            por_i.setdefault(x["i"], x)
        cuenta: dict = {}
        cont: dict = {}
        out = {}
        for i in range(1, len(m)):
            cand = por_i.get(i)

            def fn(op, cand=cand):
                if op is not None:
                    cont[id(op)] = cont.get(id(op), 0) + 1
                    return Accion(salir=cont[id(op)] >= self.max_b)
                if cand is None or cuenta.get(cand["fecha"], 0) >= 2:
                    return Accion()
                cuenta[cand["fecha"]] = cuenta.get(cand["fecha"], 0) + 1
                return Accion(entrar=cand["lado"], stop_abs=cand["stop"], tp_r=2.0)
            out[i] = fn
        return out
