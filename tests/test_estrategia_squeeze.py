"""Pruebas unitarias e integración para la estrategia SQUEEZE_H1 (BTCUSD y ETHUSD)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mesa import atribucion, estrategia_squeeze as sqz, runner
from mesa.config import Settings, load_settings
from mesa.journal import Estado
from mesa.strategy import Propuesta


def _velas_comprimidas(
    n: int = 120,
    base: float = 50_000.0,
    amp_alta: float = 600.0,
    amp_baja: float = 40.0,
    n_comp: int = 25,
) -> pd.DataFrame:
    """Genera serie H1 con volatilidad amplia previa y compresión Bollinger en las últimas velas."""
    idx = pd.date_range("2026-12-01 00:00", periods=n, freq="h")
    closes = []
    opens = []
    highs = []
    lows = []
    for i in range(n):
        if i < n - n_comp:
            # Oscilación amplia para elevar la mediana de 50 velas del BB width
            osc = amp_alta * (1.0 if i % 4 in (0, 1) else -1.0)
            c = base + osc
            o = base + (osc * 0.5)
            h = max(o, c) + amp_alta * 0.35
            l = min(o, c) - amp_alta * 0.35
        else:
            # Compresión estrecha (BB width muy debajo de su mediana de 50 velas)
            osc = (amp_baja * 0.25) * (1.0 if i % 2 == 0 else -1.0)
            c = base + osc
            o = base - osc * 0.5
            h = max(o, c) + amp_baja * 0.5
            l = min(o, c) - amp_baja * 0.5
        opens.append(o)
        highs.append(h)
        lows.append(l)
        closes.append(c)
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)


def test_compra_valida_tras_compresion_bb_y_ruptura_donchian12():
    df = _velas_comprimidas(120, base=50_000.0)
    max_prev = float(df["high"].iloc[-13:-1].max())
    df.iloc[-1, df.columns.get_loc("open")] = max_prev - 10.0
    df.iloc[-1, df.columns.get_loc("close")] = max_prev + 40.0
    df.iloc[-1, df.columns.get_loc("high")] = max_prev + 50.0
    df.iloc[-1, df.columns.get_loc("low")] = max_prev - 15.0

    sig, mot = sqz.evaluar(df, spread_px=30.0, simbolo="BTCUSD", usadas=set())
    assert sig is not None, mot
    assert sig.lado == 1
    assert sig.simbolo == "BTCUSD"
    assert sig.entrada == pytest.approx(max_prev + 40.0)
    assert sig.bb_width < sig.bb_width_med
    assert sig.stop < sig.entrada
    assert sig.tp > sig.entrada
    assert (sig.tp - sig.entrada) / (sig.entrada - sig.stop) == pytest.approx(12.0, rel=1e-3)
    assert not runner.veta_tendencia(sqz.FAMILIA)


def test_venta_valida_tras_compresion_bb_y_ruptura_donchian12():
    df = _velas_comprimidas(120, base=1_600.0, amp_alta=40.0, amp_baja=2.5)
    min_prev = float(df["low"].iloc[-13:-1].min())
    df.iloc[-1, df.columns.get_loc("open")] = min_prev + 1.0
    df.iloc[-1, df.columns.get_loc("close")] = min_prev - 4.0
    df.iloc[-1, df.columns.get_loc("low")] = min_prev - 5.0
    df.iloc[-1, df.columns.get_loc("high")] = min_prev + 1.5

    sig, mot = sqz.evaluar(df, spread_px=2.5, simbolo="ETHUSD", usadas=set())
    assert sig is not None, mot
    assert sig.lado == -1
    assert sig.simbolo == "ETHUSD"
    assert sig.bb_width < sig.bb_width_med
    assert sig.stop > sig.entrada
    assert sig.tp < sig.entrada
    assert (sig.entrada - sig.tp) / (sig.stop - sig.entrada) == pytest.approx(12.0, rel=1e-3)


def test_rechaza_sin_compresion_bb():
    # Volatilidad en expansión reciente (BB width actual >= mediana 50)
    df = _velas_comprimidas(120, base=50_000.0, amp_alta=40.0, amp_baja=500.0, n_comp=25)
    max_prev = float(df["high"].iloc[-13:-1].max())
    df.iloc[-1, df.columns.get_loc("open")] = max_prev - 10.0
    df.iloc[-1, df.columns.get_loc("close")] = max_prev + 40.0
    df.iloc[-1, df.columns.get_loc("high")] = max_prev + 50.0

    sig, mot = sqz.evaluar(df, spread_px=30.0, simbolo="BTCUSD")
    assert sig is None
    assert "sin compresión BB" in mot


def test_rechaza_vela_en_direccion_opuesta_a_ruptura():
    df = _velas_comprimidas(120, base=50_000.0)
    max_prev = float(df["high"].iloc[-13:-1].max())
    # Cierre arriba del canal, pero open > close (vela bajista): no dispara COMPRA
    df.iloc[-1, df.columns.get_loc("open")] = max_prev + 60.0
    df.iloc[-1, df.columns.get_loc("close")] = max_prev + 40.0
    df.iloc[-1, df.columns.get_loc("high")] = max_prev + 65.0

    sig, mot = sqz.evaluar(df, spread_px=30.0, simbolo="BTCUSD")
    assert sig is None
    assert "sin ruptura" in mot


def test_rechaza_anti_chase_mayor_a_2_atr():
    df = _velas_comprimidas(120, base=50_000.0)
    max_prev = float(df["high"].iloc[-13:-1].max())
    a = sqz.atr(df, 14)
    # Exceso > 2.0 ATR H1
    df.iloc[-1, df.columns.get_loc("open")] = max_prev - 5.0
    df.iloc[-1, df.columns.get_loc("close")] = max_prev + 3.5 * a
    df.iloc[-1, df.columns.get_loc("high")] = max_prev + 3.6 * a

    sig, mot = sqz.evaluar(df, spread_px=30.0, simbolo="BTCUSD")
    assert sig is None
    assert "anti-chase" in mot


def test_piso_sl_al_menos_4x_spread_sin_bloquear_spread_normal():
    df = _velas_comprimidas(120, base=50_000.0, amp_alta=200.0, amp_baja=20.0, n_comp=30)
    max_prev = float(df["high"].iloc[-13:-1].max())
    df.iloc[-1, df.columns.get_loc("open")] = max_prev - 5.0
    df.iloc[-1, df.columns.get_loc("close")] = max_prev + 20.0
    df.iloc[-1, df.columns.get_loc("high")] = max_prev + 25.0

    # Spread alto tal que 4 * spread > 2.2 * ATR: no bloquea, sino que aplica piso SL = 4 * spread
    spread_grande = 100.0
    sig, mot = sqz.evaluar(df, spread_px=spread_grande, simbolo="BTCUSD")
    assert sig is not None, mot
    assert sig.dist_sl >= 4.0 * spread_grande - 1e-9
    assert sig.dist_sl == pytest.approx(max(2.2 * sig.atr, 4.0 * spread_grande))
    assert sig.entrada - sig.stop == pytest.approx(sig.dist_sl)
    assert sig.tp - sig.entrada == pytest.approx(12.0 * sig.dist_sl)


def test_alcance_de_simbolos_solo_btcusd_y_ethusd():
    df = _velas_comprimidas(120, base=3_000.0, amp_alta=30.0, amp_baja=2.0)
    for sym in ("GOLD", "US100Cash", "EURUSD"):
        sig, mot = sqz.evaluar(df, spread_px=0.5, simbolo=sym)
        assert sig is None
        assert "fuera de SQUEEZE_H1" in mot


def test_cero_lookahead_y_una_senal_un_trade():
    df = _velas_comprimidas(120, base=50_000.0)
    max_prev = float(df["high"].iloc[-13:-1].max())
    df.iloc[-1, df.columns.get_loc("open")] = max_prev - 10.0
    df.iloc[-1, df.columns.get_loc("close")] = max_prev + 40.0
    df.iloc[-1, df.columns.get_loc("high")] = max_prev + 50.0

    sig1, _ = sqz.evaluar(df, spread_px=30.0, simbolo="BTCUSD", usadas=set())
    assert sig1 is not None

    # Añadir velas futuras y recortar de nuevo al mismo instante produce exactamente la misma señal
    df_ext = pd.concat([df, df.iloc[-5:].copy()])
    df_ext.index = pd.date_range("2026-12-01 00:00", periods=len(df_ext), freq="h")
    sig_recortada, _ = sqz.evaluar(df_ext.iloc[:len(df)], spread_px=30.0, simbolo="BTCUSD", usadas=set())
    assert sig_recortada is not None
    assert sig_recortada.entrada == pytest.approx(sig1.entrada)
    assert sig_recortada.stop == pytest.approx(sig1.stop)
    assert sig_recortada.bb_width == pytest.approx(sig1.bb_width)

    # 1 señal = 1 trade (usadas bloquea reevaluación de la misma vela)
    usadas = {f"BTCUSD|{sig1.t}"}
    sig_dup, mot_dup = sqz.evaluar(df, spread_px=30.0, simbolo="BTCUSD", usadas=usadas)
    assert sig_dup is None and "1 señal = 1 trade" in mot_dup


def test_gestion_be_15r_trailing_55_atr_monotonico_y_max_hold_168h():
    # Entrada BUY 50000, ATR=100, dist_sl=220 (2.2 ATR), SL inicial=49780
    # 1) Antes de +1.5R (+330) y con trailing por debajo del SL actual -> no mueve
    sl1, ev1 = sqz.calcular_stop_gestion(50_000.0, 1, 100.0, 220.0, 49_780.0, 50_200.0)
    assert sl1 is None and ev1 == ""

    # 2) Alcanza +1.5R (50330) -> mueve a BE (+0.10R = 50022)
    sl2, ev2 = sqz.calcular_stop_gestion(50_000.0, 1, 100.0, 220.0, 49_780.0, 50_330.0)
    assert sl2 == pytest.approx(50_022.0)
    assert ev2 == "BE"

    # 3) Runner sube a 51000 -> trailing 5.5 ATR H1 = 51000 - 550 = 50450 > BE
    sl3, ev3 = sqz.calcular_stop_gestion(50_000.0, 1, 100.0, 220.0, sl2, 51_000.0)
    assert sl3 == pytest.approx(50_450.0)
    assert "TRAIL" in ev3

    # 4) Monotónico: si mejor_precio no supera el trail actual, nunca retrocede SL
    sl4, _ = sqz.calcular_stop_gestion(50_000.0, 1, 100.0, 220.0, sl3, 50_800.0)
    assert sl4 is None

    # 5) SELL: BE +1.5R (-0.10R) y Trail 5.5 ATR
    sl_s_be, ev_s = sqz.calcular_stop_gestion(1_600.0, -1, 10.0, 22.0, 1_622.0, 1_567.0)
    assert sl_s_be == pytest.approx(1_597.8)
    assert ev_s == "BE"
    sl_s_tr, _ = sqz.calcular_stop_gestion(1_600.0, -1, 10.0, 22.0, sl_s_be, 1_500.0)
    assert sl_s_tr == pytest.approx(1_555.0)

    # 6) Max hold 168 h
    t0 = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    assert not sqz.expiro_tiempo(t0, t0 + timedelta(hours=167, minutes=59))
    assert sqz.expiro_tiempo(t0, t0 + timedelta(hours=168))


def test_integracion_runner_no_duplica_si_otra_familia_ya_disparo_y_atribucion(tmp_path, monkeypatch):
    monkeypatch.setattr(sqz, "SIMBOLOS_PAUSADOS", ())      # el cableado, para el día que se reactive (ADR-0028)
    df = _velas_comprimidas(120, base=50_000.0)
    max_prev = float(df["high"].iloc[-13:-1].max())
    df.iloc[-1, df.columns.get_loc("open")] = max_prev - 10.0
    df.iloc[-1, df.columns.get_loc("close")] = max_prev + 40.0
    df.iloc[-1, df.columns.get_loc("high")] = max_prev + 50.0

    est = Estado(tmp_path / "estado.json")
    s = Settings()
    mt_fake = SimpleNamespace(symbol="BTCUSD", posiciones_propias=lambda: [])

    # Caso A: MOM_H1 ya propuso COMPRA en la misma vela -> SQUEEZE_H1 cede y NO duplica
    prop_mom = Propuesta("COMPRA", 50_100.0, 49_800.0, 53_700.0, 80, 12.0, ["MOM_H1"], [], None, None)
    fila_a = {}
    p_out, ori_out, gat_out = runner._sqz_en_esceptico(
        s, mt_fake, est, df, prop_mom, "MOM_H1", "mom", 30.0, fila_a, simulacro=False
    )
    assert ori_out == "MOM_H1"
    assert p_out is prop_mom
    assert "otra familia tiene prioridad" in fila_a.get("sqz", "")

    # Caso B: sin otra señal (ESPERAR) -> SQUEEZE_H1 propone la operación
    est2 = Estado(tmp_path / "estado2.json")
    prop_esp = Propuesta("ESPERAR", confianza=0, motivos=[], radar=None, graficos=None)
    fila_b = {}
    p_sqz, ori_sqz, _ = runner._sqz_en_esceptico(
        s, mt_fake, est2, df, prop_esp, "CONSENSO", "", 30.0, fila_b, simulacro=False
    )
    assert ori_sqz == sqz.FAMILIA
    assert p_sqz.accion == "COMPRA"
    assert fila_b.get("sqz_t") == str(df.index[-1])
    assert float(fila_b.get("sqz_atr", 0.0)) > 0

    # Atribución reconoce comentario mesa_sqz y nombre SQUEEZE_H1
    assert atribucion.clasificar_estrategia(comentario="mesa_sqz") == "SQUEEZE_H1"
    assert atribucion.clasificar_estrategia(estrategia="SQUEEZE_H1") == "SQUEEZE_H1"



def _velas_h4_tendencia(direccion: int, n: int = 120) -> pd.DataFrame:
    idx = pd.date_range("2026-10-01 00:00", periods=n, freq="4h")
    if direccion == 0:
        c = [50_000.0 + (40.0 if i % 2 == 0 else -40.0) for i in range(n)]
        o = [50_000.0 for _ in range(n)]
        h = [x + 60.0 for x in c]
        l = [x - 60.0 for x in c]
    else:
        step = 180.0 * direccion
        c = [50_000.0 + i * step for i in range(n)]
        o = [x - step * 0.6 for x in c]
        h = [max(oi, ci) + 40.0 for oi, ci in zip(o, c)]
        l = [min(oi, ci) - 40.0 for oi, ci in zip(o, c)]
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c}, index=idx)


def test_direccion_h4_clasifica_tendencia_y_lateral():
    d_up, adx_up = sqz.direccion_h4(_velas_h4_tendencia(1))
    d_dn, adx_dn = sqz.direccion_h4(_velas_h4_tendencia(-1))
    d_lat, adx_lat = sqz.direccion_h4(_velas_h4_tendencia(0))
    d_none, adx_none = sqz.direccion_h4(None)
    assert d_up == 1 and adx_up >= 20.0
    assert d_dn == -1 and adx_dn >= 20.0
    assert d_lat == 0 and adx_lat < 20.0
    assert d_none == 0 and adx_none == 0.0


def test_squeeze_veta_compra_contratendencia_h4_pero_permite_lateral_y_alineada():
    h1 = _velas_comprimidas()
    max_prev = float(h1["high"].iloc[-13:-1].max())
    h1.iloc[-1, h1.columns.get_loc("open")] = max_prev - 10.0
    h1.iloc[-1, h1.columns.get_loc("close")] = max_prev + 80.0
    h1.iloc[-1, h1.columns.get_loc("high")] = max_prev + 90.0
    h1.iloc[-1, h1.columns.get_loc("low")] = max_prev - 20.0

    sig_ctr, mot_ctr = sqz.evaluar(h1, 30.0, "BTCUSD", h4=_velas_h4_tendencia(-1))
    assert sig_ctr is None
    assert "contratendencia H4" in mot_ctr

    sig_lat, _ = sqz.evaluar(h1, 30.0, "BTCUSD", h4=_velas_h4_tendencia(0))
    assert sig_lat is not None and sig_lat.lado == 1

    sig_al, _ = sqz.evaluar(h1, 30.0, "BTCUSD", h4=_velas_h4_tendencia(1))
    assert sig_al is not None and sig_al.lado == 1

    sig_off, _ = sqz.evaluar(
        h1, 30.0, "BTCUSD",
        p=sqz.ParamsSQZ(bloquear_contratendencia_h4=False),
        h4=_velas_h4_tendencia(-1),
    )
    assert sig_off is not None and sig_off.lado == 1


def test_squeeze_veta_venta_contratendencia_h4():
    h1 = _velas_comprimidas()
    min_prev = float(h1["low"].iloc[-13:-1].min())
    h1.iloc[-1, h1.columns.get_loc("open")] = min_prev + 10.0
    h1.iloc[-1, h1.columns.get_loc("close")] = min_prev - 80.0
    h1.iloc[-1, h1.columns.get_loc("low")] = min_prev - 90.0
    h1.iloc[-1, h1.columns.get_loc("high")] = min_prev + 20.0

    sig_ctr, mot_ctr = sqz.evaluar(h1, 30.0, "BTCUSD", h4=_velas_h4_tendencia(1))
    assert sig_ctr is None
    assert "contratendencia H4" in mot_ctr

    sig_ok, _ = sqz.evaluar(h1, 30.0, "BTCUSD", h4=_velas_h4_tendencia(-1))
    assert sig_ok is not None and sig_ok.lado == -1
