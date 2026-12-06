import pytest

from mesa.risk import Contexto, Limites, lotes, puede_operar, stop_diario_alcanzado

BTC = dict(tick_value=0.01, tick_size=0.01, vol_min=0.01, vol_step=0.01, vol_max=100.0)


def ctx(**kw):
    base = dict(modo="demo", cuenta_demo=True, pausado=False, confianza=80, spread_usd=40.0,
                posiciones_propias=0, ops_hoy=0, pnl_hoy=0.0, balance_inicio_dia=10_000.0)
    base.update(kw)
    return Contexto(**base)


# ------------------------------------------------------------------ sizing
def test_lotes_riesgo_025():
    # 0.25% de 88420 = 221.05 USD; SL a 600 USD -> 0.368 -> redondeo abajo 0.36
    assert lotes(88_420, 0.25, 600.0, **BTC) == pytest.approx(0.36)


def test_lotes_nunca_excede_riesgo():
    for dist in (137.0, 555.5, 1234.5, 3001.0):
        v = lotes(10_000, 0.25, dist, **BTC)
        assert v * dist <= 25.0 + 1e-9


def test_lotes_cero_si_minimo_excede_riesgo():
    # 0.25% de 1000 = 2.5 USD; 0.01 lote con SL 600 = 6 USD > 2.5 -> no operar
    assert lotes(1_000, 0.25, 600.0, **BTC) == 0.0


def test_lotes_tope_vol_max():
    assert lotes(10_000_000, 0.25, 10.0, **{**BTC, "vol_max": 5.0}) == 5.0


@pytest.mark.parametrize("bad", [dict(balance=0), dict(dist_sl=0), dict(riesgo_pct=-1)])
def test_lotes_entradas_invalidas(bad):
    args = dict(balance=10_000, riesgo_pct=0.25, dist_sl=500.0, **BTC)
    args.update(bad)
    assert lotes(**args) == 0.0


# ----------------------------------------------------------------- límites
def test_ok_en_demo():
    assert puede_operar(ctx()) == (True, "ok")


def test_solo_senales_nunca_opera():
    ok, m = puede_operar(ctx(modo="solo_senales"))
    assert not ok and "solo_senales" in m


def test_cuenta_real_sin_modo_real_no_opera():
    ok, m = puede_operar(ctx(cuenta_demo=False, modo="demo"))
    assert not ok and "NO demo" in m


def test_modo_real_en_cuenta_real_permitido():
    assert puede_operar(ctx(cuenta_demo=False, modo="real"))[0]


@pytest.mark.parametrize("kw,frag", [
    (dict(confianza=69), "confianza"),
    (dict(spread_usd=80.01), "spread"),
    (dict(posiciones_propias=1), "posición"),
    (dict(ops_hoy=3), "operaciones hoy"),
    (dict(pnl_hoy=-100.0), "stop diario"),
    (dict(pausado=True), "pausa"),
    (dict(tiene_sl_tp=False), "SL/TP"),
])
def test_bloqueos(kw, frag):
    ok, m = puede_operar(ctx(**kw))
    assert not ok and frag in m


def test_bordes_permitidos():
    assert puede_operar(ctx(confianza=70, spread_usd=80.0, ops_hoy=2, pnl_hoy=-99.99))[0]


def test_stop_diario():
    assert stop_diario_alcanzado(-100.0, 10_000, 1.0)
    assert not stop_diario_alcanzado(-99.0, 10_000, 1.0)
    assert not stop_diario_alcanzado(-1e9, 0, 1.0)


def test_limites_personalizados():
    assert not puede_operar(ctx(confianza=75), Limites(min_confianza=80))[0]


# ------------------------------------------------ filtros para el panel
import itertools  # noqa: E402

from mesa.risk import evaluar_filtros  # noqa: E402


def test_evaluar_filtros_coincide_con_puede_operar():
    """El panel nunca puede mostrar 'todo verde' si el motor bloquea, ni al revés."""
    variantes = dict(modo=["solo_senales", "demo", "real"], cuenta_demo=[True, False], pausado=[False, True],
                     confianza=[69, 70], spread_usd=[80.0, 80.5], posiciones_propias=[0, 1], ops_hoy=[2, 3],
                     pnl_hoy=[-99.0, -100.0], tiene_sl_tp=[True, False])
    claves = list(variantes)
    for combo in itertools.product(*variantes.values()):
        c = ctx(**dict(zip(claves, combo)))
        filtros = evaluar_filtros(c)
        assert all(f["ok"] for f in filtros) == puede_operar(c)[0], dict(zip(claves, combo))
