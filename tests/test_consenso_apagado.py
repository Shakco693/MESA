"""Con el consenso apagado: no abre, pero SIGUE cuidando lo que dejó abierto.

La trampa que estas pruebas cierran: al apagar una familia es fácil dejar huérfanas sus posiciones
vivas. El 12-dic quedaron cuatro abiertas (dos GOLD y dos US100Cash) cuando se apagó el consenso
(ADR-0017). Si `gestionar_consenso` dependiera del interruptor, esas cuatro se quedarían sin
break-even y nadie se enteraría hasta leer el registro.

Se EJECUTA el gestor con dobles, no se mira el texto del código: un test que leyera `runner.py`
pasaría en verde aunque el gestor nunca se llamara.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from mesa.runner import consenso_activo, gestionar_consenso


class _MT5Falso:
    POSITION_TYPE_BUY = 0

    def __init__(self):
        self.mt5 = SimpleNamespace(POSITION_TYPE_BUY=0)
        self.movidos: list[tuple[int, float]] = []
        self.posiciones: list[SimpleNamespace] = []

    def posiciones_propias_todas(self):
        return self.posiciones

    def para(self, _sym):
        return self

    def modificar_sl(self, x, nuevo):
        self.movidos.append((x.ticket, nuevo))


def _venta(ticket, abre, sl, actual, comment="mesa_consenso"):
    return SimpleNamespace(ticket=ticket, symbol="GOLD", type=1, comment=comment,
                           price_open=abre, sl=sl, price_current=actual)


@pytest.fixture
def s_apagado():
    return SimpleNamespace(consenso=False, modo="demo", be_consenso_r=1.5)


def test_apagado_no_abre(s_apagado):
    for sym in ("BTCUSD", "US100Cash", "GOLD", "ETHUSD"):
        assert consenso_activo(s_apagado, sym) is False


def test_apagado_sigue_moviendo_el_stop_a_break_even(s_apagado):
    """Una venta que ya va +1,5 R: el stop debe irse a la entrada aunque la familia esté apagada."""
    mt = _MT5Falso()
    # abre 100, stop 110 -> R = 10. A +1,5 R el precio está en 85.
    mt.posiciones = [_venta(1, abre=100.0, sl=110.0, actual=85.0)]
    gestionar_consenso(s_apagado, mt)
    assert mt.movidos == [(1, 100.0)], "el consenso apagado dejó de proteger una posición viva"


def test_no_toca_las_que_aun_no_llegan(s_apagado):
    mt = _MT5Falso()
    mt.posiciones = [_venta(2, abre=100.0, sl=110.0, actual=95.0)]      # solo +0,5 R
    gestionar_consenso(s_apagado, mt)
    assert mt.movidos == []


def test_no_toca_posiciones_de_otras_familias(s_apagado):
    mt = _MT5Falso()
    mt.posiciones = [_venta(3, abre=100.0, sl=110.0, actual=85.0, comment="mesa_don")]
    gestionar_consenso(s_apagado, mt)
    assert mt.movidos == []


def test_el_despliegue_dice_cortada():
    """El .env y el archivo de despliegue tienen que contar la misma historia."""
    import json
    from pathlib import Path
    d = json.loads(Path("research/instrumentos/despliegue.json").read_text(encoding="utf-8"))
    assert d["CONSENSO"]["estado"] == "CORTADA"
    assert d["CONSENSO"]["riesgo_pct"] == 0.0


def test_don_sigue_operando_en_los_cuatro():
    """Apagar el consenso no puede dejar la Mesa sin ninguna familia operando."""
    from mesa import estrategia_don as don
    d = don.despliegue()
    assert d["estado"] in don.ESTADOS_OPERA
    assert set(d["simbolos"]) == {"BTCUSD", "GOLD", "US100Cash", "ETHUSD"}
