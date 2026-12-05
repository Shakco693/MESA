import numpy as np
import pandas as pd
import pytest

from mesa.backtest import run
from mesa.indicators import atr, donchian, resample
from mesa.strategy import Graficos, Params, Propuesta, Radar, esceptico, proponer


def serie(precios, start="2026-01-01", rng=50.0):
    idx = pd.date_range(start, periods=len(precios), freq="h")
    c = np.asarray(precios, dtype=float)
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + rng, "low": np.minimum(o, c) - rng, "close": c}, index=idx)


def radar(**kw):
    base = dict(precio=50_000, atr=500, tend_h1=1, tend_h4=1, tend_d1=1, ext_atr=1.0, atr_h4=1000,
                ema_h4=1, cruce_h4=1, pullback_h1=0)
    base.update(kw)
    return Radar(**base)


def graf(**kw):
    base = dict(dc_alto=49_900, dc_bajo=48_000, ruptura=1, bb_sup=50_100, bb_inf=48_500,
                bb_expansion=True, estructura=1, soporte=49_000, resistencia=51_000)
    base.update(kw)
    return Graficos(**base)


# ------------------------------------------------------------ indicadores
def test_donchian_excluye_vela_actual():
    df = serie([100, 101, 102, 150])
    hi, _ = donchian(df, 3)
    assert hi.iloc[-1] == df["high"].iloc[:3].max()     # no incluye el 150


def test_atr_positivo():
    df = serie(np.linspace(100, 200, 50))
    assert (atr(df, 14).dropna() > 0).all()


def test_resample_h4():
    df = serie(range(8))
    h4 = resample(df, "4h")
    assert len(h4) == 2 and h4["open"].iloc[1] == df["open"].iloc[4] and h4["close"].iloc[1] == df["close"].iloc[7]


# --------------------------------------------------------------- propuesta
def test_compra_sl_tp_atr_h4():
    p = Params(familia="ema_h4", atr_tf="H4", sl_atr=1.5, tp_atr=3.0)
    pr = proponer(radar(), graf(), p)
    assert pr.accion == "COMPRA"
    assert pr.sl == pytest.approx(50_000 - 1500) and pr.tp == pytest.approx(50_000 + 3000)
    assert pr.confianza >= 70


def test_venta_simetrica():
    p = Params(familia="ema_h4", atr_tf="H4")
    pr = proponer(radar(cruce_h4=-1, tend_h4=-1, tend_d1=-1, tend_h1=-1, ema_h4=-1, ext_atr=-1), graf(estructura=-1), p)
    assert pr.accion == "VENTA" and pr.sl > pr.entrada > pr.tp


def test_sin_gatillo_espera():
    assert proponer(radar(cruce_h4=0), graf(), Params(familia="ema_h4")).accion == "ESPERAR"
    assert proponer(radar(), graf(ruptura=0), Params(familia="donchian_h1")).accion == "ESPERAR"


def test_persecucion_baja_confianza():
    p = Params(familia="ema_h4", atr_tf="H4")
    a = proponer(radar(ext_atr=1.0), graf(), p).confianza
    b = proponer(radar(ext_atr=4.0), graf(), p).confianza
    assert b == a - 20


# --------------------------------------------------------------- escéptico
def _prop():
    return proponer(radar(), graf(), Params(familia="ema_h4", atr_tf="H4"))


def test_esceptico_pasa():
    pr = esceptico(_prop(), 40.0)
    assert pr.accion == "COMPRA" and not pr.vetos and pr.rr >= 1.5


@pytest.mark.parametrize("kw,frag", [
    (dict(spread_usd=81.0), "spread"),
    (dict(spread_usd=40.0, noticia_alto_impacto=True), "noticia"),
])
def test_esceptico_vetos(kw, frag):
    pr = esceptico(_prop(), **kw)
    assert pr.accion == "ESPERAR" and any(frag in v for v in pr.vetos)


def test_esceptico_contra_tendencia():
    pr = proponer(radar(tend_d1=-1), graf(), Params(familia="ema_h4", atr_tf="H4"))
    pr = esceptico(pr, 40.0)
    assert pr.accion == "ESPERAR" and any("contra tendencia" in v for v in pr.vetos)


def test_esceptico_rr_bajo():
    pr = Propuesta("COMPRA", entrada=50_000, sl=49_000, tp=51_400, confianza=80, radar=radar())
    pr = esceptico(pr, 40.0)     # premio 1360 / riesgo 1040 = 1.31
    assert pr.accion == "ESPERAR" and any("R:R" in v for v in pr.vetos)


# --------------------------------------------------------------- backtest
def test_backtest_sl_primero_si_ambos_en_misma_vela(monkeypatch):
    """Si SL y TP están dentro de la misma vela se asume SL (conservador)."""
    import mesa.backtest as bt

    n = 1000
    df = serie(np.full(n, 50_000.0), rng=10.0)
    calls = {"n": 0}

    def fake(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            return Propuesta("COMPRA", entrada=50_000, sl=49_000, tp=52_000, confianza=90)
        return Propuesta("ESPERAR")

    monkeypatch.setattr(bt, "analizar", fake)
    # vela gigante después de la entrada que toca SL y TP
    i = df.index.get_indexer([df.index[900]])[0]
    big = df.index[i + 3]
    df.loc[big, ["high", "low"]] = [53_000, 48_000]
    res = run(df, warmup=900, hora_ini=0, hora_fin=23)
    assert res.trades and res.trades[0].motivo == "SL" and res.trades[0].r == pytest.approx(-1.0)


def test_backtest_spread_se_paga(monkeypatch):
    import mesa.backtest as bt

    df = serie(np.full(1000, 50_000.0), rng=10.0)
    calls = {"n": 0}

    def fake(*a, **k):
        calls["n"] += 1
        return Propuesta("COMPRA", entrada=50_000, sl=49_000, tp=52_000, confianza=90) if calls["n"] == 1 else Propuesta("ESPERAR")

    monkeypatch.setattr(bt, "analizar", fake)
    df.loc[df.index[905], "high"] = 52_100      # TP en bid
    res = run(df, warmup=900, hora_ini=0, hora_fin=23, spread=40.0)
    t = res.trades[0]
    assert t.entrada == pytest.approx(50_040) and t.motivo == "TP"
    assert t.r == pytest.approx(2.0)            # distancias en ATR conservadas desde el precio de entrada


def test_backtest_respeta_max_ops_dia(monkeypatch):
    import mesa.backtest as bt

    df = serie(np.full(1100, 50_000.0), rng=10.0)
    # cada señal pierde de inmediato: la vela siguiente toca el SL
    df["low"] = 48_000.0
    monkeypatch.setattr(bt, "analizar", lambda *a, **k: Propuesta("COMPRA", entrada=50_000, sl=49_000, tp=52_000, confianza=90))
    res = run(df, warmup=900, hora_ini=0, hora_fin=23)
    por_dia = pd.Series([bt.server_to_local(t.t_entrada).date() for t in res.trades]).value_counts()
    assert por_dia.max() <= 3
