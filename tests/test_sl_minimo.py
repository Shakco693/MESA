"""Distancia mínima del SL en spreads (8-dic-2026).

De dónde sale: las salidas por stop REALES de la Mesa, medidas en la cuenta demo.

    stop/spread   74,8x  54,5x  16,4x  16,1x  15,5x   8,6x   8,0x   5,8x   4,3x
    desliza (R)   +0,01  +0,01  +0,01  +0,01  +0,02  +0,02  +0,03  +0,12  +0,25

En R duele el doble si el stop mide la mitad, porque R ES el stop. Y un stop ceñido salta en movimientos
rápidos, que es justo cuando el libro se vacía: el deslizamiento medido fue de 1,07 spreads a 4,3x frente
a 0,22 en los amplios.

Sobre las 1.438 operaciones de DON con el deslizamiento dentro, el umbral de 4 spreads aguanta las tres
hipótesis de coste probadas:

    k (spreads deslizados)    sin regla          con 4x
    0,5                   +770,0 R / 55,3R   +755,4 R / 38,0R
    1,0  (el medido)      +660,3 R / 75,9R   +713,3 R / 39,5R   <- gana MÁS y la mitad de caída
    1,5                   +550,6 R / 100,1R  +671,2 R / 41,1R

Con el coste real la regla no cuesta rendimiento: lo añade. Y cualquier umbral de 3 en adelante da la
misma caída, así que el 4 no es un valor delicado.
"""
import pytest

from mesa.config import load_settings
from mesa.risk import Contexto, Limites, evaluar_filtros, puede_operar, sl_demasiado_cerca

BASE = dict(modo="demo", cuenta_demo=True, pausado=False, confianza=100, spread_usd=40.0,
            posiciones_propias=0, ops_hoy=0, pnl_hoy=0.0, balance_inicio_dia=100_000.0)


def ctx(dist_sl, **kw):
    return Contexto(**{**BASE, **kw}, dist_sl=dist_sl)


L = Limites(min_confianza=0)


# ---------------------------------------------------------------- la regla
def test_un_sl_pegado_al_spread_no_opera():
    ok, mot = puede_operar(ctx(100.0), L)          # 2,5 spreads
    assert not ok and "spreads" in mot and "mínimo 4" in mot


def test_el_sl_de_don_pasa_de_sobra():
    """DON pone el stop a 1,5 ATR: en Bitcoin son ~15 spreads. Nunca lo roza."""
    assert puede_operar(ctx(621.83), L) == (True, "ok")


def test_el_umbral_es_exactamente_el_limite():
    assert sl_demasiado_cerca(ctx(159.9), L) is True       # 3,99 spreads: bloquea
    assert sl_demasiado_cerca(ctx(160.0), L) is False      # 4,00 spreads justos: pasa
    assert sl_demasiado_cerca(ctx(160.1), L) is False


def test_sin_spread_no_se_bloquea_nada():
    """Si el bróker no da spread no se puede calcular la relación: ante la duda, no se inventa un veto."""
    assert not sl_demasiado_cerca(ctx(100.0, spread_usd=0.0), L)


def test_sin_sl_lo_veta_el_filtro_de_siempre():
    """dist_sl=0 significa «no lo sé», no «está pegado». De una orden sin SL ya se ocupa tiene_sl_tp."""
    assert not sl_demasiado_cerca(ctx(0.0), L)
    ok, mot = puede_operar(ctx(0.0, tiene_sl_tp=False), L)
    assert not ok and "sin SL/TP" in mot


def test_se_puede_desactivar():
    assert not sl_demasiado_cerca(ctx(1.0), Limites(min_confianza=0, min_sl_spreads=0))


# ---------------------------------------------------------------- integración
def test_el_panel_muestra_el_mismo_veredicto_que_la_decision():
    """evaluar_filtros es solo para mostrar, pero tiene que coincidir con quien decide."""
    for dist in (50.0, 159.9, 160.1, 621.83):
        c = ctx(dist)
        fila = [f for f in evaluar_filtros(c, L) if "spreads" in f["filtro"]]
        assert len(fila) == 1, "el filtro del SL no aparece una sola vez en el panel"
        assert fila[0]["ok"] is (not sl_demasiado_cerca(c, L))


def test_el_runner_pasa_la_distancia_del_sl():
    """Sin esto el filtro existiría pero nunca vería un valor: dist_sl se quedaría en 0."""
    import inspect
    from mesa import runner
    assert "dist_sl=d_sl" in inspect.getsource(runner.ciclo)


def test_el_ajuste_llega_desde_el_entorno(monkeypatch, tmp_path):
    monkeypatch.setenv("MODO", "demo")
    monkeypatch.setenv("MIN_SL_SPREADS", "6")
    monkeypatch.setattr("mesa.config.ROOT", tmp_path)
    (tmp_path / ".env").write_text("", encoding="utf-8")
    assert load_settings(tmp_path / ".env").min_sl_spreads == 6.0


def test_por_defecto_son_cuatro_spreads():
    assert Limites().min_sl_spreads == 4.0
    from mesa.runner import limites
    assert limites(load_settings(), None, "BTCUSD").min_sl_spreads == 4.0


def test_la_operacion_que_motivo_la_regla():
    """8-dic 04:00, VENTA 0,48 BTCUSD: stop a 173,89 puntos con spread 40 = 4,3 spreads. Se deslizó
    42,91 puntos (0,25 R, 20,60 USD). Queda JUSTO por encima del umbral y sigue operándose: la regla es
    un filtro estadístico, no una garantía por operación. A 4,3x el backtest dice que aún compensa."""
    assert puede_operar(ctx(173.89), L) == (True, "ok")
    assert not puede_operar(ctx(159.0), L)[0]


def test_el_arranque_deja_constancia_del_filtro():
    """Si no sale en el log de arranque no hay forma de confirmar que está activo tras un reinicio."""
    from mesa.runner import texto_limites
    assert "SL mínimo 4 spreads" in texto_limites(load_settings())
