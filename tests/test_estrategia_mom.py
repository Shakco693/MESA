"""Pruebas unitarias e integración para la estrategia MOM_H1 (BTCUSD y ETHUSD)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mesa import atribucion, estrategia_mom as mom, runner
from mesa.config import load_settings
from mesa.journal import Estado
from mesa.strategy import Propuesta


def _velas_base(n: int = 140, base: float = 50_000.0, paso: float = 0.0, amp: float = 100.0) -> pd.DataFrame:
    idx = pd.date_range("2026-12-01 00:00", periods=n, freq="h")
    closes = [base + i * paso for i in range(n)]
    opens = [c - paso * 0.2 for c in closes]
    highs = [max(o, c) + amp * 0.5 for o, c in zip(opens, closes)]
    lows = [min(o, c) - amp * 0.5 for o, c in zip(opens, closes)]
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows, "close": closes},
        index=idx,
    )


def test_compra_valida_donchian30_y_ema100_sin_exigir_h4():
    df = _velas_base(140, base=50_000.0, paso=10.0, amp=100.0)
    # Última vela rompe el máximo de las 30 previas por ~0.5 ATR y queda sobre EMA100
    max_prev = float(df["high"].iloc[-31:-1].max())
    df.iloc[-1, df.columns.get_loc("close")] = max_prev + 50.0
    df.iloc[-1, df.columns.get_loc("high")] = max_prev + 60.0
    df.iloc[-1, df.columns.get_loc("low")] = max_prev - 20.0

    sig, mot = mom.evaluar(df, spread_px=30.0, simbolo="BTCUSD", usadas=set())
    assert sig is not None, mot
    assert sig.lado == 1
    assert sig.simbolo == "BTCUSD"
    assert sig.entrada == pytest.approx(max_prev + 50.0)
    assert sig.stop < sig.entrada
    assert sig.tp > sig.entrada
    assert (sig.tp - sig.entrada) / (sig.entrada - sig.stop) == pytest.approx(12.0, rel=1e-3)
    # MOM_H1 no debe sufrir veto de tendencia H4/D1
    assert not runner.veta_tendencia(mom.FAMILIA)


def test_venta_valida_donchian30_y_ema100():
    df = _velas_base(140, base=2_000.0, paso=-2.0, amp=10.0)
    min_prev = float(df["low"].iloc[-31:-1].min())
    df.iloc[-1, df.columns.get_loc("close")] = min_prev - 5.0
    df.iloc[-1, df.columns.get_loc("low")] = min_prev - 6.0
    df.iloc[-1, df.columns.get_loc("high")] = min_prev + 2.0

    sig, mot = mom.evaluar(df, spread_px=2.5, simbolo="ETHUSD", usadas=set())
    assert sig is not None, mot
    assert sig.lado == -1
    assert sig.simbolo == "ETHUSD"
    assert sig.stop > sig.entrada
    assert sig.tp < sig.entrada
    assert (sig.entrada - sig.tp) / (sig.stop - sig.entrada) == pytest.approx(12.0, rel=1e-3)


def test_bloqueos_ema100_chase_spread_usadas_y_simbolo():
    # 1. Símbolo fuera de BTCUSD/ETHUSD
    df = _velas_base(140, base=3_000.0, paso=1.0, amp=10.0)
    sig, mot = mom.evaluar(df, spread_px=0.5, simbolo="US100Cash")
    assert sig is None and "fuera de MOM_H1" in mot

    # 2. Ruptura alcista bloqueada contra EMA100 (precio muy debajo de EMA100 por caída previa)
    df_ema = _velas_base(140, base=50_000.0, paso=0.0, amp=80.0)
    df_ema.iloc[-35:, df_ema.columns.get_loc("close")] = 48_000.0
    df_ema.iloc[-35:, df_ema.columns.get_loc("open")] = 48_000.0
    df_ema.iloc[-35:, df_ema.columns.get_loc("high")] = 48_040.0
    df_ema.iloc[-35:, df_ema.columns.get_loc("low")] = 47_960.0
    df_ema.iloc[-1, df_ema.columns.get_loc("close")] = 48_100.0
    df_ema.iloc[-1, df_ema.columns.get_loc("high")] = 48_110.0
    sig, mot = mom.evaluar(df_ema, spread_px=30.0, simbolo="BTCUSD")
    assert sig is None and "contra EMA100" in mot

    # 3. Anti-chase > 2.0 ATR
    df_ch = _velas_base(140, base=50_000.0, paso=10.0, amp=100.0)
    max_prev = float(df_ch["high"].iloc[-31:-1].max())
    df_ch.iloc[-1, df_ch.columns.get_loc("close")] = max_prev + 500.0
    df_ch.iloc[-1, df_ch.columns.get_loc("high")] = max_prev + 510.0
    sig, mot = mom.evaluar(df_ch, spread_px=30.0, simbolo="BTCUSD")
    assert sig is None and "anti-chase" in mot

    # 4. SL < 4x spread bloqueado
    df_sp = _velas_base(140, base=50_000.0, paso=10.0, amp=100.0)
    max_prev = float(df_sp["high"].iloc[-31:-1].max())
    df_sp.iloc[-1, df_sp.columns.get_loc("close")] = max_prev + 40.0
    df_sp.iloc[-1, df_sp.columns.get_loc("high")] = max_prev + 45.0
    sig_bloq, mot_bloq = mom.evaluar(df_sp, spread_px=100.0, simbolo="BTCUSD")
    assert sig_bloq is None and "SL insuficiente" in mot_bloq

    # 5. NO existe filtro spread/ATR <= 0.15: con spread/ATR ~ 0.35 pero SL >= 4*spread SÍ debe pasar
    sig_ok, mot_ok = mom.evaluar(df_sp, spread_px=40.0, simbolo="BTCUSD")
    assert sig_ok is not None, mot_ok

    # 6. 1 señal = 1 trade (vela ya usada)
    sig_dup, mot_dup = mom.evaluar(df_sp, spread_px=30.0, simbolo="BTCUSD", usadas={f"BTCUSD|{df_sp.index[-1]}"})
    assert sig_dup is None and "ya evaluada" in mot_dup


def test_gestion_be_trailing_monotonico_y_max_hold_168h():
    p = mom.ParamsMOM()
    entrada = 50_000.0
    atr_ent = 100.0
    dist_sl = p.sl_atr * atr_ent  # 220.0
    sl_ini = entrada - dist_sl    # 49_780.0

    # Antes de +1.5R y sin superar sl_ini con trailing -> sin cambio
    sl1, ev1 = mom.calcular_stop_gestion(entrada, 1, atr_ent, dist_sl, sl_ini, 50_200.0, p)
    assert sl1 is None and ev1 == ""

    # Al alcanzar +1.5R (50_330) -> activa BE con colchón +0.10R (50_022.0)
    sl_be, ev_be = mom.calcular_stop_gestion(entrada, 1, atr_ent, dist_sl, sl_ini, 50_330.0, p)
    assert ev_be == "BE"
    assert sl_be == pytest.approx(entrada + 0.10 * dist_sl)

    # Trailing 6.0 ATR supera BE cuando precio llega a 51_000 (trail = 50_400 > 50_022)
    sl_tr, ev_tr = mom.calcular_stop_gestion(entrada, 1, atr_ent, dist_sl, sl_be, 51_000.0, p)
    assert sl_tr == pytest.approx(50_400.0)
    assert "TRAIL" in ev_tr

    # Monotónico: si mejor_precio no supera el SL actual (o cae), nunca retrocede el SL
    sl_back, _ = mom.calcular_stop_gestion(entrada, 1, atr_ent, dist_sl, sl_tr, 50_800.0, p)
    assert sl_back is None

    # Venta: BE y trailing hacia abajo
    sl_ini_v = entrada + dist_sl
    sl_be_v, ev_be_v = mom.calcular_stop_gestion(entrada, -1, atr_ent, dist_sl, sl_ini_v, 49_670.0, p)
    assert ev_be_v == "BE"
    assert sl_be_v == pytest.approx(entrada - 0.10 * dist_sl)
    sl_tr_v, _ = mom.calcular_stop_gestion(entrada, -1, atr_ent, dist_sl, sl_be_v, 49_000.0, p)
    assert sl_tr_v == pytest.approx(49_600.0)
    sl_back_v, _ = mom.calcular_stop_gestion(entrada, -1, atr_ent, dist_sl, sl_tr_v, 49_200.0, p)
    assert sl_back_v is None

    # Max hold 168 h
    t0 = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
    assert not mom.expiro_tiempo(t0, t0 + timedelta(hours=167, minutes=59), p)
    assert mom.expiro_tiempo(t0, t0 + timedelta(hours=168), p)


def test_gestionar_mom_y_atribucion_y_anti_cobertura(tmp_path, monkeypatch):
    # 1. Atribución mesa_mom -> MOM_H1
    assert atribucion.clasificar_estrategia(magic=7700000, comentario="mesa_mom") == "MOM_H1"
    assert atribucion.clasificar_estrategia(estrategia="MOM_H1") == "MOM_H1"

    # 2. Anti-cobertura opuesta sigue activa y grupo CRYPTO por defecto permite BTCUSD + ETHUSD (2)
    monkeypatch.setenv("MODO", "demo")
    monkeypatch.delenv("MAX_POSICIONES_POR_GRUPO", raising=False)
    s = load_settings(tmp_path / "no.env")
    assert s.max_posiciones_por_grupo == 2

    pos_btc_buy = SimpleNamespace(symbol="BTCUSD", type=0, magic=7700000, ticket=101, comment="mesa_mom")
    mt_fake = SimpleNamespace(
        symbol="BTCUSD",
        posiciones_cuenta=lambda: [pos_btc_buy],
        posiciones_simbolo=lambda: [pos_btc_buy],
        posiciones_propias_todas=lambda: [pos_btc_buy],
        posiciones_propias=lambda: [pos_btc_buy],
    )
    # Venta contraria en BTCUSD -> bloqueada por anti-cobertura
    conf_opp = runner._conflicto_posicion_abierta(mt_fake, -1, s, simbolo="BTCUSD")
    assert conf_opp is not None and "anti-cobertura" in conf_opp
    # Compra en ETHUSD mientras BTCUSD está abierta -> permitida (max_posiciones_por_grupo = 2)
    conf_eth = runner._conflicto_posicion_abierta(mt_fake, 1, s, simbolo="ETHUSD")
    assert conf_eth is None

    # 3. gestionar_mom mueve SL a BE y cierra por tiempo a 168 h
    est = Estado(tmp_path / "state.json")
    t0 = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
    est["mom_abiertas"] = {
        "9001": {
            "simbolo": "BTCUSD", "familia": "MOM_H1", "lado": 1,
            "entrada": 50_000.0, "sl_inicial": 49_780.0, "tp_inicial": 52_640.0,
            "atr_entrada": 100.0, "dist_sl": 220.0, "mejor_precio": 50_000.0,
            "be_activo": False, "ts_entrada": t0.isoformat(), "t": t0.isoformat(),
        },
        "9002": {
            "simbolo": "ETHUSD", "familia": "MOM_H1", "lado": -1,
            "entrada": 1_600.0, "sl_inicial": 1_622.0, "tp_inicial": 1_336.0,
            "atr_entrada": 10.0, "dist_sl": 22.0, "mejor_precio": 1_600.0,
            "be_activo": False, "ts_entrada": (t0 - timedelta(hours=170)).isoformat(),
            "t": (t0 - timedelta(hours=170)).isoformat(),
        },
    }
    modificados = []
    cerrados = []
    p1 = SimpleNamespace(ticket=9001, symbol="BTCUSD", type=0, price_open=50_000.0, price_current=50_350.0, sl=49_780.0, comment="mesa_mom")
    p2 = SimpleNamespace(ticket=9002, symbol="ETHUSD", type=1, price_open=1_600.0, price_current=1_595.0, sl=1_622.0, comment="mesa_mom")

    class _MT:
        symbol = "BTCUSD"
        def posiciones_propias_todas(self):
            return [p1, p2]
        def para(self, sym):
            return self
        def modificar_sl(self, pos, sl):
            modificados.append((pos.ticket, sl))
            return True
        def cerrar(self, pos):
            cerrados.append(pos.ticket)
            return {"precio": pos.price_current}

    runner.gestionar_mom(s, _MT(), est, t0 + timedelta(hours=2))
    assert len(modificados) == 1 and modificados[0][0] == 9001
    assert modificados[0][1] == pytest.approx(50_022.0)
    assert est.d["mom_abiertas"]["9001"]["be_activo"] is True
    assert cerrados == [9002]


def test_mom_gold_activo_solo_compras_y_bloquea_20_23_utc():
    from zoneinfo import ZoneInfo

    assert mom.simbolo_activo("GOLD") is True

    # Compra valida en 10:00 UTC
    idx_ok = pd.date_range("2026-12-10 00:00", periods=131, freq="1h")  # termina 2026-12-15 10:00 UTC
    assert idx_ok[-1].hour == 10
    precios = np.linspace(3900.0, 4050.0, 131)
    df_buy = pd.DataFrame(
        {"open": precios - 1.0, "high": precios + 2.0, "low": precios - 2.0, "close": precios},
        index=idx_ok,
    )
    df_buy.iloc[-1, df_buy.columns.get_loc("close")] = float(df_buy["high"].iloc[-31:-1].max()) + 3.0
    df_buy.iloc[-1, df_buy.columns.get_loc("high")] = df_buy["close"].iloc[-1] + 1.0
    sig_ok, mot_ok = mom.evaluar(df_buy, 0.55, "GOLD")
    assert sig_ok is not None and sig_ok.lado == 1, mot_ok

    # Bloquea venta en GOLD (solo compras)
    precios_dn = np.linspace(4100.0, 3950.0, 131)
    df_sell = pd.DataFrame(
        {"open": precios_dn + 1.0, "high": precios_dn + 2.0, "low": precios_dn - 2.0, "close": precios_dn},
        index=idx_ok,
    )
    df_sell.iloc[-1, df_sell.columns.get_loc("close")] = float(df_sell["low"].iloc[-31:-1].min()) - 3.0
    df_sell.iloc[-1, df_sell.columns.get_loc("low")] = df_sell["close"].iloc[-1] - 1.0
    sig_s, mot_s = mom.evaluar(df_sell, 0.55, "GOLD")
    assert sig_s is None and "solo compras" in mot_s

    # Bloquea horas muertas 20-23 UTC en GOLD (tambien con TZ_SERVER XM = UTC+2 -> 22:00 EET = 20:00 UTC)
    tz_xm = ZoneInfo("Europe/Athens")
    idx_dead = pd.date_range("2026-12-10 12:00", periods=131, freq="1h")  # termina 22:00 EET = 20:00 UTC
    df_dead = df_buy.copy()
    df_dead.index = idx_dead
    sig_d, mot_d = mom.evaluar(df_dead, 0.55, "GOLD", tz_velas=tz_xm)
    assert sig_d is None and "hora muerta GOLD" in mot_d

    # BTCUSD sigue operando normalmente en 20 UTC (sin bloqueo horario)
    sig_btc, mot_btc = mom.evaluar(df_dead, 30.0, "BTCUSD", tz_velas=tz_xm)
    # (con precios ~4050, ATR ~4, 30*4 > dist_sl -> usar spread proporcional para BTCUSD)
    sig_btc, mot_btc = mom.evaluar(df_dead, 0.5, "BTCUSD", tz_velas=tz_xm)
    assert sig_btc is not None and sig_btc.lado == 1, mot_btc
