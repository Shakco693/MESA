import numpy as np
import pandas as pd
import pytest

from research.ilms.estrategia import ILMSPA


def _m15(seed=7, n=96 * 300):
    rng = np.random.default_rng(seed)
    c = 2000 + np.cumsum(rng.standard_t(2, n) * 1.2)
    idx = pd.date_range("2025-01-01", periods=n, freq="15min")
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + np.abs(rng.normal(0, 1, n))
    lo = np.minimum(o, c) - np.abs(rng.normal(0, 1, n))
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c}, index=idx)


@pytest.mark.parametrize("sym", ["GOLD", "US100Cash", "BTCUSD"])
def test_ilms_no_mira_al_futuro(sym):
    m = _m15()
    corte = m.index[len(m) // 2]
    b = m.copy()
    b.loc[b.index > corte, ["open", "high", "low", "close"]] *= 1.2
    ca = [(x["t_senal"], x["lado"], x["score"], x["stop"]) for x in ILMSPA(sym).candidatos(m) if x["t_senal"] <= corte]
    cb = [(x["t_senal"], x["lado"], x["score"], x["stop"]) for x in ILMSPA(sym).candidatos(b) if x["t_senal"] <= corte]
    assert ca == cb and len(ca) > 0


def test_ilms_score_y_riesgo():
    m = _m15(3)
    for x in ILMSPA("GOLD").candidatos(m):
        assert 65 <= x["score"] <= 100
        assert (m.close.loc[x["t_senal"]] - x["stop"]) * x["lado"] > 0     # SL del lado correcto
