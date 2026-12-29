import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mesa import estrategia_agil as agil


def _bars(closes, freq="15min", wick=1.0):
    closes = np.asarray(closes, dtype=float)
    opens = np.r_[closes[0], closes[:-1]]
    return pd.DataFrame(
        {
            "open": opens,
            "high": np.maximum(opens, closes) + wick,
            "low": np.minimum(opens, closes) - wick,
            "close": closes,
        },
        index=pd.date_range("2026-12-20", periods=len(closes), freq=freq, tz="UTC"),
    )


def _sell_case(lower_support):
    h1 = _bars(1800.0 - 4.0 * np.arange(80), freq="1h", wick=3.0)
    closes = [1540.0] * 80
    m = _bars(closes, wick=0.2)
    # Rango previo: el soporte inferior decide si la venta cae cerca del minimo.
    m.iloc[-10:-1, m.columns.get_loc("low")] = lower_support
    m.iloc[-10:-1, m.columns.get_loc("high")] = 1546.0
    ema20 = float(m["close"].ewm(span=20, adjust=False).mean().iloc[-2])
    m.iloc[-1] = [ema20 + 1.0, ema20 + 1.2, ema20 - 3.2, ema20 - 3.0]
    # Fila previa dentro del canal para que la señal sea PULLBACK o RUPTURA.
    return m, h1


def test_eth_no_vende_en_parte_baja_del_rango():
    m, h1 = _sell_case(lower_support=1536.0)
    sig, motivo = agil.evaluar(m, h1, float(m.close.iloc[-1]), 0.5, "ETHUSD", set(), tend_h4=-1)
    assert sig is None
    assert "venta cerca del minimo" in motivo


def test_eth_vende_con_espacio_sobre_el_soporte():
    m, h1 = _sell_case(lower_support=1510.0)
    sig, motivo = agil.evaluar(m, h1, float(m.close.iloc[-1]), 0.5, "ETHUSD", set(), tend_h4=-1)
    assert sig is not None, motivo
    assert sig.lado == -1
    assert sig.atr_h1 > 0
    assert (sig.entrada - sig.tp) / (sig.stop - sig.entrada) == pytest.approx(agil.CRIPTO_RR_OBJETIVO)


@pytest.mark.parametrize("sym", ["BTCUSD", "GOLD"])
def test_filtro_ubicacion_no_cambia_otros_instrumentos(sym):
    m, h1 = _sell_case(lower_support=1536.0)
    sig, motivo = agil.evaluar(m, h1, float(m.close.iloc[-1]), 0.5, sym, set(), tend_h4=-1)
    assert sig is not None, motivo
    assert sig.lado == -1


def _recovery_case():
    # Caida larga y recuperacion reciente: EMA20 H1 sigue debajo de EMA50.
    h = [1800.0 - 3.0 * i for i in range(110)]
    for _ in range(10):
        h.append(h[-1] + 7.0)
    h1 = _bars(h, freq="1h", wick=2.0)
    c = [1480.0 + 0.7 * i for i in range(80)]
    m = _bars(c, wick=0.5)
    e20 = float(m["close"].ewm(span=20, adjust=False).mean().iloc[-2])
    m.iloc[-1] = [e20 - 0.2, e20 + 2.2, e20 - 0.5, e20 + 2.0]
    return m, h1


def test_eth_compra_recuperacion_con_ema_h1_rezagada():
    m, h1 = _recovery_case()
    from mesa.indicators import ema
    assert ema(h1.close, 20).iloc[-1] < ema(h1.close, 50).iloc[-1]
    sig, motivo = agil.evaluar(m, h1, float(m.close.iloc[-1]), 2.5, "ETHUSD", set(), tend_h4=1)
    assert sig is not None, motivo
    assert sig.lado == 1
    assert sig.motivo.startswith("recuperacion alcista ETHUSD")
    assert sig.calidad == agil.CALIDAD_ESTANDAR
    assert sig.atr_h1 > 0
    assert sig.stop < sig.entrada < sig.tp
    assert (sig.tp - sig.entrada) / (sig.entrada - sig.stop) == pytest.approx(agil.CRIPTO_RR_OBJETIVO)


@pytest.mark.parametrize("caso", ["h4", "usada", "btc", "tarde", "h1_sin_recuperar"])
def test_eth_recuperacion_respeta_condiciones(caso):
    m, h1 = _recovery_case()
    sym = "ETHUSD"
    usadas = set()
    h4 = 1
    px = float(m.close.iloc[-1])
    if caso == "h4":
        h4 = -1
    elif caso == "usada":
        usadas = {f"ETHUSD|{m.index[-1]}"}
    elif caso == "btc":
        sym = "BTCUSD"
    elif caso == "tarde":
        px += 20.0
    elif caso == "h1_sin_recuperar":
        h1 = _bars(1800.0 - 3.0 * np.arange(120), freq="1h", wick=2.0)
    sig, motivo = agil.evaluar(m, h1, px, 2.5, sym, usadas, tend_h4=h4)
    if caso == "btc":
        assert sig is None or not sig.motivo.startswith("recuperacion alcista ETHUSD")
        assert sig is None or sig.lado != 1
    else:
        assert sig is None, motivo


def test_replay_ventas_eth_28_dic():
    data = json.loads((Path(__file__).parent / "fixtures" / "eth_20261228_ventas.json").read_text(encoding="utf-8"))
    # El archivo contiene las velas cerradas anteriores a cada entrada.
    for caso in data:
        frames = {}
        for tf in ("M15", "H1"):
            df = pd.DataFrame(caso[tf], columns=["time", "open", "high", "low", "close"])
            df.index = pd.to_datetime(df.pop("time"), unit="ms", utc=True)
            frames[tf] = df
        m, h1 = frames["M15"], frames["H1"]
        sig, motivo = agil.evaluar(m, h1, float(m.close.iloc[-1]), 2.5, "ETHUSD", set(), tend_h4=0)
        if caso["nombre"] == "20:15":
            assert sig is None and "venta cerca del minimo" in motivo
        elif caso["nombre"] == "20:30":
            assert sig is not None and sig.lado == 1, motivo
            assert sig.motivo.startswith("recuperacion alcista ETHUSD")
        else:
            # El trade de la mañana se cerró por pérdida de estado, ya corregida en otro commit.
            assert sig is not None and sig.lado == -1, motivo
