"""Simulador de la investigación de oro: costes, stops, swap y sin mirar al futuro."""
import pandas as pd

from research.oro import sim
from research.oro.sim import Accion, simular


def _h1(precios, inicio="2024-01-01 00:00"):
    idx = pd.date_range(inicio, periods=len(precios), freq="h")
    return pd.DataFrame([{"open": o, "high": h, "low": l, "close": c} for o, h, l, c in precios], index=idx)


class _Una:
    """Entra largo en la vela 1 (decidido al cierre de la 0) con stop a 10 y TP a 20."""
    def __init__(self, lado=1):
        self.lado = lado

    def decisiones(self, h1):
        return {1: lambda op: Accion(entrar=self.lado, stop_dist=10.0, tp_dist=20.0) if op is None else Accion()}


def test_largo_paga_spread_y_sale_en_tp():
    h1 = _h1([(100, 101, 99, 100), (100, 101, 99, 100), (100, 125, 99, 120)])
    op = simular(h1, _Una()).ops[0]
    assert op.entrada == 100 + sim.SPREAD + sim.SLIP and op.motivo == "tp"
    assert abs(op.r - 2.0) < 1e-9


def test_stop_primero_si_toca_ambos_y_gap():
    h1 = _h1([(100, 101, 99, 100), (100, 101, 99, 100), (100, 140, 50, 120)])
    op = simular(h1, _Una()).ops[0]
    assert op.motivo == "stop" and op.r < -1
    h1 = _h1([(100, 101, 99, 100), (100, 101, 99, 100), (80, 81, 79, 80)])      # gap por debajo del stop
    op = simular(h1, _Una()).ops[0]
    assert op.salida == 80 - sim.SLIP


def test_swap_largo_triple_miercoles():
    precios = [(100, 100.2, 99.8, 100)] * 30
    h1 = _h1(precios, inicio="2024-01-03 10:00")          # miércoles
    r = simular(h1, _Una())
    assert not r.ops                                        # sigue abierta: comprobamos el swap acumulado a mano
    class Cerrar(_Una):
        def decisiones(self, h1):
            d = super().decisiones(h1)
            d[len(h1) - 1] = lambda op: Accion(salir=True)
            return d
    op = simular(h1, Cerrar()).ops[0]
    assert abs(op.swap - 3 * sim.SWAP_LARGO) < 1e-9          # cruzó la medianoche del miércoles una vez


def test_corto_sale_al_ask():
    h1 = _h1([(100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 70, 75)])
    op = simular(h1, _Una(lado=-1)).ops[0]
    assert op.motivo == "tp" and abs(op.salida - (op.entrada - 20)) < 1e-9


def test_familias_no_miran_al_futuro():
    """Cambiar el FUTURO no puede cambiar las operaciones ya abiertas antes."""
    from research.oro.familias import FAMILIAS
    import numpy as np
    rng = np.random.default_rng(1)
    n = 24 * 400
    c = 1500 + np.cumsum(rng.normal(0, 2, n))
    idx = pd.date_range("2020-01-01", periods=n, freq="h")
    h1 = pd.DataFrame({"open": c, "high": c + 1.5, "low": c - 1.5, "close": c + rng.normal(0, .5, n)}, index=idx)
    corte = idx[n // 2]
    h1b = h1.copy()
    h1b.loc[h1b.index > corte, ["open", "high", "low", "close"]] *= 1.3
    for F in FAMILIAS:
        a = [(o.t_ent, o.lado) for o in simular(h1, F()).ops if o.t_ent <= corte]
        b = [(o.t_ent, o.lado) for o in simular(h1b, F()).ops if o.t_ent <= corte]
        assert a == b, F.nombre


def test_f6_smc_no_mira_al_futuro():
    import numpy as np
    from research.oro.familias import F6SMC
    rng = np.random.default_rng(7)
    n = 96 * 400
    c = 2000 + np.cumsum(rng.standard_t(2, n) * 1.2 + 0.02)
    idx = pd.date_range("2025-01-01", periods=n, freq="15min")
    h = c + np.abs(rng.normal(0, 1, n)); lo = c - np.abs(rng.normal(0, 1, n))
    m15 = pd.DataFrame({"open": np.r_[c[0], c[:-1]], "high": np.maximum(h, np.r_[c[0], c[:-1]]),
                        "low": np.minimum(lo, np.r_[c[0], c[:-1]]), "close": c}, index=idx)
    corte = idx[n // 2]
    b = m15.copy()
    b.loc[b.index > corte, ["open", "high", "low", "close"]] *= 1.2
    ca = [(x["t_senal"], x["lado"]) for x in F6SMC().candidatos(m15) if x["t_senal"] <= corte]
    cb = [(x["t_senal"], x["lado"]) for x in F6SMC().candidatos(b) if x["t_senal"] <= corte]
    assert ca == cb and len(ca) > 0


def test_r3_familias_no_miran_al_futuro():
    import numpy as np
    from research.instrumentos.familias_r3 import R1ReboteRegimen, R2Momentum60, R3DerivaSesion
    rng = np.random.default_rng(5)
    n = 24 * 700
    c = 1500 + np.cumsum(rng.normal(0.01, 2, n))
    idx = pd.date_range("2020-01-01", periods=n, freq="h")
    h1 = pd.DataFrame({"open": c, "high": c + 1.5, "low": c - 1.5, "close": c + rng.normal(0, .5, n)}, index=idx)
    corte = idx[n // 2]
    b = h1.copy()
    b.loc[b.index > corte, ["open", "high", "low", "close"]] *= 1.3
    for F in (R1ReboteRegimen, R2Momentum60, R3DerivaSesion):
        a = [(o.t_ent, o.lado) for o in simular(h1, F()).ops if o.t_ent <= corte]
        bb = [(o.t_ent, o.lado) for o in simular(b, F()).ops if o.t_ent <= corte]
        assert a == bb and len(a) > 0, F.nombre


def test_r4_no_mira_al_futuro_y_reproduce_la_senal():
    import numpy as np
    from research.instrumentos.familias_r3 import R4RupturaRetroceso
    rng = np.random.default_rng(11)
    n = 24 * 500
    c = 30000 + np.cumsum(rng.standard_t(2, n) * 60)
    idx = pd.date_range("2021-01-01", periods=n, freq="h")
    o = np.r_[c[0], c[:-1]]
    h1 = pd.DataFrame({"open": o, "high": np.maximum(o, c) + 20, "low": np.minimum(o, c) - 20, "close": c}, index=idx)
    corte = idx[n // 2]
    b = h1.copy()
    b.loc[b.index > corte, ["open", "high", "low", "close"]] *= 1.2
    ca = [(x["t_senal"], x["lado"]) for x in R4RupturaRetroceso().candidatos(h1) if x["t_senal"] <= corte]
    cb = [(x["t_senal"], x["lado"]) for x in R4RupturaRetroceso().candidatos(b) if x["t_senal"] <= corte]
    assert ca == cb and len(ca) > 0
