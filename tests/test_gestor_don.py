"""El gestor de DON: trailing y salida por tiempo, EJECUTADOS.

Por qué hacía falta esto. Al 14-dic-2026 `gestionar_don` **no se había ejecutado nunca en
producción**: DON no ha abierto ni una operación desde que pasó a ACTIVA, `don_abiertas` sigue en
None y el log no tiene una sola línea «DON: #». Su única prueba leía el TEXTO de la función con
`inspect.getsource`. Es el patrón que este proyecto ya tiene anotado tres veces: una prueba que
replica la lógica en vez de ejecutarla pasa en verde mientras el código revienta.

El día que DON abra, este gestor es lo único que protege la posición. Estas pruebas lo ejecutan.

Lo que vigilan:

1. **Cuándo se mueve el stop de verdad.** Con SL 1,5 ATR y trailing 6 ATR el stop NO se mueve hasta
   que la operación llega a **+3,00 R**. No es un fallo: es la consecuencia aritmética de la
   geometría desplegada, y explica la observación repetida del usuario de que una operación llega a
   positivo y acaba en el stop. Si alguien cambia `trail_atr` o `sl_atr`, esta prueba lo dice.
2. **Que el stop nunca afloje.**
3. **Que cada posición use el canal de SU instrumento**, ejecutándolo con dos símbolos a la vez.
4. **La salida por tiempo** a `max_velas`.
5. **Que no toque posiciones de otras familias ni de otros sistemas.**
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from mesa import estrategia_don as don
from mesa.runner import gestionar_don


class _MT5Falso:
    """Doble de MT5 con la MISMA distinción que el real, que es donde estaba el bug:

    `posiciones_propias()` filtra por el instrumento del ciclo; `posiciones_propias_todas()` no.
    Un doble que no reprodujera esa diferencia no habría encontrado nada."""

    def __init__(self, posiciones, symbol="BTCUSD", magic=7700000, registro=None):
        self.symbol, self.magic = symbol, magic
        self._todas = posiciones
        self.mt5 = SimpleNamespace(POSITION_TYPE_BUY=0)
        reg = registro if registro is not None else {"cerradas": [], "movidos": []}
        self._reg = reg

    @property
    def cerradas(self):
        return self._reg["cerradas"]

    @property
    def movidos(self):
        return self._reg["movidos"]

    def posiciones_propias(self):
        return [p for p in self._todas if p.symbol == self.symbol and p.magic == self.magic]

    def posiciones_propias_todas(self):
        return [p for p in self._todas if p.magic == self.magic]

    def para(self, sym):
        return _MT5Falso(self._todas, sym, self.magic, self._reg)

    def cerrar(self, x):
        self.cerradas.append(x.ticket)

    def modificar_sl(self, x, nuevo):
        self.movidos.append((x.ticket, round(nuevo, 6)))
        x.sl = nuevo


class _Estado(dict):
    @property
    def d(self):
        return self


def _pos(ticket, symbol, entrada, sl, actual, magic=7700000, comment="mesa_don"):
    return SimpleNamespace(ticket=ticket, symbol=symbol, type=0, comment=comment, magic=magic,
                           price_open=entrada, sl=sl, price_current=actual)


def _abiertas(ticket, entrada, atr, t, pico=None):
    return {str(ticket): {"entrada": entrada, "atr": atr, "pico": pico or entrada, "t": t.isoformat()}}


AHORA = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
S = SimpleNamespace(modo="demo")


# ------------------------------------------------------------------ 1 · el umbral real del trailing
@pytest.mark.parametrize("sym", ["BTCUSD", "GOLD", "US100Cash", "ETHUSD"])
def test_el_stop_no_se_mueve_antes_de_3R(sym):
    """La geometría desplegada protege a partir de +3,00 R exactos, ni antes ni después.

    stop_trailing = pico − trail·ATR supera al inicial (entrada − sl·ATR) solo cuando
    pico − entrada > (trail − sl)·ATR = 4,5 ATR = 3,00 R. Es LA respuesta a «llega a positivo y
    acaba en el stop»: por debajo de +3 R no hay nada que proteja."""
    p = don.params_desplegados(sym)
    entrada, atr = 100.0, 2.0
    r_px = p.sl_atr * atr
    umbral = (p.trail_atr - p.sl_atr) / p.sl_atr          # en R
    assert umbral == pytest.approx(3.0), f"{sym}: el trailing arranca a +{umbral:.2f} R, no a +3"

    inicial = entrada - r_px
    # justo por debajo del umbral: el stop sigue en el inicial
    assert don.trailing(entrada, atr, entrada + (umbral - 0.01) * r_px, p) == pytest.approx(inicial)
    # justo por encima: ya se mueve
    assert don.trailing(entrada, atr, entrada + (umbral + 0.5) * r_px, p) > inicial


def test_el_gestor_no_mueve_nada_a_mas_2R():
    """Ejecutado de verdad: una posición en +2 R no recibe ninguna modificación de stop."""
    atr, entrada = 2.0, 100.0
    r_px = 1.5 * atr
    x = _pos(1, "BTCUSD", entrada, entrada - r_px, entrada + 2 * r_px)
    mt = _MT5Falso([x])
    est = _Estado(don_abiertas=_abiertas(1, entrada, atr, AHORA - timedelta(hours=1)))
    gestionar_don(S, mt, est, AHORA)
    assert mt.movidos == [], "movió el stop por debajo de +3 R: la geometría ya no es la medida"


def test_el_gestor_si_mueve_a_mas_4R():
    atr, entrada = 2.0, 100.0
    r_px = 1.5 * atr
    x = _pos(2, "BTCUSD", entrada, entrada - r_px, entrada + 4 * r_px)
    mt = _MT5Falso([x])
    est = _Estado(don_abiertas=_abiertas(2, entrada, atr, AHORA - timedelta(hours=1)))
    gestionar_don(S, mt, est, AHORA)
    assert len(mt.movidos) == 1
    _, nuevo = mt.movidos[0]
    assert nuevo == pytest.approx(entrada + 4 * r_px - 6.0 * atr)


# ------------------------------------------------------------------ 2 · nunca afloja
def test_el_stop_nunca_retrocede_aunque_el_precio_baje():
    """El pico se guarda en el estado: si el precio cae, el stop se queda donde estaba."""
    atr, entrada = 2.0, 100.0
    r_px = 1.5 * atr
    x = _pos(3, "BTCUSD", entrada, entrada - r_px, entrada + 5 * r_px)
    mt = _MT5Falso([x])
    est = _Estado(don_abiertas=_abiertas(3, entrada, atr, AHORA - timedelta(hours=1)))
    gestionar_don(S, mt, est, AHORA)
    subido = x.sl
    assert subido > entrada - r_px
    x.price_current = entrada + 3.2 * r_px        # el precio retrocede
    mt.movidos.clear()
    gestionar_don(S, mt, est, AHORA)
    assert mt.movidos == [], "bajó el stop al caer el precio"
    assert x.sl == subido
    assert est["don_abiertas"]["3"]["pico"] == pytest.approx(entrada + 5 * r_px)


# ------------------------------------------------------------------ 3 · el canal de cada instrumento
def test_cada_posicion_usa_los_params_de_su_instrumento():
    """Ejecutado con dos símbolos cuyo canal difiere (BTCUSD 200 · US100Cash 150).

    La prueba anterior comprobaba esto leyendo el texto de la función. Aquí se ejecuta: si alguien
    sacara `params_desplegados` fuera del bucle, las dos posiciones compartirían parámetros."""
    assert don.params_desplegados("BTCUSD").donchian_n != don.params_desplegados("US100Cash").donchian_n
    atr, entrada = 2.0, 100.0
    r_px = 1.5 * atr
    a = _pos(10, "BTCUSD", entrada, entrada - r_px, entrada + 5 * r_px)
    b = _pos(11, "US100Cash", entrada, entrada - r_px, entrada + 5 * r_px)
    mt = _MT5Falso([a, b])
    est = _Estado(don_abiertas={**_abiertas(10, entrada, atr, AHORA - timedelta(hours=1)),
                                **_abiertas(11, entrada, atr, AHORA - timedelta(hours=1))})
    for sym in ("BTCUSD", "US100Cash"):
        gestionar_don(S, mt.para(sym), est, AHORA)
    assert sorted(t for t, _ in mt.movidos) == [10, 11], "alguna posición se quedó sin gestionar"


# ------------------------------------------------------------------ 4 · salida por tiempo
def test_cierra_al_cumplir_max_velas():
    p = don.params_desplegados("BTCUSD")
    atr, entrada = 2.0, 100.0
    x = _pos(4, "BTCUSD", entrada, entrada - 1.5 * atr, entrada + 0.5 * atr)
    mt = _MT5Falso([x])
    viejo = AHORA - timedelta(hours=p.max_velas + 1)
    est = _Estado(don_abiertas=_abiertas(4, entrada, atr, viejo))
    gestionar_don(S, mt, est, AHORA)
    assert mt.cerradas == [4]


def test_no_cierra_antes_de_tiempo():
    p = don.params_desplegados("BTCUSD")
    atr, entrada = 2.0, 100.0
    x = _pos(5, "BTCUSD", entrada, entrada - 1.5 * atr, entrada + 0.5 * atr)
    mt = _MT5Falso([x])
    est = _Estado(don_abiertas=_abiertas(5, entrada, atr, AHORA - timedelta(hours=p.max_velas - 1)))
    gestionar_don(S, mt, est, AHORA)
    assert mt.cerradas == []


# ------------------------------------------------------------------ 5 · no toca lo ajeno
@pytest.mark.parametrize("comment,magic", [("mesa_consenso", 7700000), ("mesa_dia", 7700000),
                                           ("mesa_don", 7700100), ("midas DON 7700100", 7700100)])
def test_no_toca_posiciones_de_otros(comment, magic):
    """Ni de otras familias de la Mesa ni de otros sistemas. En esta cuenta operan 94 magics."""
    atr, entrada = 2.0, 100.0
    x = _pos(9, "BTCUSD", entrada, entrada - 1.5 * atr, entrada + 5 * 1.5 * atr,
             magic=magic, comment=comment)
    mt = _MT5Falso([x])
    est = _Estado(don_abiertas=_abiertas(9, entrada, atr, AHORA - timedelta(hours=1)))
    gestionar_don(S, mt, est, AHORA)
    assert mt.movidos == [] and mt.cerradas == []


def test_limpia_las_que_ya_no_existen():
    """Si la posición desapareció (stop, cierre manual, otro sistema), sale del estado."""
    mt = _MT5Falso([])
    est = _Estado(don_abiertas=_abiertas(7, 100.0, 2.0, AHORA))
    gestionar_don(S, mt, est, AHORA)
    assert est["don_abiertas"] == {}


# ------------------------------------------------------------------ 6 · el comment lo escribe el broker
#
# Hallazgo de la auditoría del 15-dic-2026. `gestionar_don` decidía qué posiciones eran suyas con
# `comment.startswith("mesa_don")`. El comment es un campo que CONTROLA EL BRÓKER: MT5 lo trunca a 30
# caracteres al enviar la orden y el servidor puede reescribirlo (cierres parciales, rollover, un
# "[sl 12345]" al tocar el stop). Si eso pasaba, la posición salía de `vivas`, el bucle final la
# borraba de `don_abiertas` y se quedaba SIN TRAILING Y SIN SALIDA POR TIEMPO para siempre.
#
# Es el mismo fallo del 14-dic —borrar del estado global lo que no se ve— por otra vía: entonces la
# vista acotada era por instrumento, ahora por comment. Las once pruebas anteriores pasaban todas con
# comment="mesa_don", así que ninguna lo tocaba.
#
# La fuente de verdad es `don_abiertas`: lo escribimos NOSOTROS con el ticket que devuelve MT5 al abrir.

@pytest.mark.parametrize("comment", ["", "[sl 3808.82]", "mesa_do", "cancelled", None])
def test_sigue_gestionando_aunque_el_broker_pise_el_comment(comment):
    """Una posición registrada en don_abiertas se gestiona aunque su comment ya no diga mesa_don."""
    atr, entrada = 2.0, 100.0
    r_px = 1.5 * atr
    x = _pos(11, "BTCUSD", entrada, entrada - r_px, entrada + 4 * r_px, comment=comment)
    mt = _MT5Falso([x])
    est = _Estado(don_abiertas=_abiertas(11, entrada, atr, AHORA - timedelta(hours=1)))
    gestionar_don(S, mt, est, AHORA)
    assert len(mt.movidos) == 1, f"comment {comment!r}: la posición perdió el trailing"
    assert str(11) in est["don_abiertas"], f"comment {comment!r}: se borró del estado estando VIVA"


@pytest.mark.parametrize("comment", ["", "[sl 3808.82]", None])
def test_no_la_borra_del_estado_si_el_broker_pisa_el_comment(comment):
    """Lo más caro del fallo no era saltarse un trailing: era BORRARLA, que es irreversible."""
    atr, entrada = 2.0, 100.0
    x = _pos(12, "BTCUSD", entrada, entrada - 1.5 * atr, entrada, comment=comment)
    mt = _MT5Falso([x])
    est = _Estado(don_abiertas=_abiertas(12, entrada, atr, AHORA - timedelta(hours=1)))
    gestionar_don(S, mt, est, AHORA)
    assert est["don_abiertas"].get("12"), "la posición viva desapareció del estado: ya no vuelve"


def test_la_salida_por_tiempo_tambien_sobrevive_al_comment():
    """Si el comment decidía, una posición vieja con el comment pisado no se cerraba NUNCA."""
    atr, entrada = 2.0, 100.0
    p = don.params_desplegados("BTCUSD")
    x = _pos(13, "BTCUSD", entrada, entrada - 1.5 * atr, entrada, comment="[sl 99.1]")
    mt = _MT5Falso([x])
    est = _Estado(don_abiertas=_abiertas(13, entrada, atr,
                                         AHORA - timedelta(hours=p.max_velas + 1)))
    gestionar_don(S, mt, est, AHORA)
    assert mt.cerradas == [13], "no cerró por tiempo: el comment la hacía invisible"
