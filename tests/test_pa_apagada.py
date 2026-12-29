"""Con PA apagada: no abre, pero SIGUE cuidando lo que dejó abierto (ADR-0018).

Mismo riesgo que al apagar el consenso: dejar huérfanas las posiciones vivas de la familia. Las de PA
dependen de dos cosas que nadie más hace por ellas — el break-even a 1 R y la salida por tiempo a las
8 h. Si se perdieran, una posición de PA se quedaría corriendo sin límite de tiempo.

Se EJECUTA `gestionar_pa` con dobles. Una prueba que leyera `runner.py` pasaría en verde aunque el
gestor nunca llegara a llamarse.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from mesa import estrategia_pa as pa
from mesa.runner import gestionar_pa


class _MT5Falso:
    def __init__(self, vivas):
        self.mt5 = SimpleNamespace(POSITION_TYPE_BUY=0, history_deals_get=lambda **k: [])
        self._vivas = vivas
        self.cerradas, self.movidos = [], []

    def posiciones_propias(self):
        return self._vivas

    def posiciones_propias_todas(self):
        """`pa_abiertas` es estado global, así que el gestor mira todos los instrumentos.
        Ver el comentario de gestionar_pa: la vista acotada le borraba entradas."""
        return self._vivas

    def para(self, _sym):
        return self

    def cerrar(self, x):
        self.cerradas.append(x.ticket)

    def modificar_sl(self, x, nuevo):
        self.movidos.append((x.ticket, nuevo))


class _Estado(dict):
    @property
    def d(self):
        return self

    def __setitem__(self, k, v):
        dict.__setitem__(self, k, v)


def _pos(ticket, abre, sl, actual):
    return SimpleNamespace(ticket=ticket, symbol="BTCUSD", type=1, comment="mesa_pa_BL",
                           price_open=abre, sl=sl, price_current=actual)


@pytest.fixture
def ahora():
    return datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def test_pa_no_opera_tras_el_corte():
    """`pa.despliegue()` no expone riesgo_pct, así que el archivo se lee aparte: las dos cosas tienen
    que contar la misma historia o alguien podría reactivarla a medias."""
    import json
    from pathlib import Path
    assert pa.despliegue()["estado"] not in pa.ESTADOS_OPERA
    crudo = json.loads(Path("research/pa/despliegue.json").read_text(encoding="utf-8"))
    assert crudo["estado"] == "CORTADA"
    assert crudo["riesgo_pct"] == 0.0


def test_apagada_sigue_moviendo_a_break_even(ahora):
    """Venta que ya va +1 R: el stop va a la entrada aunque la familia esté cortada."""
    # abre 100, SL 110 -> R = 10. A +1 R el precio está en 90.
    x = _pos(1, abre=100.0, sl=110.0, actual=90.0)
    mt = _MT5Falso([x])
    est = _Estado(pa_abiertas={"1": {"sl": 110.0, "t": (ahora - timedelta(hours=1)).isoformat(),
                                     "entrada": 100.0, "tp": 85.0, "riesgo_usd": 80.0, "patron": "BL"}})
    gestionar_pa(SimpleNamespace(modo="demo"), mt, SimpleNamespace(enviar=lambda *_: None), est, ahora)
    assert mt.movidos == [(1, 100.0)], "PA apagada dejó de proteger una posición viva"


def test_apagada_sigue_cerrando_por_tiempo(ahora):
    """La salida a las 8 h es el único límite de duración que tienen las posiciones de PA."""
    x = _pos(2, abre=100.0, sl=110.0, actual=101.0)
    mt = _MT5Falso([x])
    viejo = (ahora - timedelta(hours=pa.params_desplegados().max_horas + 0.5)).isoformat()
    est = _Estado(pa_abiertas={"2": {"sl": 110.0, "t": viejo, "entrada": 100.0, "tp": 85.0,
                                     "riesgo_usd": 80.0, "patron": "BL"}})
    gestionar_pa(SimpleNamespace(modo="demo"), mt, SimpleNamespace(enviar=lambda *_: None), est, ahora)
    assert mt.cerradas == [2], "PA apagada dejó una posición corriendo sin límite de tiempo"


def test_no_toca_posiciones_de_otras_familias(ahora):
    x = _pos(3, abre=100.0, sl=110.0, actual=90.0)
    x.comment = "mesa_don"
    mt = _MT5Falso([x])
    est = _Estado(pa_abiertas={"3": {"sl": 110.0, "t": ahora.isoformat(), "entrada": 100.0,
                                     "tp": 85.0, "riesgo_usd": 80.0, "patron": "BL"}})
    gestionar_pa(SimpleNamespace(modo="demo"), mt, SimpleNamespace(enviar=lambda *_: None), est, ahora)
    assert mt.movidos == [] and mt.cerradas == []
