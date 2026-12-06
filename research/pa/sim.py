"""Simulador PA: velas BID, compra al ASK (+spread), SL primero dentro de la vela, break-even a 1 R (desde la vela
siguiente), salida por tiempo, swap por medianoche de servidor. Una posición por patrón a la vez, máx. N entradas/día."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from mesa.estrategia_pa import ParamsPA, objetivo


@dataclass
class CostesPA:
    spread: float = 40.0
    slip: float = 8.0
    swap_largo: float = 0.0      # precio por noche (negativo = cobro), a precio_ref
    swap_corto: float = 0.0
    precio_ref: float | None = None


@dataclass
class OpPA:
    patron: str
    lado: int
    t_ent: pd.Timestamp
    entrada: float
    stop: float
    tp: float
    riesgo: float
    t_sal: pd.Timestamp | None = None
    salida: float = 0.0
    swap: float = 0.0
    motivo: str = ""
    be: bool = False
    mfe: float = 0.0
    mae: float = 0.0

    @property
    def r(self) -> float:
        return ((self.salida - self.entrada) * self.lado + self.swap) / self.riesgo


def simular(ex: pd.DataFrame, entradas: list[tuple[int, object]], cost: CostesPA, p: ParamsPA = ParamsPA(),
            max_dia: int = 6) -> list[OpPA]:
    """ex: velas de ejecución (M15 o M5). entradas: (índice de la vela de ejecución en cuya APERTURA se entra, señal)."""
    o, hi, lo, cl = (ex[x].to_numpy(dtype=float) for x in ("open", "high", "low", "close"))
    idx = ex.index
    por_i: dict[int, list] = {}
    for i, s in entradas:
        if 0 < i < len(ex):
            por_i.setdefault(i, []).append(s)
    ops: list[OpPA] = []
    pos: OpPA | None = None
    cuenta: dict = {}
    sp, sl_ = cost.spread, cost.slip
    max_t = pd.Timedelta(hours=p.max_horas)

    def cerrar(px, i, motivo):
        nonlocal pos
        pos.salida, pos.t_sal, pos.motivo = px, idx[i], motivo
        ops.append(pos)
        pos = None

    for i in range(1, len(ex)):
        if pos is not None and idx[i].date() != idx[i - 1].date():
            esc = cl[i - 1] / cost.precio_ref if cost.precio_ref else 1.0
            pos.swap += min(cost.swap_largo if pos.lado > 0 else cost.swap_corto, 0.0) * esc
        if pos is not None and idx[i] - pos.t_ent >= max_t:
            cerrar(o[i] if pos.lado > 0 else o[i] + sp, i, "tiempo")
        if pos is None and i in por_i:
            d = idx[i].date()
            if cuenta.get(d, 0) < max_dia:
                s = por_i[i][0]
                lado = s.lado
                ent = o[i] + sp + sl_ if lado > 0 else o[i] - sl_
                riesgo = (ent - s.stop) * lado
                if riesgo > 0:
                    pos = OpPA(s.patron, lado, idx[i], ent, s.stop, objetivo(ent, s.stop, lado, sp, p), riesgo)
                    cuenta[d] = cuenta.get(d, 0) + 1
        if pos is None:
            continue
        # SL primero; luego TP; luego activar break-even (vale desde la vela siguiente)
        if pos.lado > 0:
            pos.mae = max(pos.mae, (pos.entrada - lo[i]) / pos.riesgo)
            pos.mfe = max(pos.mfe, (hi[i] - pos.entrada) / pos.riesgo)
            if lo[i] <= pos.stop:
                cerrar(min(o[i], pos.stop) - sl_, i, "be" if pos.be else "stop")
            elif hi[i] >= pos.tp:
                cerrar(pos.tp, i, "tp")
            elif not pos.be and hi[i] >= pos.entrada + p.be_r * pos.riesgo:
                pos.stop, pos.be = pos.entrada, True
        else:
            pos.mae = max(pos.mae, (hi[i] + sp - pos.entrada) / pos.riesgo)
            pos.mfe = max(pos.mfe, (pos.entrada - lo[i] - sp) / pos.riesgo)
            if hi[i] + sp >= pos.stop:
                cerrar(max(o[i] + sp, pos.stop) + sl_, i, "be" if pos.be else "stop")
            elif lo[i] + sp <= pos.tp:
                cerrar(pos.tp, i, "tp")
            elif not pos.be and lo[i] + sp <= pos.entrada - p.be_r * pos.riesgo:
                pos.stop, pos.be = pos.entrada, True
    return ops


def tabla(ops: list[OpPA]) -> pd.DataFrame:
    if not ops:
        return pd.DataFrame(columns=["patron", "lado", "t", "r", "motivo", "mfe", "mae"])
    return pd.DataFrame([{"patron": x.patron, "lado": x.lado, "t": x.t_ent, "r": x.r, "motivo": x.motivo,
                          "mfe": x.mfe, "mae": x.mae} for x in ops])


def metricas(t: pd.DataFrame, dias: float, riesgo_pct: float = 0.10) -> dict:
    r = t.r.to_numpy(dtype=float) if len(t) else np.array([])
    if len(r) == 0:
        return {"n": 0, "ops_dia": 0.0, "pf": 0.0, "win": 0.0, "exp_r": 0.0, "neto_r": 0.0, "dd_r": 0.0, "dd_pct": 0.0,
                "peor_mes_r": 0.0, "t": 0.0}
    g, p_ = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())
    mes = t.assign(m=pd.to_datetime(t.t).dt.to_period("M")).groupby("m").r.sum()
    sd = r.std(ddof=1) if len(r) > 1 else 0.0
    return {"n": int(len(r)), "ops_dia": round(len(r) / dias, 2), "pf": round(float(g / p_), 2) if p_ > 0 else 99.0,
            "win": round(float((r > 0).mean() * 100), 1), "exp_r": round(float(r.mean()), 3),
            "neto_r": round(float(r.sum()), 1), "dd_r": round(dd, 1), "dd_pct": round(dd * riesgo_pct, 2),
            "peor_mes_r": round(float(mes.min()), 1), "peor_mes": str(mes.idxmin()),
            "t": round(float(r.mean() / sd * np.sqrt(len(r))), 2) if sd > 0 else 0.0}
