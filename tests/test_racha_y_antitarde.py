"""Tests de regresión para freno de racha en demo, RUPTURA_M15 contra H1 y anti-tarde AGIL (90 s + precio vivo)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd

from mesa import estrategia_agil as agil
from mesa import runner as run_mod
from mesa import senal as sn
from mesa.config import Settings, load_settings
from mesa.journal import Estado
from mesa.mt5_client import MT5
from mesa.risk import Contexto, Limites, evaluar_filtros, puede_operar


def _velas(n: int, inicio: float, paso: float, freq: str, ruptura: float = 0.0) -> pd.DataFrame:
    idx = pd.date_range(end="2026-12-24 14:00", periods=n, freq=freq, tz="UTC")
    closes = [inicio + i * paso for i in range(n)]
    opens = [closes[0] - paso] + closes[:-1]
    highs = [max(o, c) + 0.3 for o, c in zip(opens, closes)]
    lows = [min(o, c) - 0.3 for o, c in zip(opens, closes)]
    if ruptura:
        opens[-1] = closes[-2]
        closes[-1] = closes[-2] + ruptura
        highs[-1] = max(opens[-1], closes[-1]) + 0.05
        lows[-1] = min(opens[-1], closes[-1]) - 0.05
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)


def test_freno_racha_activo_en_demo(monkeypatch, tmp_path):
    for k in ("MAX_PERDIDAS_SEGUIDAS", "MAX_PERDIDAS_SIMBOLO_DIA", "RACHA_RIESGO_MITAD", "MAX_EDAD_AGIL_MIN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MODO", "demo")
    s = load_settings(tmp_path / "no.env")
    assert s.max_perdidas_seguidas == 3
    assert s.max_perdidas_simbolo_dia == 2
    assert s.racha_riesgo_mitad == 2
    assert s.max_edad_agil_min == 1.5
    lim = run_mod.limites(s)
    base = dict(modo="demo", cuenta_demo=True, pausado=False, confianza=80, spread_usd=10.0,
                posiciones_propias=0, ops_hoy=0, pnl_hoy=0.0, balance_inicio_dia=80_000.0, dist_sl=100.0)
    # 2 SL seguidos globales -> todavía permite operar (el riesgo se reduce 0.5x en runner)
    assert puede_operar(Contexto(**base, perdidas_seguidas_hoy=2), lim)[0]
    # 3 SL seguidos globales -> bloquea incluso en demo=True
    ok3, mot3 = puede_operar(Contexto(**base, perdidas_seguidas_hoy=3), lim)
    assert not ok3 and "pérdidas seguidas" in mot3
    # 2 SL en el mismo símbolo -> pausa solo ese símbolo; otro símbolo con 0 sigue operando
    ok_sym, mot_sym = puede_operar(Contexto(**base, perdidas_simbolo_hoy=2), lim)
    assert not ok_sym and "símbolo pausado hoy" in mot_sym
    assert puede_operar(Contexto(**base, perdidas_simbolo_hoy=0), lim)[0]
    # evaluar_filtros coincide con puede_operar
    assert all(f["ok"] for f in evaluar_filtros(Contexto(**base, perdidas_simbolo_hoy=2), lim)) is False


def test_mt5_perdidas_simbolo_hoy_filtra_por_simbolo(monkeypatch):
    c = MT5.__new__(MT5)
    c.symbol = "US100Cash"
    c.mt5 = SimpleNamespace(DEAL_ENTRY_IN=0)
    deals = [
        SimpleNamespace(symbol="US100Cash", position_id=1, time=100, entry=1, profit=-120.0, swap=0.0, commission=0.0),
        SimpleNamespace(symbol="US100Cash", position_id=2, time=200, entry=1, profit=-110.0, swap=0.0, commission=0.0),
        SimpleNamespace(symbol="GOLD", position_id=3, time=300, entry=1, profit=-90.0, swap=0.0, commission=0.0),
        SimpleNamespace(symbol="GOLD", position_id=4, time=400, entry=1, profit=150.0, swap=0.0, commission=0.0),
    ]
    monkeypatch.setattr(c, "_deals_propios", lambda: deals)
    monkeypatch.setattr(c, "_dia_local", lambda _t: "hoy")
    assert c.perdidas_simbolo_hoy("hoy", "US100Cash") == 2
    assert c.perdidas_simbolo_hoy("hoy", "GOLD") == 1
    assert c.perdidas_simbolo_hoy("hoy", "BTCUSD") == 0


def test_ruptura_m15_bloqueada_contra_h1_en_tendencia_fuerte(monkeypatch):
    # Replica #657075195: H1 alcista en TENDENCIA_FUERTE, M15 intenta RUPTURA_M15 VENTA -> bloqueada
    h1 = _velas(80, 48000.0, 2.0, "1h")
    m15 = _velas(80, 49000.0, -0.02, "15min", ruptura=-0.55)
    c = float(m15["close"].iloc[-1])
    monkeypatch.setattr(agil, "clasificar_regimen_h1", lambda _h1: SimpleNamespace(regimen=agil.REGIMEN_TENDENCIA, adx_h1=32.0, atr_ratio=1.2, motivo="fuerte"))
    sig_contra, mot_contra = agil.evaluar(m15, h1, c, 0.05, "BTCUSD", set())
    assert sig_contra is None and "contratendencia fuerte: RUPTURA_M15" in mot_contra, mot_contra
    # En TRANSICION si se permite la misma ruptura bajista
    monkeypatch.setattr(agil, "clasificar_regimen_h1", lambda _h1: SimpleNamespace(regimen=agil.REGIMEN_TRANSICION, adx_h1=21.0, atr_ratio=1.0, motivo="trans"))
    sig_trans, mot_trans = agil.evaluar(m15, h1, c, 0.05, "EURUSD", set())
    assert sig_trans is not None and sig_trans.patron == "RUPTURA_M15" and sig_trans.lado == -1, mot_trans
    # A favor de H1 en TENDENCIA_FUERTE -> permitida
    m15_alc = _velas(80, 49000.0, 0.02, "15min", ruptura=0.55)
    monkeypatch.setattr(agil, "clasificar_regimen_h1", lambda _h1: SimpleNamespace(regimen=agil.REGIMEN_TENDENCIA, adx_h1=32.0, atr_ratio=1.2, motivo="fuerte"))
    sig_fav, mot_fav = agil.evaluar(m15_alc, h1, float(m15_alc["close"].iloc[-1]), 0.05, "BTCUSD", set())
    assert sig_fav is not None and sig_fav.patron == "RUPTURA_M15" and sig_fav.lado == 1, mot_fav


def test_giro_m15_bloqueado_contra_h1_en_tendencia_fuerte(monkeypatch):
    # Replica #657104378: BTCUSD GIRO_M15 VENTA contra H1 alcista en TENDENCIA_FUERTE (H4 neutro) -> bloqueado
    from mesa.indicators import ema as calc_ema
    h1 = _velas(80, 48000.0, 2.0, "1h")
    m15 = _velas(80, 49200.0, 0.5, "15min")
    # Evitar ruptura Donchian bajista manteniendo un minimo previo mas bajo
    m15.iloc[-4, m15.columns.get_loc("low")] = float(m15["close"].iloc[-2]) - 40.0
    ema20_prev = float(calc_ema(m15["close"], 20).iloc[-2])
    m15.iloc[-2, m15.columns.get_loc("close")] = ema20_prev + 0.8
    m15.iloc[-1, m15.columns.get_loc("open")] = ema20_prev + 0.5
    m15.iloc[-1, m15.columns.get_loc("high")] = ema20_prev + 0.7
    m15.iloc[-1, m15.columns.get_loc("close")] = ema20_prev - 2.0
    m15.iloc[-1, m15.columns.get_loc("low")] = ema20_prev - 2.2
    c = float(m15["close"].iloc[-1])

    # En TENDENCIA_FUERTE contra H1 alcista (aunque H4=0) -> bloqueado
    monkeypatch.setattr(agil, "clasificar_regimen_h1", lambda _h1: SimpleNamespace(regimen=agil.REGIMEN_TENDENCIA, adx_h1=32.0, atr_ratio=1.2, motivo="fuerte"))
    sig_blk, mot_blk = agil.evaluar(m15, h1, c, 0.05, "BTCUSD", set(), tend_h1=1, tend_h4=0)
    assert sig_blk is None and "contratendencia fuerte: GIRO_M15" in mot_blk, mot_blk

    # En TRANSICION (sin H4 en contra) -> permitido para no restringir giros validos
    monkeypatch.setattr(agil, "clasificar_regimen_h1", lambda _h1: SimpleNamespace(regimen=agil.REGIMEN_TRANSICION, adx_h1=21.0, atr_ratio=1.0, motivo="trans"))
    sig_tr, mot_tr = agil.evaluar(m15, h1, c, 0.05, "EURUSD", set(), tend_h1=1, tend_h4=0)
    assert sig_tr is not None and sig_tr.patron == "GIRO_M15" and sig_tr.lado == -1, mot_tr

    # En RANGO (sin H4 en contra) -> permitido
    monkeypatch.setattr(agil, "clasificar_regimen_h1", lambda _h1: SimpleNamespace(regimen=agil.REGIMEN_RANGO, adx_h1=15.0, atr_ratio=0.9, motivo="rango"))
    sig_rng, mot_rng = agil.evaluar(m15, h1, c, 0.05, "EURUSD", set(), tend_h1=1, tend_h4=0)
    assert sig_rng is not None and sig_rng.patron == "GIRO_M15" and sig_rng.lado == -1, mot_rng

    # En TENDENCIA_FUERTE a favor de H1 bajista -> permitido
    h1_baj = _velas(80, 50000.0, -2.0, "1h")
    monkeypatch.setattr(agil, "clasificar_regimen_h1", lambda _h1: SimpleNamespace(regimen=agil.REGIMEN_TENDENCIA, adx_h1=32.0, atr_ratio=1.2, motivo="fuerte"))
    sig_ok, mot_ok = agil.evaluar(m15, h1_baj, c, 0.05, "BTCUSD", set(), tend_h1=-1, tend_h4=0)
    assert sig_ok is not None and sig_ok.lado == -1, mot_ok


def test_agil_anti_tarde_90s_y_precio_vivo(tmp_path):
    s = Settings(modo="demo", data_dir=tmp_path)
    assert sn.edad_maxima_seg(s, "AGIL", 30, 900) == 90.0
    assert sn.edad_maxima_seg(s, "CONSENSO", 30, 3600) == 3600.0
    t_nace = datetime(2026, 12, 24, 14, 30, 0, tzinfo=timezone.utc)
    sen = sn.Senal("US100Cash", "AGIL", "VENTA", "GIRO_M15|2026-12-24T14:15:00+00:00", 50.0,
                   nace_en=t_nace, precio_nace=28000.0, vela_seg=900)
    est_tarde = Estado(tmp_path / "st_tarde.json")
    # Replica #656884869: 14.7 min (882 s) tarde -> rechazada
    v_tarde = sn.revisar(est_tarde, s, sen, 28000.0, t_nace + timedelta(seconds=882), 30)
    assert not v_tarde.ok and "tarde" in v_tarde.motivo
    # Fresca (60 s <= 90 s) -> aceptada
    est_ok = Estado(tmp_path / "st_ok.json")
    v_ok = sn.revisar(est_ok, s, sen, 28000.0, t_nace + timedelta(seconds=60), 30)
    assert v_ok.ok
    # Precio vivo movido a favor > 0.75 ATR (para VENTA, bid bajó 40 pts = +0.80 ATR) -> rechazada por movimiento
    est_mov = Estado(tmp_path / "st_mov.json")
    v_mov = sn.revisar(est_mov, s, sen, 27960.0, t_nace + timedelta(seconds=30), 30)
    assert not v_mov.ok and v_mov.mov_atr >= 0.79


def test_runner_escala_riesgo_mitad_con_2_sl_y_usa_precio_vivo_en_revisar(tmp_path, monkeypatch):
    """Verifica end-to-end en runner.ciclo: 2 SL seguidos -> 0.5x volumen, y sn.revisar recibe BID vivo (sin sesgo de spread)."""
    from mesa import boss as boss_mod
    from mesa import strategy as strat_mod
    from mesa.news import InformeNoticias
    from mesa.sentiment import InformeSentimiento

    s = Settings(modo="demo", symbol="BTCUSD", simbolos=["BTCUSD"], agil=True, ciclo_seg=30,
                 hora_inicio=0, hora_fin=23, data_dir=tmp_path, log_dir=tmp_path,
                 max_posiciones=0, max_ops_dia=0, max_posiciones_global=0, max_ops_dia_global=0,
                 max_perdidas_seguidas=3, max_perdidas_simbolo_dia=2, racha_riesgo_mitad=2,
                 stop_diario_pct=0.0, max_riesgo_abierto_pct=0.0, min_sl_spreads=0.0,
                 agil_riesgo_estandar_pct=0.15, agil_riesgo_aplus_pct=0.25)
    h1 = _velas(80, 48000.0, 2.0, "1h")
    h4 = _velas(80, 46000.0, 100.0, "4h")
    d1 = _velas(80, 40000.0, 200.0, "1D")
    m15 = _velas(80, float(h1["close"].iloc[-1]) - 2.13, 0.02, "15min", ruptura=0.55)
    t_vela = m15.index[-1]
    ahora = (t_vela - timedelta(hours=2) + timedelta(minutes=15, seconds=20)).to_pydatetime()

    capturado: dict = {}
    orig_revisar = sn.revisar
    def spy_revisar(est_, s_, sen_, precio_, ahora_, seg_ciclo=0, anotar=True):
        capturado["precio_revisar"] = precio_
        return orig_revisar(est_, s_, sen_, precio_, ahora_, seg_ciclo, anotar=anotar)
    monkeypatch.setattr(sn, "revisar", spy_revisar)
    monkeypatch.setattr(run_mod.news, "calendario_cacheado", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod.news, "analizar", lambda *_a, **_k: InformeNoticias(resumen="ok", simbolo="BTCUSD"))
    monkeypatch.setattr(run_mod.sentiment, "analizar", lambda *_a, **_k: InformeSentimiento(resumen="ok", simbolo="BTCUSD", indicadores=[]))
    monkeypatch.setattr(run_mod.f2, "calcular", lambda *_a, **_k: SimpleNamespace(senal=0, motivo=lambda: "sin senal", vigente=False, dia=ahora, atr=10.0, cierre=49000.0))

    def correr_con_racha(racha: int):
        opened = []
        class FakeMT:
            symbol = "BTCUSD"
            def velas(self, tf, n):
                return {"M15": m15, "H1": h1, "H4": h4, "D1": d1}[tf]
            def spread_usd(self): return 0.05
            def dia_servidor(self): return ahora.date()
            def mercado_abierto(self): return True
            def es_demo(self): return True
            def info(self):
                return SimpleNamespace(digits=2, trade_tick_value=0.01, trade_tick_size=0.01,
                                       volume_min=0.01, volume_step=0.01, volume_max=1000.0)
            def cuenta(self): return SimpleNamespace(balance=80_000.0, equity=80_000.0)
            def tick(self): return SimpleNamespace(ask=float(m15["close"].iloc[-1]) + 0.02, bid=float(m15["close"].iloc[-1]) - 0.02)
            def resumen_dia(self, _d, simbolo=None): return {"ops_hoy": 0, "pnl_hoy": 0.0, "balance_inicio_dia": 80_000.0}
            def cierres_ajenos_hoy(self, _d): return []
            def posiciones_propias(self): return []
            def posiciones_propias_todas(self): return []
            def perdidas_seguidas_hoy(self, _d): return racha
            def perdidas_simbolo_hoy(self, _d, _sym=None): return 0
            def riesgo_abierto_usd(self): return 0.0
            def abrir(self, lado, vol, d_sl, d_tp, comentario=""):
                opened.append(vol)
                capturado[f"riesgo_{racha}"] = vol * d_sl
                return {"ticket": 999, "deal": 1, "precio": float(m15["close"].iloc[-1]) + 0.02, "volumen": vol, "sl": 48000.0, "tp": 51000.0}
        est = Estado(tmp_path / f"st_{racha}.json")
        tg = SimpleNamespace(enviar=lambda *_a, **_k: None)
        run_mod.ciclo(s, FakeMT(), tg, est, ahora=ahora, pausa_visual=0.0)
        return opened[0]

    vol_0 = correr_con_racha(0)
    vol_2 = correr_con_racha(2)
    # ADR-0029: aunque la configuración pida 0,15/0,25 %, AGIL no arriesga más del 0,10 % del balance (80 USD)
    assert 70 <= capturado["riesgo_0"] <= 80.01
    assert capturado["precio_revisar"] == float(m15["close"].iloc[-1]) - 0.02
    assert abs(vol_2 - vol_0 * 0.5) <= 0.02, f"Esperaba ~0.5x: vol_0={vol_0}, vol_2={vol_2}"


def test_runner_antitarde_compra_no_cuenta_spread_como_movimiento(tmp_path, monkeypatch):
    """Regresion 2026-12-24 21:45 ETHUSD/BTCUSD: spread alto en COMPRA no debe quemar
    la senal por DESCARTADA_TARDE si el BID vivo no se movio respecto al cierre M15 (BID)."""
    monkeypatch.setattr("mesa.runner.AGIL_SIMBOLOS_DESACTIVADOS", ())   # aquí ETHUSD es solo el ejemplo (ADR-0029)
    from mesa.news import InformeNoticias
    from mesa.sentiment import InformeSentimiento

    s = Settings(modo="demo", symbol="ETHUSD", simbolos=["ETHUSD"], agil=True, ciclo_seg=30,
                 hora_inicio=0, hora_fin=23, data_dir=tmp_path, log_dir=tmp_path,
                 max_posiciones=0, max_ops_dia=0, max_posiciones_global=0, max_ops_dia_global=0,
                 max_perdidas_seguidas=3, max_perdidas_simbolo_dia=2, racha_riesgo_mitad=2,
                 stop_diario_pct=0.0, max_riesgo_abierto_pct=0.0, min_sl_spreads=0.0,
                 max_mov_atr=0.25, agil_max_salto_ejecucion_r=1.0,
                 agil_riesgo_estandar_pct=0.15, agil_riesgo_aplus_pct=0.25)
    h1 = _velas(80, 1500.0, 0.5, "1h")
    h4 = _velas(80, 1450.0, 2.0, "4h")
    d1 = _velas(80, 1300.0, 5.0, "1D")
    m15 = _velas(80, float(h1["close"].iloc[-1]) - 2.13, 0.02, "15min", ruptura=0.55)
    cierre_bid = float(m15["close"].iloc[-1])
    t_vela = m15.index[-1]
    ahora = (t_vela - timedelta(hours=2) + timedelta(minutes=15, seconds=5)).to_pydatetime()

    monkeypatch.setattr(run_mod.news, "calendario_cacheado", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod.news, "analizar", lambda *_a, **_k: InformeNoticias(resumen="ok", simbolo="ETHUSD"))
    monkeypatch.setattr(run_mod.sentiment, "analizar", lambda *_a, **_k: InformeSentimiento(resumen="ok", simbolo="ETHUSD", indicadores=[]))
    monkeypatch.setattr(run_mod.f2, "calcular", lambda *_a, **_k: SimpleNamespace(senal=0, motivo=lambda: "sin senal", vigente=False, dia=ahora, atr=10.0, cierre=1500.0))

    opened = []
    class FakeMT:
        symbol = "ETHUSD"
        def velas(self, tf, n):
            return {"M15": m15, "H1": h1, "H4": h4, "D1": d1}[tf]
        def spread_usd(self): return 2.5
        def dia_servidor(self): return ahora.date()
        def mercado_abierto(self): return True
        def es_demo(self): return True
        def info(self):
            return SimpleNamespace(digits=2, trade_tick_value=0.01, trade_tick_size=0.01,
                                   volume_min=0.01, volume_step=0.01, volume_max=1000.0)
        def cuenta(self): return SimpleNamespace(balance=80_000.0, equity=80_000.0)
        def tick(self): return SimpleNamespace(ask=cierre_bid + 2.5, bid=cierre_bid)
        def resumen_dia(self, _d, simbolo=None): return {"ops_hoy": 0, "pnl_hoy": 0.0, "balance_inicio_dia": 80_000.0}
        def cierres_ajenos_hoy(self, _d): return []
        def posiciones_propias(self): return []
        def posiciones_propias_todas(self): return []
        def perdidas_seguidas_hoy(self, _d): return 0
        def perdidas_simbolo_hoy(self, _d, _sym=None): return 0
        def riesgo_abierto_usd(self): return 0.0
        def abrir(self, lado, vol, d_sl, d_tp, comentario=""):
            opened.append((lado, vol))
            return {"ticket": 999, "deal": 1, "precio": cierre_bid + 2.5, "volumen": vol, "sl": 1400.0, "tp": 1700.0}

    est = Estado(tmp_path / "st_spread.json")
    tg = SimpleNamespace(enviar=lambda *_a, **_k: None)
    run_mod.ciclo(s, FakeMT(), tg, est, ahora=ahora, pausa_visual=0.0)
    assert len(opened) == 1 and opened[0][0] == 1, "COMPRA no debe descartarse por spread cuando BID no se movio"


def test_runner_agil_usa_cierre_m15_y_bid_vivo_no_h1_rezagado(tmp_path, monkeypatch):
    """Regresion 2026-12-25 14:15 BTCUSD/ETHUSD: cuando el cierre H1 (r.precio) queda
    >0.40 ATR M15 lejos del cierre de la vela M15 que disparo la senal, AGIL debe usar
    BID vivo para evaluar y cierre M15 (BID) como precio_nace en sn.revisar."""
    from mesa.news import InformeNoticias
    from mesa.sentiment import InformeSentimiento

    s = Settings(modo="demo", symbol="BTCUSD", simbolos=["BTCUSD"], agil=True, ciclo_seg=30,
                 hora_inicio=0, hora_fin=23, data_dir=tmp_path, log_dir=tmp_path,
                 max_posiciones=0, max_ops_dia=0, max_posiciones_global=0, max_ops_dia_global=0,
                 max_perdidas_seguidas=3, max_perdidas_simbolo_dia=2, racha_riesgo_mitad=2,
                 stop_diario_pct=0.0, max_riesgo_abierto_pct=0.0, min_sl_spreads=0.0,
                 max_mov_atr=0.25, agil_max_salto_ejecucion_r=1.0,
                 agil_riesgo_estandar_pct=0.15, agil_riesgo_aplus_pct=0.25)
    h1 = _velas(80, 48000.0, 2.0, "1h")
    h4 = _velas(80, 46000.0, 100.0, "4h")
    d1 = _velas(80, 40000.0, 200.0, "1D")
    # Simular que pasaron 15-45 min desde el cierre H1 y M15 ya subio +15 pts sobre h1.close[-1]
    m15 = _velas(80, float(h1["close"].iloc[-1]) + 15.0, 0.02, "15min", ruptura=0.55)
    cierre_m15 = float(m15["close"].iloc[-1])
    assert abs(cierre_m15 - float(h1["close"].iloc[-1])) > 10.0
    t_vela = m15.index[-1]
    ahora = (t_vela - timedelta(hours=2) + timedelta(minutes=15, seconds=3)).to_pydatetime()

    monkeypatch.setattr(run_mod.news, "calendario_cacheado", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod.news, "analizar", lambda *_a, **_k: InformeNoticias(resumen="ok", simbolo="BTCUSD"))
    monkeypatch.setattr(run_mod.sentiment, "analizar", lambda *_a, **_k: InformeSentimiento(resumen="ok", simbolo="BTCUSD", indicadores=[]))
    monkeypatch.setattr(run_mod.f2, "calcular", lambda *_a, **_k: SimpleNamespace(senal=0, motivo=lambda: "sin senal", vigente=False, dia=ahora, atr=10.0, cierre=49000.0))

    def correr_con_bid(bid_vivo: float, tag: str):
        opened = []
        class FakeMT:
            symbol = "BTCUSD"
            def velas(self, tf, n):
                return {"M15": m15, "H1": h1, "H4": h4, "D1": d1}[tf]
            def spread_usd(self): return 0.05
            def dia_servidor(self): return ahora.date()
            def mercado_abierto(self): return True
            def es_demo(self): return True
            def info(self):
                return SimpleNamespace(digits=2, trade_tick_value=0.01, trade_tick_size=0.01,
                                       volume_min=0.01, volume_step=0.01, volume_max=1000.0)
            def cuenta(self): return SimpleNamespace(balance=80_000.0, equity=80_000.0)
            def tick(self): return SimpleNamespace(ask=bid_vivo + 0.05, bid=bid_vivo)
            def resumen_dia(self, _d, simbolo=None): return {"ops_hoy": 0, "pnl_hoy": 0.0, "balance_inicio_dia": 80_000.0}
            def cierres_ajenos_hoy(self, _d): return []
            def posiciones_propias(self): return []
            def posiciones_propias_todas(self): return []
            def perdidas_seguidas_hoy(self, _d): return 0
            def perdidas_simbolo_hoy(self, _d, _sym=None): return 0
            def riesgo_abierto_usd(self): return 0.0
            def abrir(self, lado, vol, d_sl, d_tp, comentario=""):
                opened.append({"lado": lado, "vol": vol, "d_sl": d_sl, "d_tp": d_tp})
                return {"ticket": 1001, "deal": 1, "precio": bid_vivo + 0.05, "volumen": vol, "sl": bid_vivo - d_sl, "tp": bid_vivo + d_tp}
        est = Estado(tmp_path / f"st_{tag}.json")
        tg = SimpleNamespace(enviar=lambda *_a, **_k: None)
        fila = run_mod.ciclo(s, FakeMT(), tg, est, ahora=ahora, pausa_visual=0.0)
        return opened, fila, est

    # 1) BID vivo igual al cierre M15 (edad 3 s): NO debe descartarse como tarde aunque H1 close este lejos
    opened_ok, fila_ok, est_ok = correr_con_bid(cierre_m15, "fresca")
    assert len(opened_ok) == 1, f"Esperaba apertura fresca, fila={fila_ok}"
    assert est_ok.d["senales"]["BTCUSD"]["precio"] == round(cierre_m15, 8)

    # 2) BID vivo ya corrio +0.85 ATR M15 a favor tras cierre M15 (> 0.75 ATR): anti-tarde SI debe bloquearla
    atr_m15 = float(agil.calc_atr(m15, 14).iloc[-1])
    opened_late, fila_late, _ = correr_con_bid(cierre_m15 + 0.85 * atr_m15, "tarde")
    assert len(opened_late) == 0, f"Debio bloquear entrada perseguida, fila={fila_late}"
