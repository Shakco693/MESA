"""Fallos de ejecución reproducidos en la revisión del 2026-12-29: cada test falla con el código anterior."""
import time
from types import SimpleNamespace as NS

import pandas as pd
import pytest

from mesa import estrategia_f2 as f2
from mesa import runner
from mesa.journal import Estado
from mesa.mt5_client import MT5, MT5Error

MAGIC = 7700000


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


# ---------------------------------------------------------------- límites: sin datos no hay permiso
def _cli(**m5):
    c = MT5.__new__(MT5)
    base = dict(POSITION_TYPE_BUY=0, DEAL_ENTRY_IN=0, DEAL_ENTRY_OUT=1, DEAL_ENTRY_INOUT=2, DEAL_ENTRY_OUT_BY=3,
                last_error=lambda: (-10004, "No IPC connection"))
    c.mt5, c.s, c.symbol = NS(**{**base, **m5}), NS(magic=MAGIC, tz_local="America/El_Salvador"), "GOLD"
    return c


def test_fallo_de_lectura_no_se_confunde_con_cero():
    c = _cli(positions_get=lambda **k: None, history_deals_get=lambda *a, **k: None)
    for leer in (c.posiciones_propias, c.posiciones_propias_todas, c.posiciones_cuenta, c.posiciones_simbolo,
                 c.riesgo_abierto_usd,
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


# ---------------------------------------------------------------- estado
def test_sin_estado_ni_respaldo_legibles_arranca_en_pausa(tmp_path):
    p, bak = tmp_path / "state.json", tmp_path / "state.json.bak"
    assert Estado(p)["pausado"] is False                    # primera vez: sin archivos, normal
    p.write_text("{roto", encoding="utf-8")
    bak.write_text('{"pausado": false, "x": 1}', encoding="utf-8")
    e = Estado(p)
    assert e["pausado"] is False and e["x"] == 1            # con respaldo válido se recupera, como hasta ahora
    p.write_text("{roto", encoding="utf-8")
    bak.write_text("{roto", encoding="utf-8")
    assert Estado(p)["pausado"] is True
    assert (tmp_path / "state.json.corrupto").read_text(encoding="utf-8") == "{roto"
    assert Estado(p)["pausado"] is True                     # la pausa sobrevive a otro reinicio
