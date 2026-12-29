"""El CONSENSO ya tiene gestor: break-even (10-dic-2026).

Era la única familia sin gestión: DON tiene trailing ATR, PA break-even a 1 R y salida por tiempo, F2
su chandelier. Las posiciones de `mesa_consenso` se abrían y no se tocaban hasta el SL o el TP.

Lo que lo destapó: el 10-dic las ocho abiertas llegaron a sumar **+183,90 USD** y acabaron en
**−241,46** —425,36 devueltos—. Las ocho estuvieron en positivo; la mejor llegó a +0,63 R.

El usuario pidió el break-even sabiendo lo que mide el backtest, que va en contra:

    Oro, 10 años, frente a −237,5 R sin break-even
      +0,3 R -> −1.414,6 R      +0,8 R -> −785,3 R      +1,5 R -> −455,8 R
      +0,5 R -> −1.132,4 R      +1,0 R -> −637,7 R

Y no solo pierde más: **cuadruplica las operaciones** (2.311 -> 4.790 a +0,3 R), porque cerrar en la
entrada libera el hueco y entra otra señal enseguida. El acierto cae al 1,9 %.

Por eso el valor por defecto es 1,5 R, el menos dañino de los medidos.
"""
from types import SimpleNamespace

import pytest

from mesa.config import ROOT, load_settings
from mesa.runner import gestionar_consenso


class FalsoMT5:
    POSITION_TYPE_BUY = 0


class FalsoMT:
    def __init__(self, posiciones):
        self._p = posiciones
        self.mt5 = FalsoMT5()
        self.movidos = []

    def posiciones_propias_todas(self):
        return self._p

    def para(self, _sym):
        return self

    def modificar_sl(self, pos, sl):
        self.movidos.append((pos.ticket, sl))


def pos(ticket=1, tipo=1, entrada=100.0, sl=102.0, actual=100.0, comment="mesa_consenso", symbol="GOLD"):
    return SimpleNamespace(ticket=ticket, type=tipo, price_open=entrada, sl=sl,
                           price_current=actual, comment=comment, symbol=symbol)


def s_(be=1.5):
    s = load_settings()
    s.be_consenso_r = be
    return s


# ---------------------------------------------------------------- comportamiento
def test_mueve_el_stop_al_alcanzar_el_umbral():
    """VENTA con entrada 100 y stop 102: R = 2. A +1,5 R el precio está en 97."""
    mt = FalsoMT([pos(actual=97.0)])
    gestionar_consenso(s_(1.5), mt)
    assert mt.movidos == [(1, 100.0)]


def test_no_lo_mueve_antes_de_tiempo():
    mt = FalsoMT([pos(actual=98.0)])        # +1,0 R, por debajo de 1,5
    gestionar_consenso(s_(1.5), mt)
    assert mt.movidos == []


def test_nunca_afloja_un_stop_ya_protegido():
    """Si el stop ya está en la entrada o mejor, no se toca: el break-even solo sube."""
    mt = FalsoMT([pos(sl=100.0, actual=95.0), pos(ticket=2, sl=99.0, actual=95.0)])
    gestionar_consenso(s_(1.5), mt)
    assert mt.movidos == []


def test_solo_toca_las_del_consenso():
    """DON, PA y F2 tienen su propio gestor: pisarles el stop rompería su estrategia."""
    mt = FalsoMT([pos(ticket=1, actual=97.0, comment="mesa_don"),
                  pos(ticket=2, actual=97.0, comment="mesa_pa_BL"),
                  pos(ticket=3, actual=97.0, comment="mesa_btc"),
                  pos(ticket=4, actual=97.0, comment="mesa_consenso")])
    gestionar_consenso(s_(1.5), mt)
    assert [t for t, _ in mt.movidos] == [4]


def test_se_puede_apagar():
    mt = FalsoMT([pos(actual=90.0)])
    gestionar_consenso(s_(0), mt)
    assert mt.movidos == []


def test_tambien_funciona_en_compras():
    mt = FalsoMT([pos(tipo=0, entrada=100.0, sl=98.0, actual=103.0)])   # R=2, +1,5 R
    gestionar_consenso(s_(1.5), mt)
    assert mt.movidos == [(1, 100.0)]


def test_un_stop_invalido_no_tumba_el_gestor():
    mt = FalsoMT([pos(sl=100.0, actual=97.0)])      # r_px = 0
    gestionar_consenso(s_(1.5), mt)
    assert mt.movidos == []


# ---------------------------------------------------------------- despliegue
def test_el_valor_por_defecto_es_el_menos_daniño_medido():
    """1,5 R cuesta −218 R frente a no hacerlo; +0,3 R cuesta −1.177 R. Si alguien lo baja, que sea
    a propósito y sabiendo el precio."""
    assert load_settings().be_consenso_r == 1.5


def test_el_ciclo_lo_llama():
    import inspect
    from mesa import runner
    f = inspect.getsource(runner.ciclo)
    assert "gestionar_consenso(s, mt)" in f
    assert f.index("gestionar_consenso") < f.index("gestionar_don")


@pytest.mark.skipif(not (ROOT / ".env").exists(), reason="comprueba el .env del equipo que opera")
def test_dos_posiciones_por_instrumento():
    from mesa.runner import limites
    assert limites(load_settings(), None, "US100Cash").max_posiciones == 2
