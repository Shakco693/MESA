"""Tests de Fase 3: ADX, clasificador de regimen H1, riesgo dinamico AGIL y atribucion estadistica."""
from __future__ import annotations

import csv
import json
import threading
import urllib.request
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from mesa import atribucion as atr_mod
from mesa import estrategia_agil as agil
from mesa.config import Settings, load_settings
from mesa.indicators import adx
from mesa.panel import crear_servidor


def _velas_tendencia(n: int = 80, inicio: float = 100.0, paso: float = 0.6, freq: str = "1h", ruido: float = 0.15) -> pd.DataFrame:
    idx = pd.date_range("2026-12-15 00:00", periods=n, freq=freq)
    closes = np.array([inicio + i * paso for i in range(n)], dtype=float)
    opens = closes - paso * 0.6
    highs = np.maximum(opens, closes) + abs(paso) * 0.4 + ruido
    lows = np.minimum(opens, closes) - abs(paso) * 0.4 - ruido
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)


def _velas_rango(n: int = 80, base: float = 100.0, amp: float = 0.25, freq: str = "1h") -> pd.DataFrame:
    idx = pd.date_range("2026-12-15 00:00", periods=n, freq=freq)
    closes = np.array([base + (amp if i % 2 == 0 else -amp) for i in range(n)], dtype=float)
    opens = np.array([base - (amp * 0.5 if i % 2 == 0 else -amp * 0.5) for i in range(n)], dtype=float)
    highs = np.maximum(opens, closes) + 0.15
    lows = np.minimum(opens, closes) - 0.15
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)


def _velas_m15_ruptura(n: int = 80, inicio: float = 130.0, paso: float = 0.02, ruptura: float = 0.55) -> pd.DataFrame:
    idx = pd.date_range("2026-12-20 00:00", periods=n, freq="15min")
    closes = np.array([inicio + i * paso for i in range(n)], dtype=float)
    opens = closes - paso * 0.6
    highs = np.maximum(opens, closes) + abs(paso) * 0.5 + 0.2
    lows = np.minimum(opens, closes) - abs(paso) * 0.5 - 0.2
    opens[-1] = closes[-2]
    closes[-1] = closes[-2] + ruptura
    highs[-1] = max(opens[-1], closes[-1]) + 0.05
    lows[-1] = min(opens[-1], closes[-1]) - 0.05
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)


# ---------------------------------------------------------------------------
# 1. Indicador ADX(14)
# ---------------------------------------------------------------------------

def test_adx_tendencia_vs_rango_y_df_corto():
    df_trend = _velas_tendencia(80, 100.0, 0.8, "1h")
    s_trend = adx(df_trend, 14)
    assert len(s_trend) == len(df_trend)
    assert list(s_trend.index) == list(df_trend.index)
    assert float(s_trend.iloc[-1]) >= 40.0

    df_flat = _velas_rango(80, 100.0, 0.2, "1h")
    s_flat = adx(df_flat, 14)
    assert float(s_flat.iloc[-1]) < 18.0

    # Serie completamente plana (rango 0) -> no revienta ni devuelve NaN al final
    idx_p = pd.date_range("2026-12-15", periods=40, freq="1h")
    df_zero = pd.DataFrame({"open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0}, index=idx_p)
    s_zero = adx(df_zero, 14)
    assert float(s_zero.iloc[-1]) == 0.0

    # DataFrame corto (< 14 velas) -> NaN sin excepcion
    df_short = df_trend.iloc[:5]
    s_short = adx(df_short, 14)
    assert len(s_short) == 5 and s_short.isna().all()

    # DataFrame vacio -> Series vacia
    assert len(adx(df_trend.iloc[:0], 14)) == 0


# ---------------------------------------------------------------------------
# 2. Clasificador de regimen H1 + gating + riesgo dinamico
# ---------------------------------------------------------------------------

def test_clasificar_regimen_h1_tres_regimenes():
    reg_t = agil.clasificar_regimen_h1(_velas_tendencia(80, 100.0, 0.8, "1h"))
    assert reg_t.regimen == agil.REGIMEN_TENDENCIA
    assert reg_t.adx_h1 >= 25.0 and reg_t.pendiente_ema >= 0.35 and reg_t.atr_ratio >= 0.90

    reg_r = agil.clasificar_regimen_h1(_velas_rango(80, 100.0, 0.2, "1h"))
    assert reg_r.regimen == agil.REGIMEN_RANGO
    assert reg_r.adx_h1 < 18.0 and reg_r.pendiente_ema < 0.25

    # Transicion: tendencia que se desacelera y entra en consolidacion moderada
    base_up = _velas_tendencia(60, 100.0, 0.5, "1h")
    last_c = float(base_up["close"].iloc[-1])
    tail_flat = _velas_rango(20, last_c, 0.12, "1h")
    tail_flat.index = pd.date_range(base_up.index[-1] + pd.Timedelta(hours=1), periods=20, freq="1h")
    df_trans = pd.concat([base_up, tail_flat])
    reg_tr = agil.clasificar_regimen_h1(df_trans)
    assert reg_tr.regimen == agil.REGIMEN_TRANSICION


def test_ruptura_pausada_en_rango_y_permitida_en_tendencia():
    m15 = _velas_m15_ruptura(80, 130.0, 0.02, 0.55)
    c = float(m15["close"].iloc[-1])

    # En RANGO -> RUPTURA_M15 bloqueada con mensaje explicito
    h1_rango = _velas_rango(80, 100.0, 0.2, "1h")
    sig_r, mot_r = agil.evaluar(m15, h1_rango, c, 0.1, "BTCUSD", set())
    assert sig_r is None
    assert "ruptura pausada" in mot_r.lower() and "rango" in mot_r.lower()

    # En TENDENCIA_FUERTE con H1/M15 alineados -> permitida y marcada A+
    h1_tend = _velas_tendencia(80, 100.0, 0.8, "1h")
    sig_t, mot_t = agil.evaluar(m15, h1_tend, c, 0.1, "BTCUSD", set())
    assert sig_t is not None, mot_t
    assert sig_t.patron == "RUPTURA_M15"
    assert sig_t.regimen == agil.REGIMEN_TENDENCIA
    assert sig_t.calidad == agil.CALIDAD_APLUS


def test_riesgo_dinamico_estandar_vs_aplus_y_config(monkeypatch, tmp_path):
    s = Settings(riesgo_pct=0.25, agil_riesgo_dinamico=True, agil_riesgo_estandar_pct=0.15, agil_riesgo_aplus_pct=0.25)
    assert agil.riesgo_pct_agil(s, agil.CALIDAD_ESTANDAR) == 0.15
    assert agil.riesgo_pct_agil(s, agil.CALIDAD_APLUS) == 0.25

    # Si s.riesgo_pct es menor, nunca excede el tope configurado
    s_cap = Settings(riesgo_pct=0.20, agil_riesgo_dinamico=True, agil_riesgo_estandar_pct=0.15, agil_riesgo_aplus_pct=0.25)
    assert agil.riesgo_pct_agil(s_cap, agil.CALIDAD_APLUS) == 0.20

    # Si dinamico esta apagado, usa riesgo_pct fijo
    s_off = Settings(riesgo_pct=0.25, agil_riesgo_dinamico=False)
    assert agil.riesgo_pct_agil(s_off, agil.CALIDAD_ESTANDAR) == 0.25

    # Carga desde .env
    ef = tmp_path / ".env"
    ef.write_text(
        "MODO=demo\nAGIL_RIESGO_DINAMICO=1\nAGIL_RIESGO_ESTANDAR_PCT=0.12\nAGIL_RIESGO_APLUS_PCT=0.30\n",
        encoding="utf-8",
    )
    for k in ("AGIL_RIESGO_DINAMICO", "AGIL_RIESGO_ESTANDAR_PCT", "AGIL_RIESGO_APLUS_PCT", "RIESGO_PCT"):
        monkeypatch.delenv(k, raising=False)
    loaded = load_settings(ef)
    assert loaded.agil_riesgo_dinamico is True
    assert loaded.agil_riesgo_estandar_pct == 0.12
    assert loaded.agil_riesgo_aplus_pct == 0.25  # topado por riesgo_pct=0.25


# ---------------------------------------------------------------------------
# 3. Atribucion estadistica por estrategia, sesion y simbolo
# ---------------------------------------------------------------------------

def test_clasificacion_sesiones_utc():
    assert atr_mod.clasificar_sesion_utc("2026-12-23T00:00:00+00:00") == "ASIA"
    assert atr_mod.clasificar_sesion_utc("2026-12-23T06:59:59Z") == "ASIA"
    assert atr_mod.clasificar_sesion_utc("2026-12-23T07:00:00Z") == "LONDRES"
    assert atr_mod.clasificar_sesion_utc("2026-12-23T12:59:00Z") == "LONDRES"
    assert atr_mod.clasificar_sesion_utc("2026-12-23T13:00:00Z") == "NUEVA_YORK"
    assert atr_mod.clasificar_sesion_utc("2026-12-23T20:59:00Z") == "NUEVA_YORK"
    assert atr_mod.clasificar_sesion_utc("2026-12-23T21:00:00Z") == "CIERRE_PACIFICO"
    assert atr_mod.clasificar_sesion_utc("2026-12-23T23:59:59Z") == "CIERRE_PACIFICO"
    assert atr_mod.clasificar_sesion_utc(datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)) == "NUEVA_YORK"


def test_clasificacion_estrategias_y_magics():
    assert atr_mod.clasificar_estrategia(magic=2026112805) == "NEXUS_BTC_V858"
    assert atr_mod.clasificar_estrategia(magic=2026112899) == "NEXUS_BTC_V858"
    assert atr_mod.clasificar_estrategia(magic=20261124) == "GOLD_NEXUS"
    assert atr_mod.clasificar_estrategia(magic=0) == "MANUAL"
    assert atr_mod.clasificar_estrategia(magic=7700000, comentario="mesa_agil", patron="PULLBACK_M15") == "AGIL_PULLBACK_M15"
    assert atr_mod.clasificar_estrategia(magic=7700000, comentario="mesa_agil", patron="RUPTURA_M15") == "AGIL_RUPTURA_M15"
    assert atr_mod.clasificar_estrategia(magic=7700000, comentario="mesa_agil") == "AGIL"
    assert atr_mod.clasificar_estrategia(magic=7700000, comentario="mesa_don") == "DON"
    assert atr_mod.clasificar_estrategia(magic=7700000, comentario="mesa_dia") == "DIA"
    assert atr_mod.clasificar_estrategia(magic=7700000, comentario="mesa_pa_PIN") == "PA"
    assert atr_mod.clasificar_estrategia(magic=999999) == "OTRO"


def test_metricas_atribucion_y_alerta_degradacion():
    ops = [
        {"simbolo": "BTCUSD", "comentario": "mesa_agil", "patron": "PULLBACK_M15", "pnl_usd": 200.0, "riesgo_usd": 100.0, "ts_utc": "2026-12-20T14:00:00Z"},
        {"simbolo": "BTCUSD", "comentario": "mesa_agil", "patron": "PULLBACK_M15", "pnl_usd": -100.0, "riesgo_usd": 100.0, "ts_utc": "2026-12-20T15:00:00Z"},
        {"simbolo": "BTCUSD", "comentario": "mesa_agil", "patron": "PULLBACK_M15", "pnl_usd": -50.0, "riesgo_usd": 100.0, "ts_utc": "2026-12-20T16:00:00Z"},
        {"simbolo": "BTCUSD", "comentario": "mesa_agil", "patron": "PULLBACK_M15", "pnl_usd": 250.0, "riesgo_usd": 100.0, "ts_utc": "2026-12-20T17:00:00Z"},
    ]
    rep = atr_mod.calcular_atribucion(ops)
    m = rep["por_estrategia"]["AGIL_PULLBACK_M15"]
    assert m["operaciones"] == 4
    assert m["ganadoras"] == 2 and m["perdedoras"] == 2
    assert m["win_rate_pct"] == 50.0
    assert m["pnl_usd"] == 300.0
    # gross_win=450, gross_loss=150 -> PF=3.0
    assert m["profit_factor"] == 3.0
    # R: +2.0, -1.0, -0.5, +2.5 -> media = +0.75R
    assert m["expectancy_r"] == 0.75
    assert m["expectancy_usd"] == 75.0
    # Curva acumulada: 200 -> 100 -> 50 -> 300 => max drawdown = 200 - 50 = 150.0
    assert m["max_drawdown_usd"] == 150.0
    assert m["alerta_degradacion"] is False

    # Alerta de degradacion: >= 20 operaciones con expectativa negativa
    malas = [
        {"simbolo": "ETHUSD", "magic": 2026112801, "pnl_usd": -25.0, "riesgo_usd": 50.0, "ts_utc": f"2026-12-21T02:{i:02d}:00Z"}
        for i in range(20)
    ]
    rep_bad = atr_mod.calcular_atribucion(malas)
    m_bad = rep_bad["por_estrategia"]["NEXUS_BTC_V858"]
    assert m_bad["operaciones"] == 20
    assert m_bad["expectancy_usd"] == -25.0
    assert m_bad["expectancy_r"] == -0.5
    assert m_bad["alerta_degradacion"] is True
    assert any(a["tipo"] == "estrategia" and a["clave"] == "NEXUS_BTC_V858" for a in rep_bad["alertas"])


# ---------------------------------------------------------------------------
# 4. Endpoint GET /api/atribucion
# ---------------------------------------------------------------------------

def test_endpoint_api_atribucion(tmp_path):
    data_dir = tmp_path / "data"
    log_dir = tmp_path / "logs"
    data_dir.mkdir()
    log_dir.mkdir()

    # Crear decisiones.csv con un ticket AGIL PULLBACK_M15 y panel.json con el cierre
    with (data_dir / "decisiones.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ticket", "simbolo", "estrategia", "agil_patron", "riesgo_usd", "ts_utc"])
        w.writeheader()
        w.writerow({
            "ticket": "9001",
            "simbolo": "GOLD",
            "estrategia": "AGIL",
            "agil_patron": "PULLBACK_M15",
            "riesgo_usd": "100.0",
            "ts_utc": "2026-12-23T14:30:00+00:00",
        })
    (data_dir / "panel.json").write_text(json.dumps({
        "operaciones_hoy": [
            {"ticket": 9001, "simbolo": "GOLD", "estado": "cerrada", "resultado": 180.0},
            {"ticket": 9002, "simbolo": "BTCUSD", "estado": "cerrada", "resultado": -50.0, "magic": 2026112801, "ts_utc": "2026-12-23T08:15:00Z"},
        ]
    }), encoding="utf-8")

    srv = crear_servidor(data_dir, log_dir, port=0)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/atribucion", timeout=5) as resp:
            assert resp.status == 200
            body = json.loads(resp.read().decode("utf-8"))
        for k in ("generado_utc", "resumen_global", "por_estrategia", "por_sesion", "por_simbolo", "alertas"):
            assert k in body
        assert body["resumen_global"]["operaciones"] == 2
        assert body["resumen_global"]["pnl_usd"] == 130.0
        assert "AGIL_PULLBACK_M15" in body["por_estrategia"]
        assert body["por_estrategia"]["AGIL_PULLBACK_M15"]["expectancy_r"] == 1.8
        assert "NEXUS_BTC_V858" in body["por_estrategia"]
        assert "NUEVA_YORK" in body["por_sesion"]
        assert "LONDRES" in body["por_sesion"]
    finally:
        srv.shutdown()
        srv.server_close()
