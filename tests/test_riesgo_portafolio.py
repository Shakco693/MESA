"""Pruebas de Fase 1: control de correlación por grupo y presupuesto de riesgo global a nivel cuenta."""
from types import SimpleNamespace
import time

from mesa import runner
from mesa.config import load_settings
from mesa.mt5_client import MT5 as MT5Client
from mesa.risk import (
    Contexto,
    Limites,
    grupo_correlacion_de,
    puede_operar,
    verificar_conflicto_cuenta,
    verificar_riesgo_abierto_cuenta,
)


def _pos(symbol: str, tipo: int = 0, magic: int = 7700000, ticket: int = 1,
         price_open: float = 100.0, sl: float = 95.0, volume: float = 1.0,
         profit: float = 0.0, swap: float = 0.0):
    return SimpleNamespace(
        symbol=symbol,
        type=tipo,
        magic=magic,
        ticket=ticket,
        price_open=price_open,
        sl=sl,
        volume=volume,
        profit=profit,
        swap=swap,
    )


class _FakeM5:
    POSITION_TYPE_BUY, POSITION_TYPE_SELL = 0, 1
    DEAL_ENTRY_IN, DEAL_ENTRY_OUT, DEAL_ENTRY_INOUT, DEAL_ENTRY_OUT_BY = 0, 1, 2, 3

    def __init__(self, pos=(), deals=(), tick_size=0.01, tick_value=0.01):
        self._pos = list(pos)
        self._deals = list(deals)
        self._ts = tick_size
        self._tv = tick_value

    def positions_get(self, symbol=None):
        if symbol is None:
            return list(self._pos)
        return [p for p in self._pos if p.symbol == symbol]

    def symbol_info(self, sym):
        if sym == "SIN_INFO":
            return None
        return SimpleNamespace(trade_tick_size=self._ts, trade_tick_value=self._tv)

    def history_deals_get(self, a, b):
        return list(self._deals)


def _cli(m5, balance: float = 10_000.0, equity: float | None = None):
    c = MT5Client.__new__(MT5Client)
    c.mt5 = m5
    c.s = SimpleNamespace(magic=7700000, tz_local="America/El_Salvador")
    c.symbol = "BTCUSD"
    eq = balance if equity is None else equity
    c.cuenta = lambda: SimpleNamespace(balance=balance, equity=eq)
    return c


# ------------------------------------------------ 1. Correlación por grupo
def test_correlacion_crypto_bloquea_eth_si_hay_btc_propio_o_ajeno():
    pos_btc_propia = _pos("BTCUSD", tipo=0, magic=7700000, ticket=10)
    ok, mot = verificar_conflicto_cuenta("ETHUSD", 1, [pos_btc_propia], magic_propio=7700000)
    assert not ok and "correlacion_grupo:CRYPTO" in mot and "BTCUSD" in mot

    pos_btc_nexus = _pos("BTCUSD", tipo=0, magic=2026112808, ticket=11)
    ok2, mot2 = verificar_conflicto_cuenta("ETHUSD", -1, [pos_btc_nexus], magic_propio=7700000)
    assert not ok2 and "correlacion_grupo:CRYPTO" in mot2

    # Inverso: ETH abierto bloquea BTC
    pos_eth = _pos("ETHUSD", tipo=1, magic=7700000, ticket=12)
    ok3, mot3 = verificar_conflicto_cuenta("BTCUSD", 1, [pos_eth], magic_propio=7700000)
    assert not ok3 and "correlacion_grupo:CRYPTO" in mot3 and "ETHUSD" in mot3


def test_correlacion_cuenta_simbolos_distintos_y_no_tickets():
    """2 tickets de bot en ETHUSD cuentan como 1 símbolo activo en CRYPTO, no como 2."""
    eth_bot_1 = _pos("ETHUSD", tipo=0, magic=2026122608, ticket=657541164)
    eth_bot_2 = _pos("ETHUSD", tipo=0, magic=2026122608, ticket=657541176)

    # Con tope 2 en CRYPTO, 2 tickets en ETHUSD (1 símbolo) permiten abrir BTCUSD
    ok_btc, mot_btc = verificar_conflicto_cuenta(
        "BTCUSD", 1, [eth_bot_1, eth_bot_2],
        grupos_correlacion={"CRYPTO": ("BTCUSD", "ETHUSD")},
        max_posiciones_por_grupo=2,
        magic_propio=7700000,
    )
    assert ok_btc and mot_btc == "ok"

    # Anti-apilamiento por símbolo sigue bloqueando abrir otro ETHUSD frente a otro bot
    ok_eth, mot_eth = verificar_conflicto_cuenta(
        "ETHUSD", 1, [eth_bot_1, eth_bot_2],
        grupos_correlacion={"CRYPTO": ("BTCUSD", "ETHUSD")},
        max_posiciones_por_grupo=2,
        magic_propio=7700000,
    )
    assert not ok_eth and "BLOQUEADO_APILAMIENTO_SIMBOLO" in mot_eth

    # Con 2 símbolos distintos activos por bots (ETHUSD + BTCUSD) y tope 2, bloquea un 3er símbolo del grupo
    btc_pos = _pos("BTCUSD", tipo=0, magic=7700000, ticket=657541200)
    ok_sol, mot_sol = verificar_conflicto_cuenta(
        "SOLUSD", 1, [eth_bot_1, eth_bot_2, btc_pos],
        grupos_correlacion={"CRYPTO": ("BTCUSD", "ETHUSD", "SOLUSD")},
        max_posiciones_por_grupo=2,
        magic_propio=7700000,
    )
    assert not ok_sol
    assert "correlacion_grupo:CRYPTO" in mot_sol
    assert "2 símbolos activos" in mot_sol
    assert "BTCUSD" in mot_sol and "ETHUSD" in mot_sol


def test_manual_permite_misma_direccion_y_bloquea_opuesta():
    """Operación manual (magic=0) permite abrir misma dirección en el mismo símbolo y no bloquea correlación,
    pero MANTIENE el candado estricto anti-cobertura contra dirección opuesta y el bloqueo frente a otros bots."""
    eth_manual = _pos("ETHUSD", tipo=0, magic=0, ticket=657541164)

    # 1. Manual BUY en ETHUSD + bot BUY en ETHUSD -> PERMITIDO
    ok_same, mot_same = verificar_conflicto_cuenta(
        "ETHUSD", 1, [eth_manual],
        grupos_correlacion={"CRYPTO": ("BTCUSD", "ETHUSD")},
        max_posiciones_por_grupo=1,
        magic_propio=7700000,
    )
    assert ok_same and mot_same == "ok"

    # 2. Manual BUY en ETHUSD + bot SELL en ETHUSD -> BLOQUEADO (anti-cobertura estricta)
    ok_opp, mot_opp = verificar_conflicto_cuenta(
        "ETHUSD", -1, [eth_manual],
        grupos_correlacion={"CRYPTO": ("BTCUSD", "ETHUSD")},
        max_posiciones_por_grupo=2,
        magic_propio=7700000,
    )
    assert not ok_opp and "anti-cobertura" in mot_opp

    # 3. Manual BUY en ETHUSD no consume cupo correlacion_grupo:CRYPTO
    ok_btc, mot_btc = verificar_conflicto_cuenta(
        "BTCUSD", 1, [eth_manual],
        grupos_correlacion={"CRYPTO": ("BTCUSD", "ETHUSD")},
        max_posiciones_por_grupo=1,
        magic_propio=7700000,
    )
    assert ok_btc and mot_btc == "ok"

    # 4. Manual BUY + MESA BUY en ETHUSD -> otra MESA BUY sigue bloqueada (MESA no se duplica)
    eth_mesa = _pos("ETHUSD", tipo=0, magic=7700000, ticket=657541199)
    ok_dup, mot_dup = verificar_conflicto_cuenta(
        "ETHUSD", 1, [eth_manual, eth_mesa],
        grupos_correlacion={"CRYPTO": ("BTCUSD", "ETHUSD")},
        max_posiciones_por_grupo=2,
        magic_propio=7700000,
    )
    assert not ok_dup and "BLOQUEADO_APILAMIENTO_SIMBOLO" in mot_dup

    # 5. Bot BUY (NEXUS_ETH, magic=2026122608) en ETHUSD + MESA BUY -> SIGUE BLOQUEADO
    eth_nexus = _pos("ETHUSD", tipo=0, magic=2026122608, ticket=657541201)
    ok_bot, mot_bot = verificar_conflicto_cuenta(
        "ETHUSD", 1, [eth_nexus],
        grupos_correlacion={"CRYPTO": ("BTCUSD", "ETHUSD")},
        max_posiciones_por_grupo=2,
        magic_propio=7700000,
    )
    assert not ok_bot and "BLOQUEADO_APILAMIENTO_SIMBOLO" in mot_bot and "2026122608" in mot_bot


def test_correlacion_permite_activos_no_correlacionados():
    pos_btc = _pos("BTCUSD", tipo=0, magic=7700000, ticket=10)
    ok_gold, _ = verificar_conflicto_cuenta("GOLD", 1, [pos_btc], magic_propio=7700000)
    ok_nas, _ = verificar_conflicto_cuenta("US100Cash", -1, [pos_btc], magic_propio=7700000)
    assert ok_gold and ok_nas
    assert grupo_correlacion_de("BTCUSD") == "CRYPTO"
    assert grupo_correlacion_de("GOLD") is None


def test_correlacion_configurable_por_env(monkeypatch, tmp_path):
    monkeypatch.setenv("MODO", "demo")
    monkeypatch.setenv("GRUPOS_CORRELACION", "CRYPTO:BTCUSD,ETHUSD;INDICES:US100Cash")
    monkeypatch.setenv("MAX_POSICIONES_POR_GRUPO", "2")
    monkeypatch.setenv("BLOQUEAR_APILAMIENTO_CUENTA", "0")
    monkeypatch.setenv("MAX_RIESGO_ABIERTO_CUENTA_PCT", "0.90")
    s = load_settings(tmp_path / "no.env")
    assert s.grupos_correlacion == {"CRYPTO": ("BTCUSD", "ETHUSD"), "INDICES": ("US100Cash",)}
    assert s.max_posiciones_por_grupo == 2
    assert s.bloquear_apilamiento_cuenta is False
    assert s.max_riesgo_abierto_cuenta_pct == 0.90

    monkeypatch.setenv("GRUPOS_CORRELACION", "NONE")
    s2 = load_settings(tmp_path / "no.env")
    assert s2.grupos_correlacion == {}


# --------------------------------- 2. Anti-apilamiento y anti-cobertura cross-bot
def test_nexus_buy_btc_bloquea_buy_y_sell_de_mesa():
    pos_nexus = _pos("BTCUSD", tipo=0, magic=2026112808, ticket=201)

    # Misma dirección -> bloqueado por anti-apilamiento
    ok_buy, mot_buy = verificar_conflicto_cuenta("BTCUSD", 1, [pos_nexus], magic_propio=7700000)
    assert not ok_buy
    assert "BLOQUEADO_APILAMIENTO_SIMBOLO" in mot_buy
    assert "2026112808" in mot_buy

    # Dirección contraria -> sigue bloqueado por anti-cobertura
    ok_sell, mot_sell = verificar_conflicto_cuenta("BTCUSD", -1, [pos_nexus], magic_propio=7700000)
    assert not ok_sell and "anti-cobertura" in mot_sell

    # Incluso con bloquear_apilamiento_cuenta=False, anti-cobertura sigue bloqueando opuesta
    ok_buy_off, _ = verificar_conflicto_cuenta(
        "BTCUSD", 1, [pos_nexus], bloquear_apilamiento_cuenta=False, max_posiciones_por_grupo=0, magic_propio=7700000
    )
    ok_sell_off, mot_sell_off = verificar_conflicto_cuenta(
        "BTCUSD", -1, [pos_nexus], bloquear_apilamiento_cuenta=False, max_posiciones_por_grupo=0, magic_propio=7700000
    )
    assert ok_buy_off
    assert not ok_sell_off and "anti-cobertura" in mot_sell_off


def test_runner_conflicto_usa_posiciones_cuenta():
    pos_btc_nexus = _pos("BTCUSD", tipo=0, magic=2026112808, ticket=301)

    class FakeMT:
        symbol = "ETHUSD"
        def posiciones_cuenta(self):
            return [pos_btc_nexus]
        def posiciones_simbolo(self):
            return []
        def posiciones_propias(self):
            return []

    s = SimpleNamespace(
        magic=7700000,
        grupos_correlacion={"CRYPTO": ("BTCUSD", "ETHUSD")},
        max_posiciones_por_grupo=1,
        bloquear_apilamiento_cuenta=True,
    )
    mot = runner._conflicto_posicion_abierta(FakeMT(), 1, s, simbolo="ETHUSD")
    assert mot is not None and "correlacion_grupo:CRYPTO" in mot

    mot_gold = runner._conflicto_posicion_abierta(FakeMT(), 1, s, simbolo="GOLD")
    assert mot_gold is None


# ------------------------------------ 3. Stop diario global a nivel cuenta
def test_stop_diario_cuenta_incluye_otros_bots_y_flotante(monkeypatch):
    ahora = int(time.time())
    D = lambda pid, mg, ent, pr, ty=1: SimpleNamespace(
        magic=mg, position_id=pid, time=ahora - 60, profit=pr, swap=0.0,
        commission=0.0, entry=ent, symbol="BTCUSD", type=ty, volume=0.1, price=100.0, comment=""
    )
    # NEXUS perdió -110 USD realizado hoy, Mesa perdió -20 USD realizado hoy, y hay -30 USD flotante (total -160 USD)
    # Balance actual = 9870 -> balance inicio día = 9870 - (-130) = 10000 -> -160 = -1.6% <= -1.5%
    deals = [
        D(1, 2026112808, 1, -110.0),
        D(2, 7700000, 1, -20.0),
        D(3, 0, 1, 5000.0, ty=2),  # depósito/balance (type=2): NO debe distorsionar PnL trading
    ]
    pos_flot = [_pos("GOLD", tipo=0, magic=2026112808, ticket=401, profit=-30.0)]
    c = _cli(_FakeM5(pos=pos_flot, deals=deals), balance=9_870.0, equity=9_840.0)
    monkeypatch.setattr(c, "_dia_local", lambda ts: "hoy")

    r_cta = c.resumen_dia_cuenta("hoy")
    assert round(r_cta["realizado"], 2) == -130.0
    assert round(r_cta["flotante"], 2) == -30.0
    assert round(r_cta["pnl_hoy"], 2) == -160.0
    assert round(r_cta["balance_inicio_dia"], 2) == 10_000.0

    ctx = Contexto(
        modo="demo",
        cuenta_demo=True,
        pausado=False,
        confianza=85,
        spread_usd=10.0,
        posiciones_propias=0,
        ops_hoy=0,
        pnl_hoy=r_cta["pnl_hoy"],
        balance_inicio_dia=r_cta["balance_inicio_dia"],
    )
    lim = Limites(stop_diario_pct=1.5)
    ok, mot = puede_operar(ctx, lim)
    assert not ok and "stop diario" in mot


# ------------------------------------ 4. Tope de riesgo abierto a nivel cuenta
def test_riesgo_abierto_cuenta_suma_todos_los_bots_y_fallback_sin_sl():
    # Equity = 10,000 -> 0.75% cap = 75 USD; 0.25% fallback = 25 USD
    # Pos 1 (Mesa): BUY @ 100, SL 70, vol 1 -> 30 USD riesgo (0.30%)
    # Pos 2 (NEXUS): BUY @ 100, sin SL (sl=0) -> fallback 25 USD (0.25%)
    # Pos 3 (GOLD_NEXUS): SELL @ 100, SL 95 (ya en ganancia / BE) -> 0 USD riesgo
    pos = [
        _pos("BTCUSD", tipo=0, magic=7700000, ticket=1, price_open=100.0, sl=70.0, volume=1.0),
        _pos("US100Cash", tipo=0, magic=2026112808, ticket=2, price_open=100.0, sl=0.0, volume=1.0),
        _pos("GOLD", tipo=1, magic=999999, ticket=3, price_open=100.0, sl=95.0, volume=1.0),
    ]
    c = _cli(_FakeM5(pos=pos), balance=10_000.0, equity=10_000.0)
    riesgo_cta = c.riesgo_abierto_cuenta_usd(riesgo_fallback_pct=0.25)
    assert round(riesgo_cta, 2) == 55.0  # 30 + 25 + 0

    # Nueva orden de 0.25% (25 USD) -> 55 + 25 = 80 USD (0.80%) > 0.75% -> BLOQUEADO
    ok_over, mot_over = verificar_riesgo_abierto_cuenta(riesgo_cta, 25.0, 10_000.0, 0.75)
    assert not ok_over and "riesgo_abierto_cuenta" in mot_over and "0.80%" in mot_over

    # Nueva orden de 0.20% (20 USD) -> 55 + 20 = 75 USD (0.75%) <= 0.75% -> PERMITIDO
    ok_fit, _ = verificar_riesgo_abierto_cuenta(riesgo_cta, 20.0, 10_000.0, 0.75)
    assert ok_fit
