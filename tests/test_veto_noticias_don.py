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
from mesa.boss import decidir
from mesa.news import InformeNoticias
from mesa.runner import (FAMILIAS_SIN_VETO_DE_NOTICIAS, FAMILIAS_SIN_VETO_DE_TENDENCIA,
                         aplica_veto_noticia, veta_noticia, veta_tendencia)
from mesa.sentiment import InformeSentimiento
from mesa.strategy import Propuesta, Radar, esceptico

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


def _radar_del_17_dic():
    """El radar que tenía US100Cash el 17-dic a las 16:00, copiado de data/decisiones.csv:
    tend_h1 0, tend_h4 0, tend_d1 -1. Es el -1 de D1 el que disparaba el veto."""
    return Radar(precio=27075.92, atr=116.61, tend_h1=0, tend_h4=0, tend_d1=-1, ext_atr=0.0,
                 atr_h4=0.0, ema_h4=0.0, cruce_h4=0, pullback_h1=0, reg_h1=0, reg_h4=0, reg_d1=0)


# --------------------------------------------------------- el veto de TENDENCIA (ADR-0023)
#
# DON lo llevaba puesto porque el ADR-0019 lo midió inocuo. Esa medición replicaba
# `strategy._tendencia` en vez de llamarla y no era fiel: el veto real tumba el 6,0 % de las señales
# y cuesta 64,9 R de cartera, no el 1,2 % y 0,0 R que se creía. Se retiró el 17-dic-2026 por decisión
# del usuario, después de que matara la segunda señal de DON en vivo (US100Cash, R:R 7,85).


@pytest.mark.parametrize("origen", ["DON", "F2", consenso.FAMILIA])
def test_no_les_aplica_el_veto_de_tendencia(origen):
    """F2 y el consenso nunca lo llevaron —su lógica ya mira la tendencia—; DON sale el 17-dic."""
    assert veta_tendencia(origen) is False


@pytest.mark.parametrize("origen", ["PA", "LH", "DIA"])
def test_las_demas_familias_siguen_con_el_veto_de_tendencia(origen):
    assert veta_tendencia(origen) is True


def test_origen_desconocido_tambien_lleva_el_veto_de_tendencia():
    """Igual que con el de noticias: ante una familia que no reconocemos, el fallo seguro es vetar."""
    assert veta_tendencia("") is True
    assert veta_tendencia("don") is True            # sensible a mayúsculas, como `_ciclo` lo escribe


def test_la_exencion_de_tendencia_es_de_tres_familias():
    assert set(FAMILIAS_SIN_VETO_DE_TENDENCIA) == {"F2", "DON", consenso.FAMILIA, "AGIL", "MOM_H1", "ORB_LON_GOLD", "SQUEEZE_H1"}


def test_la_senal_de_us100_del_17_dic_hoy_pasaria():
    """La operación concreta que el veto mató: ruptura de 150 velas en US100Cash con tend_d1 = -1.

    Se monta el radar con la tendencia diaria bajista que tenía aquel día y se comprueba que, con los
    dos vetos ya retirados de DON, la propuesta sobrevive."""
    r = _radar_del_17_dic()
    p = Propuesta("COMPRA", 27075.92, 26901.00, 28475.29, 80, 7.85, [], [], r, None)
    out = esceptico(p, spread_usd=2.9, max_spread=80.0, min_rr=1.5,
                    noticia_alto_impacto=veta_noticia("DON", True),
                    veto_tendencia=veta_tendencia("DON"))
    assert out.accion == "COMPRA" and out.vetos == []


def test_a_otra_familia_esa_misma_senal_si_la_tumbaria():
    """La retirada es de DON, no del filtro. Si esto se pusiera verde para PA, se habría apagado el
    veto para todo el mundo sin querer."""
    r = _radar_del_17_dic()
    p = Propuesta("COMPRA", 27075.92, 26901.00, 28475.29, 80, 7.85, [], [], r, None)
    out = esceptico(p, spread_usd=2.9, max_spread=80.0, min_rr=1.5,
                    noticia_alto_impacto=veta_noticia("PA", False),
                    veto_tendencia=veta_tendencia("PA"))
    assert out.accion == "ESPERAR" and any("tendencia" in v for v in out.vetos)


# --------------------------------------------------------- la SEGUNDA pasada del Escéptico (ADR-0024)
#
# El Escéptico corre DOS veces por ciclo: en `runner._ciclo` y otra vez dentro de `boss.decidir`.
# El 17-dic-2026 los dos vetos se retiraron de DON tocando solo la primera. La señal de US100Cash de
# las 12:00 llegó viva al Jefe y esta segunda pasada la mató con los dos vetos que ya no le tocaban.
#
# Por qué no se vio antes: la segunda pasada SOLO se ejecuta si hay noticia de alto impacto. Las dos
# señales anteriores de ese mismo día pasaron por aquí sin disparar la rama, así que el fallo quedó
# escondido hasta que coincidieron una ruptura y un dato macro.
#
# Estas pruebas ejecutan `decidir`, no `esceptico`: el fallo estaba en quién le pasa qué a quién, y
# eso solo se ve llamando al de arriba.


class _Ajustes:
    """Lo mínimo que `decidir` le pide a los settings. Sin LLM: aquí se mide al Escéptico."""
    max_spread_usd = 80.0
    min_rr = 1.5
    llm_on = False
    min_confianza = 35
    umbral_consenso = {}


def _propuesta_don():
    """La señal real de US100Cash del 17-dic a las 12:00, con su tendencia diaria bajista."""
    return Propuesta("COMPRA", 27270.0, 27090.0, 28710.0, 80, 7.85, [], [], _radar_del_17_dic(), None)


def _decidir_don(alto_impacto: bool):
    return decidir(_propuesta_don(), InformeNoticias(alto_impacto=alto_impacto, simbolo="US100Cash"),
                   InformeSentimiento(simbolo="US100Cash", indicadores=[]), 2.9, _Ajustes(),
                   max_spread=80.0, simbolo="US100Cash",
                   veto_noticia=aplica_veto_noticia("DON"), veto_tendencia=veta_tendencia("DON"))


def test_el_jefe_no_revuelve_a_vetar_a_don_con_noticia():
    """ESTA es la prueba que faltaba el 17-dic. Con noticia de alto impacto, la segunda pasada se
    ejecuta: si no recibe la política de DON, resucita los dos vetos."""
    d = _decidir_don(alto_impacto=True)
    assert d.accion == "COMPRA", f"el Jefe volvió a vetar a DON: {d.vetos}"
    assert d.vetos == []


def test_sin_noticia_tampoco(alto=False):
    d = _decidir_don(alto_impacto=False)
    assert d.accion == "COMPRA" and d.vetos == []


def test_a_otra_familia_el_jefe_si_la_tumba():
    """El control: para PA la segunda pasada sigue vetando. Si esto se pusiera verde, la exención se
    habría convertido en un apagado general del filtro."""
    d = decidir(_propuesta_don(), InformeNoticias(alto_impacto=True, simbolo="US100Cash"),
                InformeSentimiento(simbolo="US100Cash", indicadores=[]), 2.9, _Ajustes(),
                max_spread=80.0, simbolo="US100Cash",
                veto_noticia=aplica_veto_noticia("PA"), veto_tendencia=veta_tendencia("PA"))
    assert d.accion == "ESPERAR" and d.vetos


def test_por_defecto_decidir_sigue_vetando():
    """Quien llame a `decidir` sin decir de qué familia viene se comporta como siempre. Añadir un
    parámetro no puede aflojar el filtro para los llamadores que no se enteraron."""
    d = decidir(_propuesta_don(), InformeNoticias(alto_impacto=True, simbolo="US100Cash"),
                InformeSentimiento(simbolo="US100Cash", indicadores=[]), 2.9, _Ajustes(),
                max_spread=80.0, simbolo="US100Cash")
    assert d.accion == "ESPERAR" and d.vetos
