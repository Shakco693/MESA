"""Tests del motor cuantitativo intradia AGIL, operacion 24/7 y monitoreo simultaneo."""
from __future__ import annotations
import threading, time
from datetime import datetime, timezone
from types import SimpleNamespace
import numpy as np, pandas as pd
from mesa import estrategia_agil as agil
from mesa.config import Settings
from mesa.journal import Estado
from mesa.runner import ciclo_mesa, en_horario

def _velas(n=80, inicio=100.0, paso=0.4, freq="15min", ruptura=0.0):
    idx = pd.date_range("2026-12-20 00:00", periods=n, freq=freq)
    closes = np.array([inicio + i * paso for i in range(n)], dtype=float)
    opens = closes - paso * 0.6
    highs = np.maximum(opens, closes) + abs(paso) * 0.5 + 0.2
    lows = np.minimum(opens, closes) - abs(paso) * 0.5 - 0.2
    if ruptura != 0.0:
        opens[-1] = closes[-2]
        closes[-1] = closes[-2] + ruptura
        highs[-1] = max(opens[-1], closes[-1]) + 0.05
        lows[-1] = min(opens[-1], closes[-1]) - 0.05
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)

def test_agil_ruptura_alcista_y_dedup():
    h1 = _velas(80, 100.0, 0.5, "1h")
    m15 = _velas(80, 130.0, 0.02, "15min", ruptura=0.55)
    c = float(m15["close"].iloc[-1])
    sig, mot = agil.evaluar(m15, h1, c, 0.1, "BTCUSD", set())
    assert sig is not None, mot
    assert sig.lado == 1 and sig.patron == "RUPTURA_M15"
    assert abs(sig.tp - sig.entrada) / abs(sig.entrada - sig.stop) >= 1.5
    sig2, mot2 = agil.evaluar(m15, h1, c, 0.1, "BTCUSD", {f"BTCUSD|{sig.t}"})
    assert sig2 is None and "ya evaluada" in mot2

def test_agil_anti_tarde():
    h1 = _velas(80, 100.0, 0.5, "1h")
    m15 = _velas(80, 130.0, 0.02, "15min", ruptura=0.55)
    c = float(m15["close"].iloc[-1])
    sig, mot = agil.evaluar(m15, h1, c + 5.0, 0.1, "BTCUSD", set())
    assert sig is None and "tarde" in mot

def test_agil_ruptura_bajista():
    h1 = _velas(80, 200.0, -0.5, "1h")
    m15 = _velas(80, 160.0, -0.02, "15min", ruptura=-0.55)
    c = float(m15["close"].iloc[-1])
    sig, mot = agil.evaluar(m15, h1, c, 0.1, "BTCUSD", set())
    assert sig is not None and sig.lado == -1 and sig.patron == "RUPTURA_M15", mot
    # ETHUSD evita vender en la parte baja del rango reciente.
    sig_eth, mot_eth = agil.evaluar(m15, h1, c, 0.1, "ETHUSD", set())
    assert sig_eth is None and "venta cerca del minimo" in mot_eth

def test_horario_24_7():
    s = Settings(hora_inicio=0, hora_fin=23)
    assert all(en_horario(s, datetime(2026, 12, 22, h, 30, tzinfo=timezone.utc)) for h in range(24))

def test_ciclo_mesa_paralelo(tmp_path, monkeypatch):
    s = Settings(simbolos=["BTCUSD", "US100Cash", "GOLD", "ETHUSD"], data_dir=tmp_path)
    est = Estado(tmp_path / "state.json")
    activos, max_act, lock = 0, 0, threading.Lock()
    class FakeMT:
        def __init__(self, sym="BTCUSD"): self.symbol = sym
        def para(self, sym): return FakeMT(sym)
        def mercado_abierto(self): return True
    def fake_ciclo(s_, m_, tg_, est_, ahora_=None, simulacro=False, pausa_visual=0.0):
        nonlocal activos, max_act
        with lock:
            activos += 1; max_act = max(max_act, activos)
        time.sleep(0.08)
        with lock:
            activos -= 1
        return {"simbolo": m_.symbol, "accion": "ESPERAR", "confianza": 0, "precio": 100.0, "motivo_ejecucion": "ESPERAR"}
    monkeypatch.setattr("mesa.runner.ciclo", fake_ciclo)
    hechos = set()
    filas = ciclo_mesa(s, FakeMT(), SimpleNamespace(), est, hechos=hechos)
    assert len(filas) == 4 and hechos == {"BTCUSD", "US100Cash", "GOLD", "ETHUSD"} and max_act >= 2


def test_agil_pullback_alcista():
    h1 = _velas(80, 100.0, 0.8, "1h")
    m15 = _velas(80, 150.0, 0.08, "15min")
    ema20 = m15["close"].ewm(span=20, adjust=False).mean().iloc[-2]
    m15.iloc[-3, m15.columns.get_loc("high")] = m15["high"].iloc[-3] + 5.0
    m15.iloc[-1, m15.columns.get_loc("open")] = ema20 - 0.05
    m15.iloc[-1, m15.columns.get_loc("low")] = ema20 - 0.25
    m15.iloc[-1, m15.columns.get_loc("close")] = ema20 + 0.65
    m15.iloc[-1, m15.columns.get_loc("high")] = ema20 + 0.80
    sig, mot = agil.evaluar(m15, h1, float(m15["close"].iloc[-1]), 0.05, "EURUSD", set())
    assert sig is not None and sig.lado == 1 and sig.patron == "PULLBACK_M15", mot

def test_gestionar_agil_mueve_be():
    from mesa.runner import gestionar_agil
    mov = []
    pos = SimpleNamespace(ticket=99, symbol="BTCUSD", comment="mesa_agil", type=0, price_open=100.0, sl=95.0, price_current=105.5)
    class F:
        def posiciones_propias(self): return [pos]
        def modificar_sl(self, p, sl): mov.append((p.ticket, sl))
    # En +1.10R (< +1.40R): aplica de-risk a -0.35R (98.25) en lugar de ahogar en BE pegado al spread
    gestionar_agil(Settings(agil=True), F())
    assert mov == [(99, 98.25)]
    # En +1.40R (107.0) con sl_inicial=95.0: mueve a BE protegido (+0.15R = 100.75)
    mov.clear()
    pos.sl = 95.0
    pos.price_current = 107.0
    gestionar_agil(Settings(agil=True), F())
    assert mov == [(99, 100.75)]

def test_ciclo_mesa_salta_mercado_cerrado(tmp_path, monkeypatch):
    s = Settings(simbolos=["BTCUSD", "GOLD", "ETHUSD", "US100Cash"], data_dir=tmp_path)
    est = Estado(tmp_path / "state.json")
    class F:
        def __init__(self, sym="BTCUSD"): self.symbol = sym
        def para(self, sym): return F(sym)
        def mercado_abierto(self): return self.symbol in ("BTCUSD", "ETHUSD")
    monkeypatch.setattr("mesa.runner.ciclo", lambda s_, m_, *a, **k: {"simbolo": m_.symbol, "accion": "ESPERAR", "confianza": 0})
    filas = ciclo_mesa(s, F(), SimpleNamespace(), est, hechos=set())
    assert {f["simbolo"] for f in filas} == {"BTCUSD", "ETHUSD"}
    assert est.d["instrumentos"]["GOLD"]["estado"] == "mercado cerrado"

def test_config_carga_agil(monkeypatch, tmp_path):
    from mesa.config import load_settings
    ef = tmp_path / ".env"
    ef.write_text("AGIL=1\nCONSENSO=0\nHORA_INICIO=0\nHORA_FIN=23\n", encoding="utf-8")
    monkeypatch.delenv("AGIL", raising=False); monkeypatch.delenv("CONSENSO", raising=False)
    s = load_settings(ef)
    assert s.agil is True and s.consenso is False

def test_modificar_sl_evita_10025_sin_cambio():
    from mesa.mt5_client import MT5
    enviados = []
    class FakeMT5:
        TRADE_ACTION_SLTP = 6
        TRADE_RETCODE_DONE = 10009
        TRADE_RETCODE_NO_CHANGES = 10025
        def symbol_info(self, sym):
            return SimpleNamespace(digits=2, point=0.01)
        def order_send(self, req):
            enviados.append(req)
            return SimpleNamespace(retcode=self.retcode, comment="ok")
    fake = FakeMT5()
    fake.retcode = 10009
    mt = MT5.__new__(MT5)
    mt.s = Settings(magic=123)
    mt.mt5 = fake
    pos = SimpleNamespace(ticket=655130806, symbol="BTCUSD", sl=47829.02, tp=56310.11, magic=123)
    # Same rounded SL -> skipped, no order_send
    assert mt.modificar_sl(pos, 47829.024) is False
    assert enviados == []
    # Delta smaller than 10*point (0.10) -> skipped
    assert mt.modificar_sl(pos, 47829.08) is False
    assert enviados == []
    # Real move (>= 0.10) -> sent
    assert mt.modificar_sl(pos, 47830.00) is True
    assert len(enviados) == 1 and enviados[0]["sl"] == 47830.0
    # Broker 10025 -> returns False without raising
    fake.retcode = 10025
    assert mt.modificar_sl(pos, 47831.00) is False


def test_agil_giro_bajista_con_h1_alcista_rezagado(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(agil, "clasificar_regimen_h1", lambda _h1: SimpleNamespace(regimen=agil.REGIMEN_TRANSICION, adx_h1=21.0, atr_ratio=1.0, motivo="trans"))
    h1 = _velas(80, 100.0, 0.8, "1h")
    m15 = _velas(80, 160.0, 0.08, "15min")
    ema20 = float(m15["close"].ewm(span=20, adjust=False).mean().iloc[-2])
    m15.iloc[-1, m15.columns.get_loc("open")] = ema20 + 0.10
    m15.iloc[-1, m15.columns.get_loc("high")] = ema20 + 0.15
    m15.iloc[-1, m15.columns.get_loc("close")] = ema20 - 0.85
    m15.iloc[-1, m15.columns.get_loc("low")] = ema20 - 0.90
    c = float(m15["close"].iloc[-1])
    sig, mot = agil.evaluar(m15, h1, c, 0.05, "EURUSD", set())
    assert sig is not None and sig.lado == -1 and sig.patron in ("GIRO_M15", "RUPTURA_M15"), mot


def test_agil_acepta_movimiento_intradia_calibrado_y_retroceso_mejor_precio():
    h1 = _velas(80, 100.0, 0.5, "1h")
    m15 = _velas(80, 130.0, 0.0, "15min", ruptura=0.50)
    c = float(m15["close"].iloc[-1])
    atr_m15 = float(agil.calc_atr(m15, 14).iloc[-1])
    sig_ok, mot_ok = agil.evaluar(m15, h1, c + 0.50 * atr_m15, 0.1, "GOLD", set())
    assert sig_ok is not None, mot_ok
    sig_ret, mot_ret = agil.evaluar(m15, h1, c - 0.40 * atr_m15, 0.1, "GOLD", set())
    assert sig_ret is not None, mot_ret
    sig_late, mot_late = agil.evaluar(m15, h1, c + 0.90 * atr_m15, 0.1, "GOLD", set())
    assert sig_late is None and "tarde" in mot_late, mot_late


def test_agil_permite_pullback_m15_con_h1_rezagado_en_riesgo_estandar():
    # Patron ganador US100Cash (#656009855): M15 gira alcista con pullback limpio a EMA20 mientras H1 sigue bajista
    h1 = _velas(80, 200.0, -0.8, "1h")
    m15 = _velas(80, 150.0, 0.08, "15min")
    ema20 = float(m15["close"].ewm(span=20, adjust=False).mean().iloc[-2])
    m15.iloc[-3, m15.columns.get_loc("high")] = m15["high"].iloc[-3] + 5.0
    m15.iloc[-1, m15.columns.get_loc("open")] = ema20 - 0.05
    m15.iloc[-1, m15.columns.get_loc("low")] = ema20 - 0.25
    m15.iloc[-1, m15.columns.get_loc("close")] = ema20 + 0.65
    m15.iloc[-1, m15.columns.get_loc("high")] = ema20 + 0.80
    sig, mot = agil.evaluar(m15, h1, float(m15["close"].iloc[-1]), 0.05, "EURUSD", set())
    assert sig is not None and sig.patron == "PULLBACK_M15" and sig.lado == 1, mot
    assert sig.calidad == agil.CALIDAD_ESTANDAR and sig.h1_alineado is False
    assert "H1 rezagado" in sig.motivo
    assert agil.riesgo_pct_agil(Settings(), sig.calidad) == 0.15


def test_agil_pullback_m15_con_h1_alineado_en_riesgo_aplus():
    h1 = _velas(80, 100.0, 0.8, "1h")
    m15 = _velas(80, 150.0, 0.08, "15min")
    ema20 = float(m15["close"].ewm(span=20, adjust=False).mean().iloc[-2])
    m15.iloc[-3, m15.columns.get_loc("high")] = m15["high"].iloc[-3] + 5.0
    m15.iloc[-1, m15.columns.get_loc("open")] = ema20 - 0.05
    m15.iloc[-1, m15.columns.get_loc("low")] = ema20 - 0.25
    m15.iloc[-1, m15.columns.get_loc("close")] = ema20 + 0.65
    m15.iloc[-1, m15.columns.get_loc("high")] = ema20 + 0.80
    sig, mot = agil.evaluar(m15, h1, float(m15["close"].iloc[-1]), 0.05, "EURUSD", set())
    assert sig is not None and sig.patron == "PULLBACK_M15" and sig.lado == 1, mot
    assert sig.calidad == agil.CALIDAD_APLUS and sig.h1_alineado is True
    assert "H1 alineado" in sig.motivo
    assert agil.riesgo_pct_agil(Settings(), sig.calidad) == 0.25


def test_agil_us100_bloquea_sesion_asiatica_y_permite_londres_ny():
    h1 = _velas(80, 100.0, 0.8, "1h")

    def _pb_en_hora(hora_utc: int) -> pd.DataFrame:
        m15 = _velas(80, 150.0, 0.08, "15min")
        fin = pd.Timestamp(f"2026-12-23 {hora_utc:02d}:30:00", tz="UTC")
        m15.index = pd.date_range(end=fin, periods=len(m15), freq="15min")
        ema20 = float(m15["close"].ewm(span=20, adjust=False).mean().iloc[-2])
        m15.iloc[-3, m15.columns.get_loc("high")] = m15["high"].iloc[-3] + 5.0
        m15.iloc[-1, m15.columns.get_loc("open")] = ema20 - 0.05
        m15.iloc[-1, m15.columns.get_loc("low")] = ema20 - 0.25
        m15.iloc[-1, m15.columns.get_loc("close")] = ema20 + 0.65
        m15.iloc[-1, m15.columns.get_loc("high")] = ema20 + 0.80
        return m15

    # Horas asiaticas (03..07 UTC): solo compra PULLBACK_M15 valida.
    for hr in (3, 4, 5, 6, 7):
        m15_asia = _pb_en_hora(hr)
        c_asia = float(m15_asia["close"].iloc[-1])
        sig, mot = agil.evaluar(m15_asia, h1, c_asia, 0.05, "US100Cash", set())
        assert sig is not None and sig.patron == "PULLBACK_M15" and sig.lado == 1, (hr, mot)
        # Con H4 contrario o en un horario personalizado sigue bloqueada.
        sig, mot = agil.evaluar(m15_asia, h1, c_asia, 0.05, "US100Cash", set(), tend_h4=-1)
        assert sig is None and "sesion asiatica" in mot, (hr, mot)
        sig, mot = agil.evaluar(m15_asia, h1, c_asia, 0.05, "US100Cash", set(), us100_bloqueo_horas_utc=(hr,))
        assert sig is None and "sesion asiatica" in mot, (hr, mot)

    # Londres (10:30 UTC = 04:30 UTC-6) y Nueva York (15:30 UTC = 09:30 UTC-6) permitidas
    for hr in (10, 15):
        m15_ok = _pb_en_hora(hr)
        sig, mot = agil.evaluar(m15_ok, h1, float(m15_ok["close"].iloc[-1]), 0.05, "US100Cash", set())
        assert sig is not None and sig.patron == "PULLBACK_M15", (hr, mot)

    # Otros instrumentos (ej. BTCUSD) no son bloqueados en hora asiatica
    m15_btc = _pb_en_hora(5)
    sig_btc, mot_btc = agil.evaluar(m15_btc, h1, float(m15_btc["close"].iloc[-1]), 0.05, "BTCUSD", set())
    assert sig_btc is not None, mot_btc


def test_agil_bloquea_vela_climax():
    h1 = _velas(80, 100.0, 0.5, "1h")
    m15 = _velas(80, 130.0, 0.05, "15min", ruptura=3.5)
    c = float(m15["close"].iloc[-1])
    sig, mot = agil.evaluar(m15, h1, c, 0.1, "GOLD", set())
    assert sig is None and "climax" in mot, mot


def test_agil_bloquea_extension_actual_sobre_ema20():
    h1 = _velas(80, 100.0, 0.5, "1h")
    m15 = _velas(80, 130.0, 0.12, "15min", ruptura=0.55)
    c = float(m15["close"].iloc[-1])
    sig, mot = agil.evaluar(m15, h1, c, 0.1, "BTCUSD", set())
    assert sig is None and "extendido" in mot, mot


def test_agil_bloquea_mecha_rechazo_en_pullback_y_ruptura():
    # Pullback alcista con mecha superior > 35% del rango
    h1 = _velas(80, 100.0, 0.8, "1h")
    m15_pb = _velas(80, 150.0, 0.08, "15min")
    ema20 = float(m15_pb["close"].ewm(span=20, adjust=False).mean().iloc[-2])
    m15_pb.iloc[-3, m15_pb.columns.get_loc("high")] = m15_pb["high"].iloc[-3] + 5.0
    m15_pb.iloc[-1, m15_pb.columns.get_loc("open")] = ema20 - 0.05
    m15_pb.iloc[-1, m15_pb.columns.get_loc("low")] = ema20 - 0.20
    m15_pb.iloc[-1, m15_pb.columns.get_loc("close")] = ema20 + 0.50
    m15_pb.iloc[-1, m15_pb.columns.get_loc("high")] = ema20 + 1.80
    sig_pb, mot_pb = agil.evaluar(m15_pb, h1, float(m15_pb["close"].iloc[-1]), 0.05, "US100Cash", set())
    assert sig_pb is None and "sin patron" in mot_pb, mot_pb

    # Ruptura alcista con mecha superior > 35% del rango
    m15_rup = _velas(80, 130.0, 0.02, "15min", ruptura=0.55)
    m15_rup.iloc[-1, m15_rup.columns.get_loc("high")] = float(m15_rup["close"].iloc[-1]) + 0.60
    sig_rup, mot_rup = agil.evaluar(m15_rup, h1, float(m15_rup["close"].iloc[-1]), 0.1, "GOLD", set())
    assert sig_rup is None and "sin patron" in mot_rup, mot_rup


def test_news_cache_compartida_y_backoff_429(monkeypatch):
    from mesa import news
    news.limpiar_cache_rss()
    calls = {"n": 0}
    rss_xml = "<rss><channel><item><title>Bitcoin rises</title><pubDate>Tue, 22 Dec 2026 23:00:00 GMT</pubDate><link>https://x</link></item></channel></rss>"
    ahora = datetime(2026, 12, 22, 23, 30, tzinfo=timezone.utc)
    def fake_get(url, timeout=12, headers=None):
        calls["n"] += 1
        return SimpleNamespace(text=rss_xml, raise_for_status=lambda: None)
    monkeypatch.setattr(news.requests, "get", fake_get)
    news.descargar(6.0, ahora, "BTCUSD")
    n_btc = calls["n"]
    news.descargar(6.0, ahora, "ETHUSD")
    assert calls["n"] == n_btc
    news.limpiar_cache_rss()
    calls_429 = {"n": 0}
    class Err429(Exception):
        response = SimpleNamespace(status_code=429)
    def fake_429(url, timeout=12, headers=None):
        calls_429["n"] += 1
        raise Err429("429 Too Many Requests")
    monkeypatch.setattr(news.requests, "get", fake_429)
    news.descargar(6.0, ahora, "BTCUSD")
    n1 = calls_429["n"]
    news.descargar(6.0, ahora + pd.Timedelta(minutes=2), "ETHUSD")
    assert calls_429["n"] == n1


def test_rr_objetivo_agil_es_2():
    assert agil.RR_OBJETIVO == 2.0


def test_anti_cobertura_bloquea_direccion_contraria_mismo_y_otro_magic():
    from types import SimpleNamespace
    from mesa import runner

    class FakeMT:
        def __init__(self, sym_pos, own_pos):
            self._sym = sym_pos
            self._own = own_pos

        def posiciones_simbolo(self):
            return list(self._sym)

        def posiciones_propias(self):
            return list(self._own)

    # BUY abierta por MESA -> SELL bloqueada por anti-cobertura
    pos_buy = SimpleNamespace(ticket=101, type=0, magic=777, symbol="BTCUSD")
    mt_buy = FakeMT([pos_buy], [pos_buy])
    mot = runner._conflicto_posicion_abierta(mt_buy, -1)
    assert mot is not None and "anti-cobertura" in mot

    # SELL abierta por otro EA/magic -> BUY bloqueada por anti-cobertura
    pos_sell_otro = SimpleNamespace(ticket=202, type=1, magic=999, symbol="ETHUSD")
    mt_sell_otro = FakeMT([pos_sell_otro], [])
    mot2 = runner._conflicto_posicion_abierta(mt_sell_otro, 1)
    assert mot2 is not None and "anti-cobertura" in mot2

    # Misma direccion con posicion abierta -> bloqueada (max 1 posicion activa por simbolo)
    mot3 = runner._conflicto_posicion_abierta(mt_buy, 1)
    assert mot3 is not None and "máx 1 posición activa" in mot3

    # Sin posiciones abiertas en el simbolo -> permitido
    mt_vacio = FakeMT([], [])
    assert runner._conflicto_posicion_abierta(mt_vacio, 1) is None
    assert runner._conflicto_posicion_abierta(mt_vacio, -1) is None

def test_agil_gold_rollover_utc_bloqueado():
    h1 = _velas(80, 100.0, 0.5, "1h")
    m15 = _velas(80, 130.0, 0.02, "15min", ruptura=0.55)
    # Mover el indice para que la ultima vela caiga a las 21:45 UTC (ventana rollover GOLD 21-22 UTC)
    m15.index = pd.date_range("2026-12-20 02:00", periods=len(m15), freq="15min", tz="UTC")
    assert m15.index[-1].hour == 21
    c = float(m15["close"].iloc[-1])
    sig, mot = agil.evaluar(m15, h1, c, 0.1, "GOLD", set())
    assert sig is None and "rollover GOLD" in mot
    # BTCUSD no debe bloquearse en esa hora
    sig_btc, _ = agil.evaluar(m15, h1, c, 0.1, "BTCUSD", set())
    assert sig_btc is not None


def test_agil_gold_spread_atr_alto_bloqueado():
    h1 = _velas(80, 100.0, 0.5, "1h")
    m15 = _velas(80, 130.0, 0.02, "15min", ruptura=0.55)
    c = float(m15["close"].iloc[-1])
    # Spread exagerado (> 30% del ATR M15) bloquea GOLD
    sig, mot = agil.evaluar(m15, h1, c, 0.25, "GOLD", set())
    assert sig is None and "spread/ATR GOLD" in mot


def test_agil_gold_bloquea_ruptura_en_todas_las_sesiones():
    """GOLD en AGIL opera solo PULLBACK_M15 (BUY+SELL); RUPTURA_M15 queda bloqueada en cualquier sesion."""
    from mesa.mt5_client import TZ_SERVER

    h1 = _velas(80, 3650.0, -0.5, "1h")
    m15 = _velas(80, 3620.0, -0.12, "15min", ruptura=-0.55)

    for ts in ("2026-12-24 02:45:00", "2026-12-23 10:00:00", "2026-12-23 22:00:00"):
        m15_srv = m15.copy()
        m15_srv.index = pd.date_range(end=pd.Timestamp(ts), periods=len(m15_srv), freq="15min")
        sig_srv, mot_srv = agil.evaluar(m15_srv, h1, float(m15_srv["close"].iloc[-1]), 0.1, "GOLD", set(), tz_velas=TZ_SERVER)
        assert sig_srv is None and "solo PULLBACK_M15" in mot_srv and "RUPTURA_M15" in mot_srv, (ts, mot_srv)


def test_agil_gold_pullback_alcista_londres_ny_y_rollover_tz_server():
    """GOLD PULLBACK_M15 alcista permitido en NY (20:00 UTC) y Londres (08:00 UTC), bloqueado en rollover (21:00 UTC)."""
    from mesa.mt5_client import TZ_SERVER

    h1 = _velas(80, 3580.0, 0.8, "1h")
    m15 = _velas(80, 3610.0, 0.08, "15min")
    ema20 = float(m15["close"].ewm(span=20, adjust=False).mean().iloc[-2])
    m15.iloc[-3, m15.columns.get_loc("high")] = m15["high"].iloc[-3] + 5.0
    m15.iloc[-1, m15.columns.get_loc("open")] = ema20 - 0.05
    m15.iloc[-1, m15.columns.get_loc("low")] = ema20 - 0.25
    m15.iloc[-1, m15.columns.get_loc("close")] = ema20 + 0.65
    m15.iloc[-1, m15.columns.get_loc("high")] = ema20 + 0.80

    # NY: 22:00 XM = 20:00 UTC -> permitido
    m15_ny = m15.copy()
    m15_ny.index = pd.date_range(end=pd.Timestamp("2026-12-23 22:00:00"), periods=len(m15_ny), freq="15min")
    sig_ny, mot_ny = agil.evaluar(m15_ny, h1, float(m15_ny["close"].iloc[-1]), 0.05, "GOLD", set(), tz_velas=TZ_SERVER)
    assert sig_ny is not None and sig_ny.patron == "PULLBACK_M15" and sig_ny.lado == 1, mot_ny

    # Londres: 10:00 XM = 08:00 UTC -> permitido
    m15_lon = m15.copy()
    m15_lon.index = pd.date_range(end=pd.Timestamp("2026-12-23 10:00:00"), periods=len(m15_lon), freq="15min")
    sig_lon, mot_lon = agil.evaluar(m15_lon, h1, float(m15_lon["close"].iloc[-1]), 0.05, "GOLD", set(), tz_velas=TZ_SERVER)
    assert sig_lon is not None and sig_lon.patron == "PULLBACK_M15" and sig_lon.lado == 1, mot_lon

    # Rollover real de GOLD: 23:00 XM = 21:00 UTC -> bloqueada por rollover
    m15_roll = m15.copy()
    m15_roll.index = pd.date_range(end=pd.Timestamp("2026-12-23 23:00:00"), periods=len(m15_roll), freq="15min")
    sig_roll, mot_roll = agil.evaluar(m15_roll, h1, float(m15_roll["close"].iloc[-1]), 0.05, "GOLD", set(), tz_velas=TZ_SERVER)
    assert sig_roll is None and "rollover GOLD" in mot_roll and "21 UTC" in mot_roll, mot_roll


def test_agil_gold_permite_pullback_en_asia_caso_655290837():
    """Replica #655290837: GOLD PULLBACK_M15 bajista en sesion asiatica (03:45 UTC / 05:45 XM) -> permitido."""
    from mesa.mt5_client import TZ_SERVER

    h1 = _velas(80, 3650.0, -0.8, "1h")
    m15 = _velas(80, 3610.0, -0.08, "15min")
    m15.index = pd.date_range(end=pd.Timestamp("2026-12-23 05:45:00"), periods=len(m15), freq="15min")
    ema20 = float(m15["close"].ewm(span=20, adjust=False).mean().iloc[-2])
    m15.iloc[-3, m15.columns.get_loc("low")] = m15["low"].iloc[-3] - 5.0
    m15.iloc[-1, m15.columns.get_loc("open")] = ema20 + 0.05
    m15.iloc[-1, m15.columns.get_loc("high")] = ema20 + 0.25
    m15.iloc[-1, m15.columns.get_loc("close")] = ema20 - 0.65
    m15.iloc[-1, m15.columns.get_loc("low")] = ema20 - 0.80
    sig, mot = agil.evaluar(m15, h1, float(m15["close"].iloc[-1]), 0.05, "GOLD", set(), tz_velas=TZ_SERVER)
    assert sig is not None and sig.patron == "PULLBACK_M15" and sig.lado == -1, mot
