
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import numpy as np
import pandas as pd
import pytest

from mesa import estrategia_agil as agil
from mesa.config import Settings
from mesa.journal import Estado
from mesa.runner import gestionar_agil


def _mk_h1(trend: int = 1, n: int = 80, base: float = 50000.0, step: float = 60.0):
    idx = pd.date_range("2026-12-01 00:00", periods=n, freq="1h", tz="UTC")
    closes = base + trend * np.arange(n, dtype=float) * step
    opens = closes - trend * (step * 0.4)
    highs = np.maximum(opens, closes) + step * 1.2
    lows = np.minimum(opens, closes) - step * 1.2
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)


def _mk_m15_ruptura(trend: int = 1, n: int = 60, base: float = 54000.0, step: float = 15.0):
    idx = pd.date_range("2026-12-04 00:00", periods=n, freq="15min", tz="UTC")
    closes = np.full(n, base, dtype=float)
    opens = np.full(n, base, dtype=float)
    highs = np.full(n, base + step * 0.5, dtype=float)
    lows = np.full(n, base - step * 0.5, dtype=float)
    df = pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)
    if trend > 0:
        o = base + step * 0.1
        c = base + step * 1.1
        h = c + step * 0.05
        l = o - step * 0.05
    else:
        o = base - step * 0.1
        c = base - step * 1.1
        l = c - step * 0.05
        h = o + step * 0.05
    df.iloc[-1] = [o, h, l, c]
    return df


@pytest.mark.parametrize("sym", ["BTCUSD", "ETHUSD"])
def test_cripto_usa_sl_atr_h1_y_tp_12r(sym):
    h1 = _mk_h1(trend=1, base=50000.0 if sym == "BTCUSD" else 2000.0, step=60.0 if sym == "BTCUSD" else 4.0)
    m15 = _mk_m15_ruptura(trend=1, base=float(h1["close"].iloc[-1]), step=15.0 if sym == "BTCUSD" else 1.0)
    c = float(m15["close"].iloc[-1])
    sig, mot = agil.evaluar(m15, h1, c, 1.0 if sym == "BTCUSD" else 0.1, sym, set(), tend_h1=1, tend_h4=1)
    assert sig is not None, mot
    assert sig.atr_h1 > 0
    dist_sl = abs(sig.entrada - sig.stop)
    dist_tp = abs(sig.tp - sig.entrada)
    assert dist_sl == pytest.approx(agil.CRIPTO_SL_ATR_H1 * sig.atr_h1, rel=1e-4)
    assert dist_tp / dist_sl == pytest.approx(agil.CRIPTO_RR_OBJETIVO, rel=1e-4)


def test_cripto_bloquea_desalineacion_h1_o_h4():
    h1 = _mk_h1(trend=1)
    m15 = _mk_m15_ruptura(trend=1, base=float(h1["close"].iloc[-1]))
    c = float(m15["close"].iloc[-1])
    # H4 en contra bloquea cripto
    sig_h4, mot_h4 = agil.evaluar(m15, h1, c, 1.0, "BTCUSD", set(), tend_h1=1, tend_h4=-1)
    assert sig_h4 is None and "H4" in mot_h4
    # H1 en contra bloquea cripto
    h1_baj = _mk_h1(trend=-1)
    sig_h1, mot_h1 = agil.evaluar(m15, h1_baj, c, 1.0, "ETHUSD", set(), tend_h1=-1, tend_h4=1)
    assert sig_h1 is None and ("H1" in mot_h1 or "contratendencia" in mot_h1)


def _mk_m15_pullback(trend: int = 1, base: float = 3600.0, step: float = 0.5, n: int = 80) -> pd.DataFrame:
    idx = pd.date_range("2026-12-10 12:00", periods=n, freq="15min", tz="UTC")
    drift = step * 0.15
    closes = [base + trend * drift * i for i in range(n)]
    df = pd.DataFrame(
        {
            "open": [c - trend * drift * 0.4 for c in closes],
            "high": [c + step * 0.8 for c in closes],
            "low": [c - step * 0.8 for c in closes],
            "close": closes,
        },
        index=idx,
    )
    ema20 = float(df["close"].ewm(span=20, adjust=False).mean().iloc[-2])
    if trend > 0:
        df.iloc[-3, df.columns.get_loc("high")] = df["high"].iloc[-3] + step * 8.0
        df.iloc[-1, df.columns.get_loc("open")] = ema20 - step * 0.1
        df.iloc[-1, df.columns.get_loc("low")] = ema20 - step * 0.4
        df.iloc[-1, df.columns.get_loc("close")] = ema20 + step * 1.1
        df.iloc[-1, df.columns.get_loc("high")] = ema20 + step * 1.25
    else:
        df.iloc[-3, df.columns.get_loc("low")] = df["low"].iloc[-3] - step * 8.0
        df.iloc[-1, df.columns.get_loc("open")] = ema20 + step * 0.1
        df.iloc[-1, df.columns.get_loc("high")] = ema20 + step * 0.4
        df.iloc[-1, df.columns.get_loc("close")] = ema20 - step * 1.1
        df.iloc[-1, df.columns.get_loc("low")] = ema20 - step * 1.25
    return df


@pytest.mark.parametrize("sym,base,step,step_m15,spr,trend", [
    ("GOLD", 3600.0, 2.0, 0.5, 0.05, 1),
    ("GOLD", 3600.0, 2.0, 0.5, 0.05, -1),
    ("US100Cash", 27000.0, 15.0, 4.0, 0.5, 1),
])
def test_gold_y_us100_usan_perfil_h1_golazos(sym, base, step, step_m15, spr, trend):
    h1 = _mk_h1(trend=trend, base=base, step=step)
    if sym in ("GOLD", "US100Cash"):
        m15 = _mk_m15_pullback(trend=trend, base=float(h1["close"].iloc[-1]), step=step_m15)
    else:
        m15 = _mk_m15_ruptura(trend=trend, base=float(h1["close"].iloc[-1]), step=step_m15)
    c = float(m15["close"].iloc[-1])
    # H4 en contra bloquea perfil H1
    sig_blk, mot_blk = agil.evaluar(m15, h1, c, spr, sym, set(), us100_bloqueo_horas_utc=(), gold_ruptura_asia_horas_utc=(), tend_h1=trend, tend_h4=-trend)
    assert sig_blk is None and "H4" in mot_blk
    # H1+H4 alineados -> usa SL 1.5*ATR_H1 y TP 12R
    sig, mot = agil.evaluar(m15, h1, c, spr, sym, set(), us100_bloqueo_horas_utc=(), gold_ruptura_asia_horas_utc=(), tend_h1=trend, tend_h4=trend)
    assert sig is not None and sig.lado == trend, mot
    if sym == "GOLD":
        assert sig.patron == "PULLBACK_M15"
    assert sig.atr_h1 > 0
    dist_sl = abs(sig.entrada - sig.stop)
    dist_tp = abs(sig.tp - sig.entrada)
    assert dist_sl == pytest.approx(agil.CRIPTO_SL_ATR_H1 * sig.atr_h1, rel=1e-4)
    assert dist_tp / dist_sl == pytest.approx(agil.CRIPTO_RR_OBJETIVO, rel=1e-4)


def test_us100_bloquea_ventas_agil_solo_compras():
    h1 = _mk_h1(trend=-1, base=27000.0, step=15.0)
    m15 = _mk_m15_pullback(trend=-1, base=float(h1["close"].iloc[-1]), step=4.0)
    c = float(m15["close"].iloc[-1])
    sig, mot = agil.evaluar(m15, h1, c, 0.5, "US100Cash", set(), us100_bloqueo_horas_utc=(), tend_h1=-1, tend_h4=-1)
    assert sig is None and "solo compras" in mot


def test_simbolo_fuera_de_perfil_h1_mantiene_escala_m15():
    h1 = _mk_h1(trend=1, base=1.1000, step=0.0005)
    m15 = _mk_m15_ruptura(trend=1, base=float(h1["close"].iloc[-1]), step=0.0001)
    c = float(m15["close"].iloc[-1])
    sig, mot = agil.evaluar(m15, h1, c, 0.00001, "EURUSD", set(), tend_h1=1, tend_h4=-1)
    assert sig is not None, mot
    assert sig.atr_h1 == 0.0
    dist_sl = abs(sig.entrada - sig.stop)
    dist_tp = abs(sig.tp - sig.entrada)
    assert dist_sl == pytest.approx(agil.SL_ATR * sig.atr_m15, rel=1e-4)
    assert dist_tp / dist_sl == pytest.approx(agil.RR_OBJETIVO, rel=1e-4)


def test_calcular_trailing_cripto_h1_be_y_runner_golazo():
    # BUY entrada 50000, atr_h1=400, dist_r=600 (1.5 ATR H1), sl_ini=49400
    # 1) En +1.5R (50900): todavia no mueve a BE (umbral +2.0R) ni trailing (50900 - 2000 = 48900 < 49400)
    sl1, m1 = agil.calcular_trailing_cripto_h1(1, 50000.0, 600.0, 400.0, 50900.0, 1.5, 49400.0, 50900.0)
    assert sl1 is None and m1 is None
    # 2) En +2.0R (51200): activa BE protegido (+0.15R = 50090)
    sl2, m2 = agil.calcular_trailing_cripto_h1(1, 50000.0, 600.0, 400.0, 51200.0, 2.0, 49400.0, 51200.0)
    assert m2 == "be_cripto_h1" and sl2 == pytest.approx(50090.0)
    # 3) En +6.0R (53600): trailing 5.0 * 400 = 2000 -> SL sube a 51600 (+2.67R asegurado)
    sl3, m3 = agil.calcular_trailing_cripto_h1(1, 50000.0, 600.0, 400.0, 53600.0, 6.0, 50090.0, 53500.0)
    assert m3 == "trailing_cripto_h1" and sl3 == pytest.approx(51600.0)


def test_gestionar_agil_cripto_h1_no_corta_por_timestop_ni_parcial_temprano(tmp_path):
    est = Estado(tmp_path / "state.json")
    t0 = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
    est["agil_abiertas"] = {
        "701": {
            "simbolo": "BTCUSD", "entrada": 50000.0, "sl_inicial": 49400.0, "tp_inicial": 57200.0,
            "lado": 1, "t": t0.isoformat(), "parcial_tomado": False, "derisk_aplicado": False,
            "atr_h1": 400.0, "max_precio": 50000.0, "perfil": "cripto_h1",
        }
    }
    pos = SimpleNamespace(
        ticket=701, symbol="BTCUSD", comment="mesa_agil", type=0, volume=0.20,
        price_open=50000.0, sl=49400.0, tp=57200.0, price_current=50840.0  # +1.40R tras 3 horas
    )
    cerrados, parciales, movs = [], [], []
    class FakeMT:
        symbol = "BTCUSD"
        def posiciones_propias(self): return [pos]
        def cerrar(self, p): cerrados.append(p.ticket)
        def cerrar_parcial(self, p, v): parciales.append((p.ticket, v)); return {"precio": p.price_current}
        def modificar_sl(self, p, sl): movs.append((p.ticket, sl)); p.sl = sl
        def info(self): return SimpleNamespace(point=0.01, trade_stops_level=10)

    # 3 horas despues (+1.40R): NO debe cerrar por timestop ni tomar parcial temprano ni de-risk
    gestionar_agil(Settings(agil=True), FakeMT(), est, ahora=t0 + timedelta(hours=3))
    assert cerrados == [] and parciales == [] and movs == []

    # Cuando llega a +2.10R (51260): mueve SL a BE protegido (+0.15R = 50090)
    pos.price_current = 51260.0
    gestionar_agil(Settings(agil=True), FakeMT(), est, ahora=t0 + timedelta(hours=4))
    assert parciales == [] and len(movs) == 1 and movs[0][1] == pytest.approx(50090.0)

    # Cuando corre a +6.0R (53600): trailing 5.0 * ATR_H1 (2000) sube SL a 51600 (+2.67R)
    pos.price_current = 53600.0
    gestionar_agil(Settings(agil=True), FakeMT(), est, ahora=t0 + timedelta(hours=8))
    assert len(movs) == 2 and movs[1][1] == pytest.approx(51600.0)

def test_estado_recupera_desde_backup_si_state_json_corrupto(tmp_path):
    st_path = tmp_path / 'state.json'
    est = Estado(st_path)
    est['agil_abiertas'] = {
        '658568748': {'simbolo': 'ETHUSD', 'perfil': 'h1_golazo', 'atr_h1': 12.95, 'sl_inicial': 1555.36}
    }
    assert st_path.with_suffix('.json.bak').exists()
    st_path.write_bytes(bytes(64))
    est_rec = Estado(st_path)
    assert '658568748' in est_rec.d['agil_abiertas']
    assert est_rec.d['agil_abiertas']['658568748']['perfil'] == 'h1_golazo'
    assert est_rec.d['agil_abiertas']['658568748']['atr_h1'] == pytest.approx(12.95)


def test_gestionar_agil_recupera_perfil_h1_golazo_tras_perdida_estado_caso_658568748(tmp_path):
    est = Estado(tmp_path / 'state.json')
    t_open = datetime(2026, 12, 28, 14, 30, 1, tzinfo=timezone.utc)
    t_boot = datetime(2026, 12, 28, 19, 23, 50, tzinfo=timezone.utc)
    pos = SimpleNamespace(
        ticket=658568748, symbol='ETHUSD', comment='mesa_agil', type=1, volume=6.31,
        price_open=1535.98, sl=1555.36, tp=1302.81, price_current=1548.50,
        time=int(t_open.timestamp()),
    )
    cerrados, parciales, movs = [], [], []
    class FakeMT:
        symbol = 'ETHUSD'
        def posiciones_propias(self): return [pos]
        def cerrar(self, p): cerrados.append(p.ticket)
        def cerrar_parcial(self, p, v): parciales.append((p.ticket, v)); return {'precio': p.price_current}
        def modificar_sl(self, p, sl): movs.append((p.ticket, sl)); p.sl = sl
        def info(self): return SimpleNamespace(point=0.01, trade_stops_level=10)
    gestionar_agil(Settings(agil=True), FakeMT(), est, ahora=t_boot)
    assert cerrados == []
    assert parciales == []
    meta_rec = est.d['agil_abiertas']['658568748']
    assert meta_rec['perfil'] == 'h1_golazo'
    assert meta_rec['atr_h1'] == pytest.approx((1555.36 - 1535.98) / agil.CRIPTO_SL_ATR_H1, rel=1e-4)


def test_gestionar_agil_adoptada_m15_recibe_gracia_reapertura(tmp_path):
    est = Estado(tmp_path / 'state.json')
    t_open = datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc)
    t_boot = datetime(2026, 12, 28, 14, 0, tzinfo=timezone.utc)
    pos = SimpleNamespace(
        ticket=999001, symbol='EURUSD', comment='mesa_agil', type=0, volume=0.50,
        price_open=1.1000, sl=1.0950, tp=1.1150, price_current=1.0980,
        time=int(t_open.timestamp()),
    )
    cerrados = []
    class FakeMT:
        symbol = 'EURUSD'
        def posiciones_propias(self): return [pos]
        def cerrar(self, p): cerrados.append(p.ticket)
        def modificar_sl(self, p, sl): p.sl = sl
        def info(self): return SimpleNamespace(point=0.00001, trade_stops_level=10)
    gestionar_agil(Settings(agil=True), FakeMT(), est, ahora=t_boot)
    assert cerrados == []
    assert 'reapertura_utc' in est.d['agil_abiertas']['999001']
