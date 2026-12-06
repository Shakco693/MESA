"""Política de cartera QUANT MASTER: 2 posiciones globales, 6 ops/día, 3 pérdidas seguidas, riesgo abierto 0,50 %."""
import itertools
from types import SimpleNamespace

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
    assert "2 posiciones" in puede_operar(ctx(posiciones_globales=2), lim)[1]
    assert "6 operaciones" in puede_operar(ctx(ops_hoy_global=6), lim)[1]
    assert "pérdidas seguidas" in puede_operar(ctx(perdidas_seguidas_hoy=3), lim)[1]
    # 0,50 % de 10 000 = 50 USD
    assert puede_operar(ctx(riesgo_abierto_usd=25.0, riesgo_nuevo_usd=25.0), lim)[0]
    assert "riesgo abierto" in puede_operar(ctx(riesgo_abierto_usd=25.0, riesgo_nuevo_usd=25.01), lim)[1]
    assert not puede_operar(ctx(riesgo_abierto_usd=float("inf")), lim)[0]


def test_filtros_cartera_coinciden_con_motor():
    var = dict(posiciones_globales=[1, 2], ops_hoy_global=[5, 6], perdidas_seguidas_hoy=[2, 3],
               riesgo_abierto_usd=[0.0, 30.0], riesgo_nuevo_usd=[20.0, 25.0])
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
