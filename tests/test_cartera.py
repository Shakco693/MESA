"""Política de cartera QUANT MASTER: 6 posiciones globales, 12 ops/día, 3 pérdidas seguidas, riesgo abierto 1,50 %."""
import itertools
from types import SimpleNamespace

from mesa import runner
from mesa.mt5_client import MT5 as MT5Client
from mesa.risk import Contexto, Limites, evaluar_filtros, puede_operar


def ctx(**kw):
    base = dict(modo="demo", cuenta_demo=True, pausado=False, confianza=80, spread_usd=1.0, posiciones_propias=0,
                ops_hoy=0, pnl_hoy=0.0, balance_inicio_dia=10_000.0)
    base.update(kw)
    return Contexto(**base)


def test_limites_cartera_bloquean():
    lim = Limites()
    assert puede_operar(ctx(), lim)[0]
    assert puede_operar(ctx(posiciones_globales=5), lim)[0]        # la cartera admite 6 posiciones a la vez
    assert "6 posiciones" in puede_operar(ctx(posiciones_globales=6), lim)[1]
    assert puede_operar(ctx(ops_hoy_global=11), lim)[0]
    assert "12 operaciones" in puede_operar(ctx(ops_hoy_global=12), lim)[1]
    assert "pérdidas seguidas" in puede_operar(ctx(perdidas_seguidas_hoy=3), lim)[1]
    # 1,50 % de 10 000 = 150 USD
    assert puede_operar(ctx(riesgo_abierto_usd=125.0, riesgo_nuevo_usd=25.0), lim)[0]
    assert "riesgo abierto" in puede_operar(ctx(riesgo_abierto_usd=125.0, riesgo_nuevo_usd=25.01), lim)[1]
    assert not puede_operar(ctx(riesgo_abierto_usd=float("inf")), lim)[0]


def test_cartera_sin_topes_en_demo():
    """MODO=demo con los topes a 0: la cartera no frena nada (se están ajustando las estrategias)."""
    lim = Limites(max_posiciones=0, max_ops_dia=0, stop_diario_pct=0.0, max_posiciones_global=0,
                  max_ops_dia_global=0, max_perdidas_seguidas=0, max_riesgo_abierto_pct=0.0)
    assert puede_operar(ctx(posiciones_globales=30, ops_hoy_global=99, perdidas_seguidas_hoy=7,
                            riesgo_abierto_usd=5_000.0, riesgo_nuevo_usd=100.0), lim)[0]
    # ni siquiera una posición sin SL (riesgo infinito) bloquea si el tope de riesgo abierto está desactivado
    assert puede_operar(ctx(riesgo_abierto_usd=float("inf")), lim)[0]


def test_pa_no_reintroduce_topes_cuando_no_los_hay():
    """El override de PA (2 posiciones / 6 ops) no puede volver a poner un tope donde no lo hay."""
    sin = runner.limites(SimpleNamespace(min_confianza=70, max_spread_usd=80.0, max_posiciones=0, max_ops_dia=0,
                                         stop_diario_pct=0.0, max_posiciones_global=0, max_ops_dia_global=0,
                                         max_perdidas_seguidas=0, max_riesgo_abierto_pct=0.0))
    assert runner.limites_pa(sin, "demo") == sin
    con = runner.limites(SimpleNamespace(min_confianza=70, max_spread_usd=80.0, max_posiciones=1, max_ops_dia=3,
                                         stop_diario_pct=0.75))
    pa = runner.limites_pa(con, "real")
    assert (pa.max_posiciones, pa.max_ops_dia) == (2, 6)


def test_filtros_cartera_coinciden_con_motor():
    var = dict(posiciones_globales=[5, 6], ops_hoy_global=[11, 12], perdidas_seguidas_hoy=[2, 3],
               riesgo_abierto_usd=[0.0, 130.0], riesgo_nuevo_usd=[20.0, 25.0])
    for combo in itertools.product(*var.values()):
        c = ctx(**dict(zip(var, combo)))
        assert all(f["ok"] for f in evaluar_filtros(c)) == puede_operar(c)[0]


class _M5:
    POSITION_TYPE_BUY, POSITION_TYPE_SELL = 0, 1
    DEAL_ENTRY_IN, DEAL_ENTRY_OUT, DEAL_ENTRY_INOUT, DEAL_ENTRY_OUT_BY = 0, 1, 2, 3

    def __init__(self, pos=(), deals=()):
        self._pos, self._deals = list(pos), list(deals)

    def positions_get(self, symbol=None):
        return self._pos

    def symbol_info(self, sym):
        return SimpleNamespace(trade_tick_size=0.01, trade_tick_value=0.01)

    def history_deals_get(self, a, b):
        return self._deals


def _cli(m5):
    c = MT5Client.__new__(MT5Client)
    c.mt5, c.s, c.symbol = m5, SimpleNamespace(magic=7700000, tz_local="America/El_Salvador"), "BTCUSD"
    return c


def test_riesgo_abierto_solo_cuenta_sl_en_perdida():
    P = lambda t, po, sl, v: SimpleNamespace(magic=7700000, symbol="BTCUSD", type=t, price_open=po, sl=sl, volume=v,
                                             profit=0.0, swap=0.0)
    c = _cli(_M5(pos=[P(0, 100.0, 90.0, 1.0), P(1, 100.0, 95.0, 1.0), P(0, 100.0, 0.0, 1.0)][:2]))
    assert c.riesgo_abierto_usd() == 10.0            # la venta con SL bajo la entrada ya no arriesga
    c = _cli(_M5(pos=[P(0, 100.0, 0.0, 1.0)]))
    assert c.riesgo_abierto_usd() == float("inf")    # sin SL: bloquea


def test_perdidas_seguidas_racha_final(monkeypatch):
    import time
    ahora = int(time.time())
    D = lambda pid, t, pr: SimpleNamespace(magic=7700000, position_id=pid, time=t, profit=pr, swap=0.0, commission=0.0,
                                           entry=1, symbol="BTCUSD")
    c = _cli(_M5(deals=[D(1, ahora - 300, -5), D(2, ahora - 200, +3), D(3, ahora - 100, -2), D(4, ahora - 50, -1)]))
    monkeypatch.setattr(c, "_dia_local", lambda ts: "hoy")
    assert c.perdidas_seguidas_hoy("hoy") == 2


def test_cierre_externo_de_posicion_propia_cuenta_en_pnl_y_lista(monkeypatch):
    """La Mesa abre (magic propio); la cierra a mano (magic 0) u otro EA: el resultado es de la Mesa."""
    import time
    ahora = int(time.time())
    D = lambda pid, t, mg, ent, pr, ty=1, com="mesa_btc": SimpleNamespace(
        magic=mg, position_id=pid, time=t, profit=pr, swap=0.0, commission=0.0, entry=ent, symbol="BTCUSD",
        type=ty, volume=0.01, price=46730.45, comment=com)
    ajena = D(9, ahora - 50, 2026112801, 0, 0.0)            # posición de NEXUS: nunca entra
    deals = [D(1, ahora - 300, 7700000, 0, 0.0), D(1, ahora - 200, 0, 1, 2.25, ty=0),          # cierre manual
             D(2, ahora - 150, 7700000, 0, 0.0, ty=0, com="mesa_btc PRUEBA"), D(2, ahora - 149, 7700000, 1, -0.31),
             ajena, D(9, ahora - 10, 2026112801, 1, 50.0)]
    m5 = _M5(deals=deals)
    m5.account_info = lambda: SimpleNamespace(balance=1000.0)
    c = _cli(m5)
    monkeypatch.setattr(c, "_dia_local", lambda ts: "hoy")
    monkeypatch.setattr(c, "cuenta", lambda: SimpleNamespace(balance=1000.0))
    r = c.resumen_dia("hoy")
    assert r["ops_hoy"] == 1 and round(r["realizado"], 2) == 1.94      # la PRUEBA no consume cupo
    ops = {o["ticket"]: o for o in r["operaciones"]}
    assert set(ops) == {1, 2}
    assert ops[1]["cerrada_por"] == "manual" and ops[1]["resultado"] == 2.25 and not ops[1]["prueba"]
    assert ops[2]["prueba"] and ops[2]["cerrada_por"] == "mesa"


def test_orden_prueba_no_consume_cupo_diario(monkeypatch):
    import time
    ahora = int(time.time())
    D = lambda pid, com, ent=0, pr=0.0: SimpleNamespace(magic=7700000, position_id=pid, time=ahora - 100, profit=pr,
                                                        swap=0.0, commission=0.0, entry=ent, symbol="BTCUSD", type=0,
                                                        volume=0.01, price=1.0, comment=com)
    c = _cli(_M5(deals=[D(1, "mesa_btc PRUEBA"), D(1, "", 1, -0.31), D(2, "mesa_btc")]))
    monkeypatch.setattr(c, "_dia_local", lambda ts: "hoy")
    monkeypatch.setattr(c, "cuenta", lambda: SimpleNamespace(balance=1000.0))
    r = c.resumen_dia("hoy", simbolo="BTCUSD")
    assert r["ops_hoy"] == 1 and round(r["realizado"], 2) == -0.31
