"""El veto de noticias ya no se aplica a DON — y sigue aplicándose a todo lo demás.

Decisión del 17-dic-2026 (ADR-0019). Contexto: DON se validó sobre 24 años SIN ningún veto. En vivo
`_ciclo` le añadía tres filtros que nunca entraron en ninguna medición, y uno de ellos —el de
noticias, grado S— mató la única señal que DON ha producido: la ruptura de GOLD del 9-dic-2026, con
R:R 7,85 y 0,3 minutos de edad.

Por qué este fichero existe: la decisión vivía en una expresión suelta dentro de `_ciclo`
(`noticia_alto_impacto=inf_n.alto_impacto`), a 380 líneas de profundidad y sin una sola prueba que la
tocara. Cambiarla ahí habría sido cambiar código no cubierto. Se extrajo a `veta_noticia` para poder
medirla; estas pruebas son la red.
"""
import pytest

from mesa import consenso
from mesa.runner import FAMILIAS_SIN_VETO_DE_NOTICIAS, veta_noticia
from mesa.strategy import Propuesta, esceptico

# Las familias tal y como `_ciclo` escribe `origen`. Si alguna cambia de nombre, esta prueba lo caza
# antes de que el veto deje de aplicarse a quien debe por un simple error de cadena.
FAMILIAS = ("DON", "PA", "F2", "LH", "DIA", consenso.FAMILIA)


def test_don_no_lo_veta_la_noticia():
    assert veta_noticia("DON", True) is False


@pytest.mark.parametrize("origen", [f for f in FAMILIAS if f != "DON"])
def test_las_demas_familias_siguen_vetadas(origen):
    """Esto es una exención para DON, no un apagado del filtro."""
    assert veta_noticia(origen, True) is True


@pytest.mark.parametrize("origen", FAMILIAS)
def test_sin_noticia_no_veta_nadie(origen):
    assert veta_noticia(origen, False) is False


def test_la_exencion_es_solo_de_don():
    """Si alguien añade familias a la tupla, que sea a propósito y no de rebote."""
    assert FAMILIAS_SIN_VETO_DE_NOTICIAS == ("DON",)


def test_origen_desconocido_se_veta():
    """Ante una familia que no reconocemos, el filtro se aplica. El fallo seguro es vetar."""
    assert veta_noticia("", True) is True
    assert veta_noticia("don", True) is True        # sensible a mayúsculas, como `_ciclo` lo escribe


# --------------------------------------------------------- los otros vetos de DON NO se tocan
def _prop():
    return Propuesta("COMPRA", 3849.88, 3808.82, 4178.38, 80, 8.0, [], [], None, None)


def test_don_sigue_vetado_por_spread():
    p = esceptico(_prop(), spread_usd=500.0, max_spread=80.0,
                  noticia_alto_impacto=veta_noticia("DON", True))
    assert p.accion == "ESPERAR" and any("spread" in v for v in p.vetos)


def test_don_sigue_vetado_por_rr_insuficiente():
    p = esceptico(_prop(), spread_usd=1.0, max_spread=80.0, min_rr=99.0,
                  noticia_alto_impacto=veta_noticia("DON", True))
    assert p.accion == "ESPERAR" and any("R:R" in v for v in p.vetos)


def test_la_senal_de_oro_del_9_dic_hoy_pasaria():
    """La operación concreta que el veto mató. Mismos números del registro de aquel día."""
    p = esceptico(_prop(), spread_usd=0.45, max_spread=80.0, min_rr=1.5,
                  noticia_alto_impacto=veta_noticia("DON", True), veto_tendencia=False)
    assert p.accion == "COMPRA" and p.vetos == []
