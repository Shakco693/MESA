"""Fallos de ejecución reproducidos en la revisión del 2026-12-29: cada test falla con el código anterior."""
import time
from types import SimpleNamespace as NS

import pandas as pd
import pytest

from mesa import estrategia_f2 as f2
from mesa import estrategia_pa as pa
from mesa import runner
from mesa.journal import Estado
from mesa.mt5_client import MT5, MT5Error
from mesa.strategy import Propuesta

MAGIC = 7700000


# ---------------------------------------------------------------- PA: stop estructural
def _pa(monkeypatch, tmp_path, lado, stop, bid, ask, cierre_h1):
    monkeypatch.setattr(pa, "despliegue", lambda: {"estado": "EXPERIMENTAL", "patrones": ["BL"],
                                                   "params": {"rr_ef_min": 1.52}, "simbolo": "BTCUSD"})
    senal = pa.SenalPA("BL", lado, pd.Timestamp("2026-12-07 10:30"), (bid + ask) / 2, stop, 200.0, "x")
    monkeypatch.setattr(pa, "evaluar_vivo", lambda *a: (senal, "BL confirmado"))
    mt = NS(velas=lambda *a: None, tick=lambda: NS(bid=bid, ask=ask))
    fila = {}
    prop, origen, _ = runner._pa_en_esceptico(NS(modo="demo"), mt, Estado(tmp_path / "s.json"), NS(precio=cierre_h1),
                                              None, Propuesta("ESPERAR"), "F2", "x", ask - bid, fila)
    return prop, origen, fila


@pytest.mark.parametrize("lado,stop,ejecucion", [(1, 89_700.0, 90_040.0), (-1, 90_300.0, 90_000.0)])
@pytest.mark.parametrize("cierre_h1", [89_000.0, 90_000.0, 91_000.0])
def test_pa_riesgo_medido_desde_el_precio_actual(monkeypatch, tmp_path, lado, stop, ejecucion, cierre_h1):
    """`abrir` ancla las distancias al ask/bid: para que el SL caiga en la estructura hay que medir desde ahí,
    no desde el cierre de la última H1 (hasta 1 h viejo)."""
    prop, origen, _ = _pa(monkeypatch, tmp_path, lado, stop, 90_000.0, 90_040.0, cierre_h1)
    assert origen == "PA"
    assert ejecucion - lado * abs(prop.entrada - prop.sl) == pytest.approx(stop)
    assert (prop.tp - prop.entrada) * lado > 0


@pytest.mark.parametrize("lado,stop", [(1, 90_500.0), (-1, 89_500.0)])
def test_pa_no_entra_si_el_precio_ya_paso_el_stop(monkeypatch, tmp_path, lado, stop):
    prop, origen, fila = _pa(monkeypatch, tmp_path, lado, stop, 90_000.0, 90_040.0, 90_000.0)
    assert prop.accion == "ESPERAR" and origen == "F2" and "stop" in fila["pa"]


# ---------------------------------------------------------------- F2: chandelier ya superado
@pytest.mark.parametrize("lado,sl_viejo,bid,ask,cierra", [
    (1, 80.0, 99.0, 99.5, True), (1, 80.0, 110.0, 110.5, False),        # stop nuevo = 130 - 30 = 100
    (-1, 150.0, 120.5, 121.0, True), (-1, 150.0, 110.0, 110.5, False),  # stop nuevo = 90 + 30 = 120
])
def test_f2_cierra_si_el_precio_ya_paso_el_stop_nuevo(lado, sl_viejo, bid, ask, cierra):
    movidos, cerrados = [], []
    pos = NS(type=0 if lado > 0 else 1, price_open=110.0, time=int(pd.Timestamp("2026-11-01").timestamp()),
             sl=sl_viejo, ticket=1, tp=300.0)
    mt = NS(mt5=NS(POSITION_TYPE_BUY=0), posiciones_propias=lambda: [pos], tick=lambda: NS(bid=bid, ask=ask),
            info=lambda: NS(trade_tick_size=0.01), modificar_sl=lambda p, sl: movidos.append(sl),
            cerrar=lambda p: cerrados.append(p.ticket) or {"precio": bid})
    d1 = pd.DataFrame({"high": [120.0, 130.0], "low": [95.0, 90.0], "close": [110, 100]},
                      index=pd.to_datetime(["2026-11-02", "2026-11-03"]))
    runner._gestionar_f2(None, mt, f2.EstadoF2(d1.index[-1], lado, lado, 100.0, 0, 0, 10.0, d1), "GOLD", str)
    assert (cerrados, movidos) == (([1], []) if cierra else ([], [100.0 if lado > 0 else 120.0]))


def test_f2_espera_si_el_stop_queda_dentro_de_la_distancia_minima():
    pos = NS(type=0, price_open=110.0, time=int(pd.Timestamp("2026-11-01").timestamp()), sl=80.0, ticket=1, tp=300.0)
    hechas = []
    mt = NS(mt5=NS(POSITION_TYPE_BUY=0), posiciones_propias=lambda: [pos], tick=lambda: NS(bid=100.5, ask=101.0),
            info=lambda: NS(trade_tick_size=0.01, point=0.01, trade_stops_level=100),
            modificar_sl=lambda p, sl: hechas.append(sl), cerrar=lambda p: hechas.append("cierre"))
    d1 = pd.DataFrame({"high": [130.0], "low": [90.0], "close": [100]}, index=pd.to_datetime(["2026-11-03"]))
    runner._gestionar_f2(None, mt, f2.EstadoF2(d1.index[-1], 1, 1, 100.0, 0, 0, 10.0, d1), "GOLD", str)
    assert hechas == []


def test_error_en_un_instrumento_no_deja_sin_gestion_a_los_demas(monkeypatch, tmp_path):
    corridos = []

    def ciclo(s, m, *a, **k):
        corridos.append(m.symbol)
        if m.symbol == "BTCUSD":
            raise MT5Error("modificar SL: 10016")
        return {"accion": "ESPERAR"}

    monkeypatch.setattr(runner, "ciclo", ciclo)

    class M:
        def __init__(self, sym="BTCUSD"):
            self.symbol = sym

        def para(self, sym):
            return M(sym)

        def mercado_abierto(self):
            return True

    hechos = set()
    with pytest.raises(MT5Error, match="10016"):        # el servicio sigue enterándose: reconecta y alerta
        runner.ciclo_mesa(NS(simbolos=["BTCUSD", "GOLD"]), M(), None, Estado(tmp_path / "s.json"), hechos=hechos)
    assert corridos == ["BTCUSD", "GOLD"] and hechos == {"GOLD"}


# ---------------------------------------------------------------- límites: sin datos no hay permiso
def _cli(**m5):
    c = MT5.__new__(MT5)
    base = dict(POSITION_TYPE_BUY=0, DEAL_ENTRY_IN=0, DEAL_ENTRY_OUT=1, DEAL_ENTRY_INOUT=2, DEAL_ENTRY_OUT_BY=3,
                last_error=lambda: (-10004, "No IPC connection"))
    c.mt5, c.s, c.symbol = NS(**{**base, **m5}), NS(magic=MAGIC, tz_local="America/El_Salvador"), "GOLD"
    return c


def test_fallo_de_lectura_no_se_confunde_con_cero():
    c = _cli(positions_get=lambda **k: None, history_deals_get=lambda *a, **k: None)
    for leer in (c.posiciones_propias, c.posiciones_propias_todas, c.riesgo_abierto_usd,
                 lambda: c.perdidas_seguidas_hoy("hoy"), lambda: c.resumen_dia("hoy")):
        with pytest.raises(MT5Error):
            leer()


def test_none_con_exito_si_es_lista_vacia():
    c = _cli(positions_get=lambda **k: None, history_deals_get=lambda *a, **k: None, last_error=lambda: (1, "Success"))
    assert c.posiciones_propias_todas() == [] and c.perdidas_seguidas_hoy("hoy") == 0


def test_cierre_externo_de_posicion_antigua_cuenta(monkeypatch):
    """F2 mantiene semanas: la entrada queda fuera de la ventana de 4 días y el cierre manual lleva magic 0."""
    ahora = int(time.time())

    def D(pid, magic, entry, pr=0.0):
        return NS(position_id=pid, magic=magic, entry=entry, profit=pr, swap=0.0, commission=0.0, time=ahora,
                  symbol="GOLD", comment="", type=0, volume=1, price=1)

    historia = {5: [D(5, MAGIC, 0), D(5, 0, 1, -90.0)], 6: [D(6, 999, 0), D(6, 0, 1, -500.0)]}
    c = _cli(positions_get=lambda **k: (), account_info=lambda: NS(balance=10_000.0),
             history_deals_get=lambda *a, position=None: historia[position] if position else [historia[5][1], historia[6][1]])
    monkeypatch.setattr(c, "_dia_local", lambda ts: "hoy")
    assert c.resumen_dia("hoy")["realizado"] == -90.0       # la 6 es de otro bot: no entra
    assert c.perdidas_seguidas_hoy("hoy") == 1


# ---------------------------------------------------------------- estado y modo real
def test_estado_corrupto_arranca_en_pausa(tmp_path):
    p = tmp_path / "state.json"
    assert Estado(p)["pausado"] is False                    # primera vez: sin archivo, normal
    p.write_text("{roto", encoding="utf-8")
    assert Estado(p)["pausado"] is True
    assert (tmp_path / "state.corrupto.json").read_text(encoding="utf-8") == "{roto"
    assert Estado(p)["pausado"] is True                     # la pausa sobrevive a otro reinicio


@pytest.mark.parametrize("modo,estado,permite", [("real", "INCUBACION", False), ("real", "EXPERIMENTAL", False),
                                                 ("real", "VALIDADA", True), ("demo", "INCUBACION", True),
                                                 ("demo", "SOLO_ANALIZA", False)])
def test_en_real_solo_opera_lo_validado(modo, estado, permite):
    assert (runner.motivo_despliegue(modo, estado) is None) is permite


# ---------------------------------------------------------------- ciclo completo: la orden que sale al broker
class _Broker:
    """MT5 falso con velas sintéticas: solo se inspeccionan las órdenes enviadas."""
    symbol = "BTCUSD"

    def __init__(self, demo):
        self.demo, self.enviadas = demo, []
        constantes = dict(TRADE_ACTION_DEAL=1, ORDER_TYPE_BUY=0, ORDER_TYPE_SELL=1, ORDER_TIME_GTC=0,
                          ORDER_FILLING_FOK=0, ORDER_FILLING_IOC=1, ORDER_FILLING_RETURN=2, TRADE_RETCODE_DONE=10009,
                          ACCOUNT_TRADE_MODE_DEMO=0, TIMEFRAME_M5=5, TIMEFRAME_M15=15, TIMEFRAME_H1=60,
                          TIMEFRAME_H4=240, TIMEFRAME_D1=1440)
        self.cli = _cli(**constantes, positions_get=lambda **k: (), history_deals_get=lambda *a, **k: (),
                        copy_rates_from_pos=self._velas, order_send=self._enviar,
                        symbol_info_tick=lambda s: NS(bid=90_000.0, ask=90_040.0, time=int(time.time())),
                        account_info=lambda: NS(balance=100_000.0, trade_mode=0 if demo else 2),
                        symbol_info=lambda s: NS(digits=2, volume_min=0.01, volume_step=0.01, volume_max=10.0, point=0.01,
                                                 trade_tick_value=0.01, trade_tick_size=0.01, filling_mode=1))
        self.cli.symbol = "BTCUSD"

    def _velas(self, sym, tf, desde, n):
        n = min(n, 9_000)
        fin = int(time.time()) // (tf * 60) * tf * 60
        # la última H1 cerrada quedó 1.000 USD por debajo del precio actual
        return [dict(time=fin - (n - i) * tf * 60, open=89_000.0, high=89_100.0, low=88_900.0, close=89_000.0) for i in range(n)]

    def _enviar(self, req):
        self.enviadas.append(req)
        return NS(retcode=10009, order=1, deal=1, price=req["price"], volume=req["volume"])


def _ciclo(monkeypatch, tmp_path, modo, demo, senal_f2):
    def sin_red(*a, **k):
        raise RuntimeError("sin red en los tests")
    runner._CACHE.clear()
    monkeypatch.setattr(runner.news, "analizar", sin_red)
    monkeypatch.setattr(runner.news, "calendario_cacheado", sin_red)
    monkeypatch.setattr(runner.sentiment, "analizar", sin_red)
    monkeypatch.setattr(f2, "despliegue", lambda sym: {"estado": "INCUBACION", "familia": "F2", "riesgo_pct": 0.1})
    monkeypatch.setattr(f2, "calcular", lambda *a: NS(senal=senal_f2, vigente=True, dia=pd.Timestamp("2026-12-28"),
                                                     atr=2_000.0, reg=1, motivo=lambda: "sintético"))
    monkeypatch.setattr(pa, "despliegue", lambda: {"estado": "EXPERIMENTAL", "patrones": ["BL"],
                                                   "params": {"rr_ef_min": 1.52}, "simbolo": "BTCUSD"})
    monkeypatch.setattr(pa, "evaluar_vivo", lambda *a: (
        pa.SenalPA("BL", 1, pd.Timestamp("2026-12-28 10:30"), 90_000.0, 89_700.0, 200.0, "x"), "BL confirmado"))
    from mesa.config import Settings
    s = Settings(modo=modo, simbolos=["BTCUSD"], data_dir=tmp_path, log_dir=tmp_path, ciclo_seg=0)
    b = _Broker(demo)
    fila = runner.ciclo(s, b.cli, NS(enviar=lambda *a: None), Estado(tmp_path / "state.json"))
    return fila, b.enviadas


def test_ciclo_pa_envia_el_sl_de_la_estructura(monkeypatch, tmp_path):
    fila, ordenes = _ciclo(monkeypatch, tmp_path, "demo", True, senal_f2=0)
    assert len(ordenes) == 1, fila["motivo_ejecucion"]
    assert ordenes[0]["sl"] == 89_700.0 and ordenes[0]["tp"] > ordenes[0]["price"] == 90_040.0


def test_ciclo_real_no_envia_una_estrategia_en_incubacion(monkeypatch, tmp_path):
    fila, ordenes = _ciclo(monkeypatch, tmp_path, "real", False, senal_f2=1)
    assert fila["accion"] == "COMPRA" and ordenes == [] and "VALIDADA" in fila["motivo_ejecucion"]
    assert len(_ciclo(monkeypatch, tmp_path, "demo", True, senal_f2=1)[1]) == 1      # control: en demo sí sale
