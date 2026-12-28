"""Tests de salidas asimetricas (Fase 2): toma parcial 1R, trailing estructural M15 y time-stop AGIL."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mesa import estrategia_agil as agil
from mesa.config import Settings, load_settings
from mesa.journal import Estado
from mesa.mt5_client import MT5, MT5Error
from mesa.runner import gestionar_agil


def _velas_tendencia(n: int = 80, inicio: float = 100.0, paso: float = 0.5, freq: str = "15min") -> pd.DataFrame:
    idx = pd.date_range("2026-12-23 00:00", periods=n, freq=freq)
    closes = np.array([inicio + i * paso for i in range(n)], dtype=float)
    opens = closes - paso * 0.5
    highs = np.maximum(opens, closes) + abs(paso) * 0.4 + 0.1
    lows = np.minimum(opens, closes) - abs(paso) * 0.4 - 0.1
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)


def _fake_mt5_client(magic: int = 7700000, v_min: float = 0.01, v_step: float = 0.01, v_max: float = 100.0):
    enviados = []

    class FakeMT5:
        TRADE_ACTION_DEAL = 1
        TRADE_ACTION_SLTP = 6
        ORDER_TYPE_BUY = 0
        ORDER_TYPE_SELL = 1
        POSITION_TYPE_BUY = 0
        POSITION_TYPE_SELL = 1
        ORDER_TIME_GTC = 0
        ORDER_FILLING_FOK = 0
        ORDER_FILLING_IOC = 1
        ORDER_FILLING_RETURN = 2
        TRADE_RETCODE_DONE = 10009
        TRADE_RETCODE_NO_CHANGES = 10025
        retcode = 10009

        def symbol_info(self, sym):
            return SimpleNamespace(
                digits=2, point=0.01, filling_mode=1,
                volume_min=v_min, volume_step=v_step, volume_max=v_max,
                trade_stops_level=10,
            )

        def symbol_info_tick(self, sym):
            return SimpleNamespace(bid=110.0, ask=110.2)

        def order_send(self, req):
            enviados.append(req)
            return SimpleNamespace(retcode=self.retcode, price=req.get("price", 0.0), comment="ok")

        def last_error(self):
            return (0, "ok")

    fake = FakeMT5()
    mt = MT5.__new__(MT5)
    mt.s = Settings(magic=magic)
    mt.symbol = "BTCUSD"
    mt.mt5 = fake
    return mt, fake, enviados


def test_cerrar_parcial_respeta_step_min_y_lado():
    mt, _, enviados = _fake_mt5_client(magic=123, v_min=0.01, v_step=0.01)
    # BUY 0.10 -> 45% = 0.045 -> redondeo hacia abajo a 0.04, restante 0.06 >= 0.01
    pos_buy = SimpleNamespace(ticket=10, symbol="BTCUSD", type=0, volume=0.10, magic=123)
    res = mt.cerrar_parcial(pos_buy, 0.045)
    assert isinstance(res, dict)
    assert res["volumen"] == 0.04 and res["restante"] == 0.06
    assert len(enviados) == 1
    assert enviados[0]["volume"] == 0.04
    assert enviados[0]["type"] == 1  # SELL para cerrar BUY
    assert enviados[0]["price"] == 110.0

    # SELL 0.15 -> 45% = 0.0675 -> 0.06, restante 0.09 >= 0.01
    pos_sell = SimpleNamespace(ticket=11, symbol="BTCUSD", type=1, volume=0.15, magic=123)
    res_s = mt.cerrar_parcial(pos_sell, 0.0675)
    assert isinstance(res_s, dict) and res_s["volumen"] == 0.06 and res_s["restante"] == 0.09
    assert enviados[1]["type"] == 0  # BUY para cerrar SELL
    assert enviados[1]["price"] == 110.2


def test_cerrar_parcial_rechaza_magic_ajeno_y_volumen_indivisible():
    mt, _, enviados = _fake_mt5_client(magic=123, v_min=0.01, v_step=0.01)
    ajena = SimpleNamespace(ticket=20, symbol="BTCUSD", type=0, volume=0.10, magic=999)
    with pytest.raises(MT5Error):
        mt.cerrar_parcial(ajena, 0.04)
    assert enviados == []

    # Volumen 0.01 (minimo) -> no se puede dividir sin cerrar toda la posicion
    tiny = SimpleNamespace(ticket=21, symbol="BTCUSD", type=0, volume=0.01, magic=123)
    assert mt.cerrar_parcial(tiny, 0.0045) is False
    assert mt.cerrar_parcial(tiny, 0.01) is False
    # Volumen 0.02 con 45% = 0.009 -> floor a step 0.01 da 0.0 -> no-op
    small = SimpleNamespace(ticket=22, symbol="BTCUSD", type=0, volume=0.02, magic=123)
    assert mt.cerrar_parcial(small, 0.009) is False
    # Restante < volume_min -> no-op (nunca cierra el 100%)
    assert mt.cerrar_parcial(small, 0.02) is False
    assert enviados == []


def test_modificar_sl_tp_y_guardia_10025():
    mt, fake, enviados = _fake_mt5_client(magic=123)
    pos = SimpleNamespace(ticket=30, symbol="BTCUSD", sl=95.0, tp=110.0, magic=123)
    assert mt.modificar_sl_tp(pos, sl=100.0, tp=122.5) is True
    assert len(enviados) == 1 and enviados[0]["sl"] == 100.0 and enviados[0]["tp"] == 122.5

    # Delta menor a 10*point -> no envia orden
    assert mt.modificar_sl_tp(pos, sl=95.02, tp=110.03) is False
    assert len(enviados) == 1

    # Broker 10025 -> False sin lanzar excepcion
    fake.retcode = 10025
    assert mt.modificar_tp(pos, 130.0) is False


def test_gestionar_agil_toma_parcial_1r_be_expande_tp_y_no_repite(tmp_path):
    s = Settings(agil=True)
    est = Estado(tmp_path / "state.json")
    t0 = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)
    est["agil_abiertas"] = {
        "101": {"simbolo": "BTCUSD", "entrada": 100.0, "sl_inicial": 95.0, "tp_inicial": 110.0,
                "lado": 1, "t": t0.isoformat(), "parcial_tomado": False}
    }
    pos = SimpleNamespace(
        ticket=101, symbol="BTCUSD", comment="mesa_agil", type=0,
        price_open=100.0, sl=95.0, tp=110.0, price_current=107.2, volume=0.10, magic=s.magic,
    )
    parciales, sltps = [], []

    class FakeMT:
        symbol = "BTCUSD"
        def posiciones_propias(self): return [pos]
        def cerrar_parcial(self, p, vol):
            parciales.append((p.ticket, round(vol, 4)))
            return {"ticket": p.ticket, "volumen": 0.04, "restante": 0.06, "precio": p.price_current}
        def modificar_sl_tp(self, p, sl=None, tp=None):
            sltps.append((p.ticket, sl, tp))
            return True
        def modificar_sl(self, p, sl):
            sltps.append((p.ticket, sl, None))
            return True

    mt = FakeMT()
    gestionar_agil(s, mt, est, t0 + timedelta(minutes=30))
    assert parciales == [(101, 0.04)]
    # SL a BE+colchon (100 + 0.15 * 5 = 100.75) y TP expandido a 100 + 4.5 * 5 = 122.5
    assert sltps == [(101, 100.75, 122.5)]
    assert est.d["agil_abiertas"]["101"]["parcial_tomado"] is True

    # Recarga desde disco (simula reinicio) y siguiente ciclo: NO repite toma parcial
    est2 = Estado(tmp_path / "state.json")
    pos.sl = 100.75
    pos.tp = 122.5
    pos.volume = 0.06
    gestionar_agil(s, mt, est2, t0 + timedelta(minutes=45))
    assert len(parciales) == 1


def test_gestionar_agil_parcial_sell_expande_tp_hacia_abajo(tmp_path):
    s = Settings(agil=True)
    est = Estado(tmp_path / "state.json")
    t0 = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)
    est["agil_abiertas"] = {
        "202": {"simbolo": "ETHUSD", "entrada": 200.0, "sl_inicial": 210.0, "tp_inicial": 180.0,
                "lado": -1, "t": t0.isoformat(), "parcial_tomado": False}
    }
    pos = SimpleNamespace(
        ticket=202, symbol="ETHUSD", comment="mesa_agil", type=1,
        price_open=200.0, sl=210.0, tp=180.0, price_current=185.5, volume=0.20, magic=s.magic,
    )
    parciales, sltps = [], []

    class FakeMT:
        symbol = "ETHUSD"
        def posiciones_propias(self): return [pos]
        def cerrar_parcial(self, p, vol):
            parciales.append((p.ticket, round(vol, 4)))
            return {"ticket": p.ticket, "volumen": 0.08, "restante": 0.12, "precio": p.price_current}
        def modificar_sl_tp(self, p, sl=None, tp=None):
            sltps.append((p.ticket, sl, tp))
            return True

    gestionar_agil(s, FakeMT(), est, t0 + timedelta(minutes=20))
    assert parciales == [(202, 0.08)]
    # SL a BE+colchon (200 - 0.15 * 10 = 198.5) y TP expandido a 200 - 4.5 * 10 = 155.0
    assert sltps == [(202, 198.5, 155.0)]
    assert est.d["agil_abiertas"]["202"]["parcial_tomado"] is True


def test_trailing_estructural_buy_y_sell_monotonico():
    # BUY en tendencia alcista fuerte: EMA20 y swing de 3 velas estan muy por encima de entrada (100.0)
    m15_up = _velas_tendencia(80, inicio=90.0, paso=0.5)
    precio_up = float(m15_up["close"].iloc[-1]) + 1.0
    sl1 = agil.calcular_trailing_estructural(m15_up, lado=1, entrada=100.0, sl_actual=100.0, precio_actual=precio_up, dist_min=0.1)
    assert sl1 is not None and sl1 > 100.0 and sl1 < precio_up - 0.1
    # Nunca afloja el SL si el SL actual ya es mas alto que el candidato
    sl_widen = agil.calcular_trailing_estructural(m15_up, lado=1, entrada=100.0, sl_actual=sl1 + 2.0, precio_actual=precio_up, dist_min=0.1)
    assert sl_widen is None

    # SELL en tendencia bajista fuerte: EMA20 y swing de 3 velas estan muy por debajo de entrada (200.0)
    m15_dn = _velas_tendencia(80, inicio=210.0, paso=-0.5)
    precio_dn = float(m15_dn["close"].iloc[-1]) - 1.0
    sl_s1 = agil.calcular_trailing_estructural(m15_dn, lado=-1, entrada=200.0, sl_actual=200.0, precio_actual=precio_dn, dist_min=0.1)
    assert sl_s1 is not None and sl_s1 < 200.0 and sl_s1 > precio_dn + 0.1
    # Nunca afloja el SL en SELL si el SL actual ya es mas bajo que el candidato
    sl_s_widen = agil.calcular_trailing_estructural(m15_dn, lado=-1, entrada=200.0, sl_actual=sl_s1 - 2.0, precio_actual=precio_dn, dist_min=0.1)
    assert sl_s_widen is None


def test_gestionar_agil_aplica_trailing_en_runner(tmp_path):
    s = Settings(agil=True)
    est = Estado(tmp_path / "state.json")
    t0 = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)
    est["agil_abiertas"] = {
        "303": {"simbolo": "GOLD", "entrada": 100.0, "sl_inicial": 95.0, "tp_inicial": 110.0,
                "lado": 1, "t": t0.isoformat(), "parcial_tomado": True}
    }
    m15_up = _velas_tendencia(80, inicio=90.0, paso=0.5)
    precio = float(m15_up["close"].iloc[-1]) + 1.0
    pos = SimpleNamespace(
        ticket=303, symbol="GOLD", comment="mesa_agil", type=0,
        price_open=100.0, sl=100.75, tp=122.5, price_current=precio, volume=0.06, magic=s.magic,
    )
    movs = []

    class FakeMT:
        symbol = "GOLD"
        def posiciones_propias(self): return [pos]
        def velas(self, tf, n): return m15_up
        def info(self): return SimpleNamespace(point=0.01, trade_stops_level=10)
        def modificar_sl(self, p, sl):
            movs.append(sl)
            return True

    gestionar_agil(s, FakeMT(), est, t0 + timedelta(minutes=60))
    assert len(movs) == 1 and movs[0] > 100.0 and movs[0] < precio - 0.1


def test_gestionar_agil_timestop_cierra_estancada_y_respeta_excepciones(tmp_path):
    s = Settings(agil=True)
    est = Estado(tmp_path / "state.json")
    t0 = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)
    ahora_2h = t0 + timedelta(minutes=120)   # exactamente 8 velas M15
    ahora_antes = t0 + timedelta(minutes=105)  # 7 velas M15

    # Posiciones:
    # 401: AGIL estancada (+0.10R tras 8 velas) -> DEBE CERRAR
    # 402: AGIL con buen progreso (+0.50R >= 0.40R) -> NO cierra
    # 403: AGIL con parcial ya tomado (+0.20R) -> NO cierra
    # 404: DON (no es AGIL) estancada -> NO la toca
    p401 = SimpleNamespace(ticket=401, symbol="BTCUSD", comment="mesa_agil", type=0,
                           price_open=100.0, sl=95.0, tp=110.0, price_current=100.5, volume=0.10, magic=s.magic)
    p402 = SimpleNamespace(ticket=402, symbol="BTCUSD", comment="mesa_agil", type=0,
                           price_open=100.0, sl=95.0, tp=110.0, price_current=102.5, volume=0.10, magic=s.magic)
    p403 = SimpleNamespace(ticket=403, symbol="BTCUSD", comment="mesa_agil", type=0,
                           price_open=100.0, sl=100.0, tp=122.5, price_current=101.0, volume=0.06, magic=s.magic)
    p404 = SimpleNamespace(ticket=404, symbol="BTCUSD", comment="mesa_don", type=0,
                           price_open=100.0, sl=95.0, tp=110.0, price_current=99.0, volume=0.10, magic=s.magic)

    est["agil_abiertas"] = {
        "401": {"simbolo": "BTCUSD", "entrada": 100.0, "sl_inicial": 95.0, "t": t0.isoformat(), "parcial_tomado": False},
        "402": {"simbolo": "BTCUSD", "entrada": 100.0, "sl_inicial": 95.0, "t": t0.isoformat(), "parcial_tomado": False},
        "403": {"simbolo": "BTCUSD", "entrada": 100.0, "sl_inicial": 95.0, "t": t0.isoformat(), "parcial_tomado": True},
    }
    cerradas = []

    class FakeMT:
        symbol = "BTCUSD"
        def posiciones_propias(self): return [p401, p402, p403, p404]
        def cerrar(self, p):
            cerradas.append(p.ticket)
            return {"ticket": p.ticket, "precio": p.price_current}
        def modificar_sl(self, p, sl): return True

    # Antes de 8 velas (105 min): no cierra nada
    gestionar_agil(s, FakeMT(), est, ahora_antes)
    assert cerradas == []

    # A las 8 velas (120 min): solo cierra #401
    gestionar_agil(s, FakeMT(), est, ahora_2h)
    assert cerradas == [401]
    assert "401" not in est.d["agil_abiertas"]
    assert "402" in est.d["agil_abiertas"] and "403" in est.d["agil_abiertas"]


def test_be_no_se_activa_antes_de_14r_y_aplica_derisk_en_1r(tmp_path):
    assert agil.DERISK_R == 1.0 and agil.DERISK_SL_R == -0.35
    assert agil.BE_R == 1.40 and agil.BE_BUFFER_R == 0.15
    assert agil.PARCIAL_R == 1.40 and agil.PARCIAL_FRACCION == 0.40
    s = Settings(agil=True)
    est = Estado(tmp_path / "state.json")
    # +0.80R (antes de +1.0R): NO debe mover SL
    pos_buy = SimpleNamespace(ticket=501, symbol="BTCUSD", comment="mesa_agil", type=0,
                              price_open=100.0, sl=95.0, tp=110.0, price_current=104.0, volume=0.01, magic=s.magic)
    movs = []
    class FakeMT:
        symbol = "BTCUSD"
        def posiciones_propias(self): return [pos_buy]
        def modificar_sl(self, p, sl):
            movs.append((p.ticket, sl))
            p.sl = sl
            return True
    mt = FakeMT()
    gestionar_agil(s, mt, est)
    assert movs == []

    # En +1.0R exacto (105.0): aplica de-risk a -0.35R (98.25), sin parcial ni BE pegado al spread
    pos_buy.price_current = 105.0
    gestionar_agil(s, mt, est)
    assert movs == [(501, 98.25)]
    assert est.d["agil_abiertas"]["501"]["derisk_aplicado"] is True
    assert est.d["agil_abiertas"]["501"]["parcial_tomado"] is False

    # En +1.20R (106.0): no repite de-risk ni mueve a BE aun
    pos_buy.price_current = 106.0
    gestionar_agil(s, mt, est)
    assert movs == [(501, 98.25)]

    # Al alcanzar +1.40R exacto (107.0): mueve SL a BE protegido 100.0 + 0.15 * 5.0 = 100.75
    pos_buy.price_current = 107.0
    gestionar_agil(s, mt, est)
    assert movs == [(501, 98.25), (501, 100.75)]


def test_config_carga_parametros_salidas_asimetricas(monkeypatch, tmp_path):
    ef = tmp_path / ".env"
    ef.write_text(
        "AGIL=1\nAGIL_BE_R=1.1\nAGIL_BE_BUFFER_R=0.15\nAGIL_PARCIAL_R=1.2\nAGIL_PARCIAL_FRACCION=0.50\n"
        "AGIL_RUNNER_TP_R=5.0\nAGIL_TIMESTOP_VELAS=6\nAGIL_TIMESTOP_MIN_R=0.35\n",
        encoding="utf-8",
    )
    for k in ("AGIL", "AGIL_BE_R", "AGIL_BE_BUFFER_R", "AGIL_PARCIAL_R", "AGIL_PARCIAL_FRACCION",
              "AGIL_RUNNER_TP_R", "AGIL_TIMESTOP_VELAS", "AGIL_TIMESTOP_MIN_R"):
        monkeypatch.delenv(k, raising=False)
    s = load_settings(ef)
    assert s.agil_be_r == 1.1 and s.agil_be_buffer_r == 0.15
    assert s.agil_parcial_r == 1.2
    assert s.agil_parcial_fraccion == 0.50
    assert s.agil_runner_tp_r == 5.0
    assert s.agil_timestop_velas == 6
    assert s.agil_timestop_min_r == 0.35


def test_gestionar_agil_pre_rollover_miercoles_gold_buy_y_runner_sin_comentario(tmp_path):
    s = Settings(agil=True)
    est = Estado(tmp_path / "state.json")
    t_ab = datetime(2026, 12, 23, 18, 0, tzinfo=timezone.utc)
    t_wed = datetime(2026, 12, 23, 21, 52, tzinfo=timezone.utc)
    est["agil_abiertas"] = {
        "601": {"simbolo": "GOLD", "entrada": 3600.0, "sl_inicial": 3590.0, "tp_inicial": 3620.0,
                "lado": 1, "t": t_ab.isoformat(), "parcial_tomado": False}
    }
    pos = SimpleNamespace(
        ticket=601, symbol="GOLD", comment="mesa_agil", type=0,
        price_open=3600.0, sl=3590.0, tp=3620.0, price_current=3606.5, volume=0.20, magic=s.magic,
    )
    parciales, sltps, movs = [], [], []
    m15_up = _velas_tendencia(80, inicio=3566.0, paso=0.5)

    class FakeMT:
        symbol = "GOLD"
        def posiciones_propias(self): return [pos]
        def cerrar_parcial(self, p, vol):
            parciales.append((p.ticket, round(vol, 4)))
            return {"ticket": p.ticket, "volumen": 0.09, "restante": 0.11, "precio": p.price_current}
        def modificar_sl_tp(self, p, sl=None, tp=None):
            sltps.append((p.ticket, sl, tp))
            return True
        def modificar_sl(self, p, sl):
            movs.append((p.ticket, sl))
            return True
        def velas(self, tf, n): return m15_up
        def info(self): return SimpleNamespace(point=0.01, trade_stops_level=10)

    mt = FakeMT()
    gestionar_agil(s, mt, est, t_wed)
    assert parciales == [(601, 0.08)]
    assert sltps == [(601, 3601.5, 3645.0)]
    assert est.d["agil_abiertas"]["601"]["parcial_tomado"] is True
    assert est.d["agil_abiertas"]["601"]["parcial_motivo"] == "pre_rollover_miercoles"

    pos.comment = ""
    pos.volume = 0.12
    pos.sl = 3590.0
    gestionar_agil(s, mt, est, datetime(2026, 12, 23, 21, 55, tzinfo=timezone.utc))
    assert len(parciales) == 1
    assert "601" in est.d["agil_abiertas"]
    assert any(sl == 3601.5 for _, sl in movs)


def test_gestionar_agil_pre_rollover_no_dispara_otros_dias_bajo_r_o_sell(tmp_path):
    s = Settings(agil=True)
    t_ab = datetime(2026, 12, 22, 18, 0, tzinfo=timezone.utc)
    casos = [
        (datetime(2026, 12, 22, 21, 52, tzinfo=timezone.utc), 1, 3590.0, 3606.5),
        (datetime(2026, 12, 23, 21, 52, tzinfo=timezone.utc), 1, 3590.0, 3603.0),
        (datetime(2026, 12, 23, 21, 52, tzinfo=timezone.utc), -1, 3610.0, 3592.0),
        (datetime(2026, 12, 23, 21, 49, tzinfo=timezone.utc), 1, 3590.0, 3606.5),
        (datetime(2026, 12, 23, 21, 59, tzinfo=timezone.utc), 1, 3590.0, 3606.5),
    ]
    for i, (t_eval, lado, sl_ini, px) in enumerate(casos, start=701):
        est = Estado(tmp_path / f"state_{i}.json")
        est["agil_abiertas"] = {
            str(i): {"simbolo": "GOLD", "entrada": 3600.0, "sl_inicial": sl_ini,
                     "lado": lado, "t": t_ab.isoformat(), "parcial_tomado": False}
        }
        pos = SimpleNamespace(
            ticket=i, symbol="GOLD", comment="mesa_agil", type=(0 if lado > 0 else 1),
            price_open=3600.0, sl=sl_ini, tp=(3620.0 if lado > 0 else 3580.0),
            price_current=px, volume=0.20, magic=s.magic,
        )
        eventos = []
        class FakeMT:
            symbol = "GOLD"
            def posiciones_propias(self): return [pos]
            def cerrar_parcial(self, p, vol):
                eventos.append(("parcial", p.ticket))
                return {"ticket": p.ticket, "volumen": 0.09, "restante": 0.11, "precio": p.price_current}
            def modificar_sl_tp(self, p, sl=None, tp=None):
                eventos.append(("sltp", p.ticket, sl))
                return True
            def modificar_sl(self, p, sl):
                eventos.append(("sl", p.ticket, sl))
                return True
        gestionar_agil(s, FakeMT(), est, t_eval)
        assert eventos == [], f"Caso {i} no debia disparar pre-rollover: {eventos}"

def test_runner_profit_lock_caso_656437496_ethusd_sube_a_080r(tmp_path):
    """Caso #656437496 (ETHUSD COMPRA): tras parcial y avance a +1.80R y retroceso,
    el runner sube SL a +0.80R automaticamente (aunque XM borre el comentario)."""
    s = Settings(agil=True)
    est = Estado(tmp_path / "state.json")
    t0 = datetime(2026, 12, 24, 6, 0, tzinfo=timezone.utc)
    entrada, sl_ini = 1535.62, 1523.12  # dist_r = 12.50
    est["agil_abiertas"] = {
        "656437496": {
            "simbolo": "ETHUSD", "entrada": entrada, "sl_inicial": sl_ini,
            "tp_inicial": 1560.62, "lado": 1, "t": t0.isoformat(),
            "parcial_tomado": True, "max_r": 1.82,
        }
    }
    # Comentario borrado por XM tras parcial; SL en +0.15R (1537.50), precio retrocede a 1550.00 (+1.15R)
    pos = SimpleNamespace(
        ticket=656437496, symbol="ETHUSD", comment="", type=0,
        price_open=entrada, sl=1537.50, tp=1591.87, price_current=1550.00, volume=5.47, magic=s.magic,
    )
    movs = []

    class FakeMT:
        symbol = "ETHUSD"
        def posiciones_propias(self): return [pos]
        def info(self): return SimpleNamespace(point=0.01, trade_stops_level=10)
        def modificar_sl(self, p, sl):
            movs.append(sl)
            p.sl = sl
            return True

    gestionar_agil(s, FakeMT(), est, t0 + timedelta(minutes=25))
    esperado_080r = entrada + 0.80 * (entrada - sl_ini)  # 1545.62
    assert len(movs) == 1
    assert movs[0] == pytest.approx(esperado_080r, abs=1e-6)
    assert est.d["agil_abiertas"]["656437496"]["max_r"] == pytest.approx(1.82, abs=1e-6)


def test_runner_profit_lock_escalones_buy_y_sell_no_retrocede(tmp_path):
    """Escalones +1.80R->+0.80R, +2.60R->+1.60R y +3.50R->+2.40R en COMPRA y VENTA,
    y el SL nunca retrocede si el precio vuelve a bajar."""
    s = Settings(agil=True)
    t0 = datetime(2026, 12, 24, 6, 0, tzinfo=timezone.utc)

    # COMPRA: entrada=100, dist_r=10
    est_b = Estado(tmp_path / "state_b.json")
    est_b["agil_abiertas"] = {
        "801": {"simbolo": "GOLD", "entrada": 100.0, "sl_inicial": 90.0, "lado": 1,
                "t": t0.isoformat(), "parcial_tomado": True, "max_r": 1.45}
    }
    pos_b = SimpleNamespace(
        ticket=801, symbol="GOLD", comment="mesa_agil", type=0,
        price_open=100.0, sl=101.5, tp=145.0, price_current=118.5, volume=0.10, magic=s.magic,
    )
    movs_b = []

    class FakeMTB:
        symbol = "GOLD"
        def posiciones_propias(self): return [pos_b]
        def info(self): return SimpleNamespace(point=0.01, trade_stops_level=10)
        def modificar_sl(self, p, sl):
            movs_b.append(sl)
            p.sl = sl
            return True

    mt_b = FakeMTB()
    # +1.85R -> piso +0.80R (108.0)
    gestionar_agil(s, mt_b, est_b, t0 + timedelta(minutes=15))
    assert movs_b == [pytest.approx(108.0)]
    # +2.65R -> piso +1.60R (116.0)
    pos_b.price_current = 126.5
    gestionar_agil(s, mt_b, est_b, t0 + timedelta(minutes=30))
    assert movs_b[-1] == pytest.approx(116.0)
    # +3.55R -> piso +2.40R (124.0)
    pos_b.price_current = 135.5
    gestionar_agil(s, mt_b, est_b, t0 + timedelta(minutes=40))
    assert movs_b[-1] == pytest.approx(124.0)
    # Precio retrocede a 126.0 (+2.60R): max_r sigue en 3.55R y SL NO retrocede de 124.0
    pos_b.price_current = 126.0
    gestionar_agil(s, mt_b, est_b, t0 + timedelta(minutes=45))
    assert len(movs_b) == 3
    assert pos_b.sl == pytest.approx(124.0)
    assert est_b.d["agil_abiertas"]["801"]["max_r"] == pytest.approx(3.55)

    # VENTA: entrada=200, dist_r=10
    est_s = Estado(tmp_path / "state_s.json")
    est_s["agil_abiertas"] = {
        "802": {"simbolo": "GOLD", "entrada": 200.0, "sl_inicial": 210.0, "lado": -1,
                "t": t0.isoformat(), "parcial_tomado": True, "max_r": 1.45}
    }
    pos_s = SimpleNamespace(
        ticket=802, symbol="GOLD", comment="mesa_agil", type=1,
        price_open=200.0, sl=198.5, tp=155.0, price_current=181.5, volume=0.10, magic=s.magic,
    )
    movs_s = []

    class FakeMTS:
        symbol = "GOLD"
        def posiciones_propias(self): return [pos_s]
        def info(self): return SimpleNamespace(point=0.01, trade_stops_level=10)
        def modificar_sl(self, p, sl):
            movs_s.append(sl)
            p.sl = sl
            return True

    mt_s = FakeMTS()
    # +1.85R -> piso +0.80R (192.0)
    gestionar_agil(s, mt_s, est_s, t0 + timedelta(minutes=15))
    assert movs_s == [pytest.approx(192.0)]
    # +2.65R -> piso +1.60R (184.0)
    pos_s.price_current = 173.5
    gestionar_agil(s, mt_s, est_s, t0 + timedelta(minutes=30))
    assert movs_s[-1] == pytest.approx(184.0)
    # Rebote en contra a 181.0: SL no retrocede
    pos_s.price_current = 181.0
    gestionar_agil(s, mt_s, est_s, t0 + timedelta(minutes=45))
    assert len(movs_s) == 2
    assert pos_s.sl == pytest.approx(184.0)


def test_runner_perdida_ema8_m15_aprieta_sl_y_respeta_precio_vivo(tmp_path):
    """Tras el parcial, si la ultima vela M15 cerrada pierde EMA8 M15 en contra,
    aprieta el SL al low (COMPRA) / high (VENTA) de esa vela respetando el precio vivo."""
    # Tendencia alcista hasta ~139.5, luego ultima vela cerrada cae por debajo de EMA8 M15
    m15 = _velas_tendencia(80, inicio=100.0, paso=0.5)
    m15.iloc[-1, m15.columns.get_loc("open")] = 139.2
    m15.iloc[-1, m15.columns.get_loc("high")] = 139.5
    m15.iloc[-1, m15.columns.get_loc("low")] = 135.8
    m15.iloc[-1, m15.columns.get_loc("close")] = 136.0  # claramente < EMA8 (~137.8)

    # Precio vivo aun arriba del low (136.4): debe apretar a low - 0.05*ATR
    sl_ema8 = agil.calcular_ajuste_ema8_m15(
        m15, lado=1, entrada=120.0, sl_actual=121.0, precio_actual=136.4, dist_min=0.10
    )
    assert sl_ema8 is not None
    assert 135.5 < sl_ema8 < 135.85

    # Si precio vivo ya rompio por debajo del low (135.2), clampa al maximo seguro (135.2 - 0.10 = 135.1)
    sl_clamp = agil.calcular_ajuste_ema8_m15(
        m15, lado=1, entrada=120.0, sl_actual=121.0, precio_actual=135.2, dist_min=0.10
    )
    assert sl_clamp == pytest.approx(135.1, abs=1e-6)

    # Integracion en gestionar_agil: runner con parcial_tomado=True usa perdida_ema8_m15 si es mas protector
    s = Settings(agil=True)
    est = Estado(tmp_path / "state_ema8.json")
    t0 = datetime(2026, 12, 24, 6, 0, tzinfo=timezone.utc)
    est["agil_abiertas"] = {
        "901": {"simbolo": "ETHUSD", "entrada": 120.0, "sl_inicial": 100.0, "lado": 1,
                "t": t0.isoformat(), "parcial_tomado": True, "max_r": 1.05}
    }
    pos = SimpleNamespace(
        ticket=901, symbol="ETHUSD", comment="", type=0,
        price_open=120.0, sl=122.0, tp=210.0, price_current=136.4, volume=1.0, magic=s.magic,
    )
    movs = []

    class FakeMT:
        symbol = "ETHUSD"
        def posiciones_propias(self): return [pos]
        def velas(self, tf, n): return m15
        def info(self): return SimpleNamespace(point=0.01, trade_stops_level=10)
        def modificar_sl(self, p, sl):
            movs.append(sl)
            p.sl = sl
            return True

    gestionar_agil(s, FakeMT(), est, t0 + timedelta(minutes=30))
    assert len(movs) == 1
    assert movs[0] == pytest.approx(sl_ema8, abs=1e-6)


def test_giro_m15_bloqueado_contra_h1_h4_alcistas_y_permitido_en_rango(monkeypatch):
    """Caso #656744439 (US100Cash GIRO_M15 SELL contra H1+H4 alcistas): bloqueado;
    pero si H1+H4 NO estan alineados en contra (rango/transicion), GIRO_M15 sigue operando."""
    h1_up = _velas_tendencia(80, inicio=27000.0, paso=10.0)
    # Construir M15 que sube levemente y en la ultima vela quiebra EMA20 hacia abajo (GIRO_M15 SELL)
    m15 = _velas_tendencia(80, inicio=27900.0, paso=0.5)
    # Asegurar que no sea ruptura Donchian (prev_low mas abajo) ni pullback bajista
    m15.iloc[-4, m15.columns.get_loc("low")] = float(m15["close"].iloc[-2]) - 40.0
    from mesa.indicators import ema as calc_ema
    ema20_prev = float(calc_ema(m15["close"], 20).iloc[-2])
    m15.iloc[-2, m15.columns.get_loc("close")] = ema20_prev + 0.8
    m15.iloc[-1, m15.columns.get_loc("open")] = ema20_prev + 0.5
    m15.iloc[-1, m15.columns.get_loc("high")] = ema20_prev + 0.7
    m15.iloc[-1, m15.columns.get_loc("close")] = ema20_prev - 2.0
    m15.iloc[-1, m15.columns.get_loc("low")] = ema20_prev - 2.2
    precio = float(m15["close"].iloc[-1])

    # Contra H1=+1 y H4=+1 -> bloqueado por contratendencia fuerte
    sig_blk, mot_blk = agil.evaluar(
        m15, h1_up, precio, 1.0, "EURUSD", set(),
        us100_bloqueo_horas_utc=(), tend_h1=1, tend_h4=1,
    )
    assert sig_blk is None and "contratendencia fuerte" in mot_blk and "GIRO_M15" in mot_blk, mot_blk

    # Sin H4 en contra (tend_h4=0, rango/transicion) -> permitido
    from types import SimpleNamespace
    monkeypatch.setattr(agil, "clasificar_regimen_h1", lambda _h1: SimpleNamespace(regimen=agil.REGIMEN_TRANSICION, adx_h1=20.0, atr_ratio=1.0, motivo="trans"))
    sig_ok, mot_ok = agil.evaluar(
        m15, h1_up, precio, 1.0, "EURUSD", set(),
        us100_bloqueo_horas_utc=(), tend_h1=0, tend_h4=0,
    )
    assert sig_ok is not None and sig_ok.lado == -1 and sig_ok.patron == "GIRO_M15", mot_ok


def test_anti_salto_ejecucion_bloquea_656851263_y_permite_fills_normales():
    """Caso #656851263 (ETHUSD COMPRA): senal 1566.56 vs Ask 1572.95 con dist_sl 12.50 -> 51% > 25% (bloqueado).
    Fills normales <= 25% dist_sl se permiten sin bloquear."""
    ok_blk, mot_blk = agil.verificar_anti_salto_ejecucion(
        lado=1, precio_senal=1566.56, precio_ejec=1572.95, dist_sl=12.50
    )
    assert ok_blk is False
    assert "anti-salto ejecucion" in mot_blk and "51%" in mot_blk

    # Fill normal dentro de 25% (desv 2.44 / 12.50 = 19.5%) -> permitido
    ok_norm, mot_norm = agil.verificar_anti_salto_ejecucion(
        lado=1, precio_senal=1566.56, precio_ejec=1569.00, dist_sl=12.50
    )
    assert ok_norm is True and mot_norm == ""

    # Frontera exacta 25% (desv 3.125 / 12.50 = 25%) -> permitido
    ok_lim, _ = agil.verificar_anti_salto_ejecucion(
        lado=-1, precio_senal=1566.56, precio_ejec=1563.435, dist_sl=12.50
    )
    assert ok_lim is True


def test_timestop_descuenta_mercado_cerrado_y_gracia_reapertura(tmp_path):
    """Caso real GOLD #656960535: tras feriado el time-stop cerro en la reapertura (4757 min) contra el gap."""
    s = Settings(agil=True)
    est = Estado(tmp_path / "state.json")
    t0 = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
    p = SimpleNamespace(ticket=601, symbol="GOLD", comment="mesa_agil", type=1,
                        price_open=100.0, sl=105.0, tp=90.0, price_current=99.9, volume=0.10, magic=s.magic)
    est["agil_abiertas"] = {"601": {"simbolo": "GOLD", "entrada": 100.0, "sl_inicial": 105.0,
                                    "t": t0.isoformat(), "parcial_tomado": False}}
    cerradas = []

    class FakeMT:
        symbol = "GOLD"
        def posiciones_propias(self): return [p]
        def cerrar(self, pos):
            cerradas.append(pos.ticket)
            return {"ticket": pos.ticket}
        def modificar_sl(self, pos, sl): return True

    mt = FakeMT()
    gestionar_agil(s, mt, est, t0 + timedelta(minutes=110))  # 110 min de mercado, antes del cierre
    assert cerradas == []
    reab = t0 + timedelta(minutes=110 + 3000)                  # reabre tras 50 h cerrado
    gestionar_agil(s, mt, est, reab)
    assert cerradas == []
    assert est.d["agil_abiertas"]["601"]["pausa_min"] >= 3000
    gestionar_agil(s, mt, est, reab + timedelta(minutes=12))   # 122 min de mercado pero en gracia
    assert cerradas == []
    gestionar_agil(s, mt, est, reab + timedelta(minutes=16))   # fuera de gracia y estancada
    assert cerradas == [601]

