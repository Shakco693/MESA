"""ADR-0032: dos estrategias distintas pueden estar a la vez en el mismo activo y dirección. Nada más se afloja."""
from types import SimpleNamespace as NS

import pytest

from mesa import runner
from mesa.config import Settings, load_settings
from mesa.journal import Estado
from scripts.ci_politica import despliegues

MAGIC = Settings().magic


def _pos(tk, lado=1, sym="GOLD", magic=MAGIC, comment=""):
    return NS(ticket=tk, symbol=sym, type=0 if lado > 0 else 1, magic=magic, comment=comment)


def _choca(tmp_path, posiciones, registro, familia="MOM_H1", lado=1, sym="GOLD", modo="demo", margen=2, **kw):
    est = Estado(tmp_path / "e.json")
    for clave, tks in registro.items():
        est[clave] = {str(t): {} for t in tks}
    mt = NS(symbol=sym, posiciones_cuenta=lambda: posiciones, cuenta=lambda: NS(margin_mode=margen))
    return runner._conflicto_posicion_abierta(mt, lado, Settings(modo=modo, **kw), simbolo=sym, est=est, familia=familia)


def test_cabe_una_segunda_estrategia_distinta_en_la_misma_direccion(tmp_path):
    assert _choca(tmp_path, [_pos(1)], {"don_abiertas": [1]}) is None


@pytest.mark.parametrize("caso,posiciones,registro,kw", [
    ("la misma estrategia otra vez", [_pos(1)], {"mom_abiertas": [1]}, {}),
    ("una tercera", [_pos(1), _pos(2)], {"don_abiertas": [1], "agil_abiertas": [2]}, {}),
    ("la dirección contraria", [_pos(1)], {"don_abiertas": [1]}, {"lado": -1}),
    ("una posición nuestra sin identificar", [_pos(1, comment="mesa_don")], {}, {}),
    ("otro bot en el activo", [_pos(1, magic=2026122608)], {"don_abiertas": [1]}, {}),
    ("estrategia no medida que entra", [_pos(1)], {"don_abiertas": [1]}, {"familia": "SQUEEZE_H1"}),
    ("estrategia no medida que está", [_pos(1)], {"sqz_abiertas": [1]}, {}),
    ("cuenta real", [_pos(1)], {"don_abiertas": [1]}, {"modo": "real"}),
    ("cuenta que funde las posiciones", [_pos(1)], {"don_abiertas": [1]}, {"margen": 0}),
    ("apagado en el .env", [_pos(1)], {"don_abiertas": [1]}, {"max_posiciones_por_simbolo": 1}),
])
def test_todo_lo_demas_sigue_bloqueado(tmp_path, caso, posiciones, registro, kw):
    assert _choca(tmp_path, posiciones, registro, **kw), caso


def test_el_env_no_puede_pasar_de_dos(tmp_path, monkeypatch):
    for v, esperado in (("9", 2), ("0", 1), ("1", 1)):
        monkeypatch.setenv("MAX_POSICIONES_POR_SIMBOLO", v)
        assert load_settings(tmp_path / "no.env").max_posiciones_por_simbolo == esperado


@pytest.mark.parametrize("params,mal", [({"tp_r": 1.0}, True), ({"tp_r": 1.5}, True), ({"tp_r": 2.0}, False),
                                        ({"tp_atr": 12.0, "sl_atr": 1.5}, False), ({"tp_atr": 1.5, "sl_atr": 1.5}, True), ({}, False)])
def test_ci_rechaza_una_estrategia_anunciada_que_nunca_podria_abrir(params, mal):
    """LH estuvo tres semanas como EXPERIMENTAL con objetivo 1 R, por debajo del mínimo de 1,5 R."""
    errores, _ = despliegues({"x/X": {"estado": "EXPERIMENTAL", "familia": "X", "riesgo_pct": 0.1, "params": params}}, {})
    assert bool(errores) is mal


def test_de_punta_a_punta_la_segunda_orden_sale_y_queda_registrada(tmp_path, monkeypatch):
    """Ciclo entero: DON ya está comprada en BTCUSD y llega una compra de MOM."""
    from tests.test_volatilidad import _abre, _dias
    don_ = _pos(1, sym="BTCUSD")
    for k, v in dict(price_open=47_500.0, price_current=48_000.0, sl=47_000.0, tp=60_000.0, time=0, profit=0.0, volume=0.1).items():
        setattr(don_, k, v)
    ahora = "2026-12-13T09:00:00+00:00"; reg = {"don_abiertas": {"1": {"entrada": 47_500.0, "atr": 100_000.0, "pico": 48_000.0, "t": ahora}}}
    lotes, fila, est = _abre(tmp_path, monkeypatch, _dias(0.01), abiertas=[don_], registro=reg, max_posiciones=2)
    assert lotes == [0.16], fila.get("motivo_ejecucion")
    assert set(est["don_abiertas"]) == {"1"} and len(est["mom_abiertas"]) == 1
    otro = tmp_path / "uno"; otro.mkdir()
    lotes, fila, _ = _abre(otro, monkeypatch, _dias(0.01), abiertas=[don_], registro=reg, max_posiciones=2, max_posiciones_por_simbolo=1)
    assert lotes == [] and "BLOQUEADO_APILAMIENTO_SIMBOLO" in str(fila.get("motivo_ejecucion"))
    otro = tmp_path / "tope"; otro.mkdir()
    lotes, fila, _ = _abre(otro, monkeypatch, _dias(0.01), abiertas=[don_], registro=reg, max_posiciones=1)
    assert lotes == [] and "posición propia abierta" in str(fila.get("motivo_ejecucion"))      # el límite del operador manda


def test_cada_estrategia_mueve_solo_su_stop(tmp_path):
    from datetime import datetime, timezone
    est, movidos, t = Estado(tmp_path / "e.json"), [], datetime(2026, 12, 29, 10, tzinfo=timezone.utc)
    est["don_abiertas"] = {"1": {"entrada": 1000.0, "atr": 10.0, "pico": 1000.0, "t": t.isoformat()}}
    est["mom_abiertas"] = {"2": {"simbolo": "BTCUSD", "lado": 1, "entrada": 1000.0, "sl_inicial": 978.0, "atr_entrada": 10.0, "dist_sl": 22.0,
                                 "mejor_precio": 1000.0, "be_activo": False, "ts_entrada": t.isoformat(), "t": t.isoformat()}}
    ps = [NS(ticket=k, symbol="BTCUSD", type=0, price_open=1000.0, price_current=1100.0, sl=sl, comment=c) for k, sl, c in ((1, 985.0, "mesa_don"), (2, 978.0, "mesa_mom"))]
    mt = NS(symbol="BTCUSD", posiciones_propias_todas=lambda: ps, modificar_sl=lambda p, sl: movidos.append((p.ticket, sl)) or True); mt.para = lambda s: mt
    runner.gestionar_don(Settings(), mt, est, t); assert movidos == [(1, pytest.approx(1040.0))]
    movidos.clear(); runner.gestionar_mom(Settings(), mt, est, t); assert movidos == [(2, pytest.approx(1040.0))]
    assert set(est["don_abiertas"]) == {"1"} and set(est["mom_abiertas"]) == {"2"}
