import numpy as np
import pandas as pd
import pytest

from mesa import estrategia_pa as pa
from research.pa.sim import CostesPA, simular


def _m15(seed=4, n=96 * 60):
    rng = np.random.default_rng(seed)
    c = 60000 + np.cumsum(rng.standard_t(3, n) * 60 + 2)
    idx = pd.date_range("2025-01-01", periods=n, freq="15min")
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + np.abs(rng.normal(0, 40, n)),
                         "low": np.minimum(o, c) - np.abs(rng.normal(0, 40, n)), "close": c}, index=idx)


def test_pa_no_mira_al_futuro():
    m = _m15()
    corte = m.index[len(m) * 2 // 3]
    b = m.copy()
    b.loc[b.index > corte, ["open", "high", "low", "close"]] *= 1.3
    fa = [(s.patron, s.t, s.lado, round(s.stop, 4)) for s in pa.detectar(m) if s.t <= corte]
    fb = [(s.patron, s.t, s.lado, round(s.stop, 4)) for s in pa.detectar(b) if s.t <= corte]
    assert fa == fb and len({x[0] for x in fa}) >= 3


def test_vivo_igual_que_investigacion():
    """La señal que el vivo ve en la última vela cerrada es la misma que detecta el backtest en esa vela."""
    m = _m15()
    todas = pa.detectar(m)
    for s in todas[-25:]:
        j = m.index.get_loc(s.t)
        viv = [x for x in pa.detectar(m.iloc[:j + 1], desde=j) if x.t == s.t]
        assert any(v.patron == s.patron and v.lado == s.lado and abs(v.stop - s.stop) < 1e-6 for v in viv)


def test_stop_minimo_1atr_y_tp_minimo_3_spreads():
    for s in pa.detectar(_m15()):
        assert abs(s.cierre - s.stop) >= s.atr - 1e-6 and (s.cierre - s.stop) * s.lado > 0
    assert pa.objetivo(100.0, 90.0, 1, 40.0) == 220.0           # 3×spread > 1.5 R
    assert pa.objetivo(1000.0, 700.0, 1, 40.0) == 1450.0        # 1.5 R


def test_sim_sl_primero_be_y_tiempo():
    idx = pd.date_range("2025-01-01", periods=60, freq="15min")
    base = np.full(60, 1000.0)
    ex = pd.DataFrame({"open": base, "high": base + 1, "low": base - 1, "close": base}, index=idx)
    s = pa.SenalPA("BL", 1, idx[0], 1000.0, 900.0, 50.0, "x")
    # vela 3 toca SL y TP a la vez -> SL primero
    e1 = ex.copy(); e1.iloc[3, [1, 2]] = [2000, 800]
    o = simular(e1, [(1, s)], CostesPA(0, 0))
    assert o[0].motivo == "stop" and o[0].r == pytest.approx(-1.0)
    # llega a +1R (vela 3), luego vuelve a la entrada -> sale en break-even
    e2 = ex.copy(); e2.iloc[3, 1] = 1101; e2.iloc[5, 2] = 990
    o = simular(e2, [(1, s)], CostesPA(0, 0))
    assert o[0].motivo == "be" and o[0].r == pytest.approx(0.0)
    # sin tocar nada: sale por tiempo a las 8 h (32 velas M15)
    o = simular(ex, [(1, s)], CostesPA(0, 0))
    assert o[0].motivo == "tiempo" and (o[0].t_sal - o[0].t_ent) == pd.Timedelta(hours=8)


def test_despliegue_por_defecto_sombra(monkeypatch, tmp_path):
    monkeypatch.setattr(pa, "DESPLIEGUE", tmp_path / "no.json")
    assert pa.despliegue()["estado"] == "SOMBRA" and pa.despliegue()["patrones"] == []


def test_tp_variante_pasa_el_esceptico_sin_relajarlo():
    """Opción 1: con rr_ef_min=1,52 el R:R efectivo (con spread) que calcula strategy.esceptico es >= 1,5."""
    from mesa.strategy import Propuesta, esceptico
    p = pa.ParamsPA(rr_ef_min=1.52)
    for lado, e, stop, sp in ((1, 90000.0, 89700.0, 40.0), (-1, 90000.0, 90250.0, 55.0), (1, 90000.0, 89100.0, 40.0)):
        tp = pa.objetivo(e, stop, lado, sp, p)
        pr = esceptico(Propuesta("COMPRA" if lado > 0 else "VENTA", e, stop, tp), sp, 80.0, 1.5, veto_tendencia=False)
        assert pr.accion != "ESPERAR" and pr.rr >= 1.5
    # sin la variante (TP 1,5 R nominal) el Escéptico lo veta: por eso hacía falta
    tp = pa.objetivo(90000.0, 89700.0, 1, 40.0, pa.ParamsPA())
    pr = esceptico(Propuesta("COMPRA", 90000.0, 89700.0, tp), 40.0, 80.0, 1.5, veto_tendencia=False)
    assert pr.accion == "ESPERAR"


def test_estados_que_operan():
    assert pa.ESTADOS_OPERA == ("ACTIVA", "EXPERIMENTAL")
    d = pa.despliegue()
    assert d["estado"] in ("ACTIVA", "EXPERIMENTAL", "SOMBRA") and set(d["patrones"]) <= set(pa.PATRONES)
