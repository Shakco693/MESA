"""El sentimiento no se cuenta dos veces (9-dic-2026).

El panel mostraba señal de VENTA en Ethereum y no la abría:

    CONSENSO EXPERIMENTAL 35 a favor / 10 en contra
    ...
    descartada — confianza 25 < 35

El consenso proponía con `confianza = favor = 35`. El Jefe le aplicaba `ajuste_confianza`, que resta
10 cuando el F&G ≤ 20 va contra una venta (F&G estaba en 5, miedo extremo), y la dejaba en 25. El
portero exige el umbral del instrumento, 35. Resultado: bloqueada.

Lo grave es que **ese mismo F&G ya había votado** dentro del consenso: los «10 en contra» eran justo
el voto del agente Sentimiento. El dato se descontaba dos veces, y de forma asimétrica — en el
consenso puede sumar o restar, en el Jefe solo resta.

Consecuencia estructural: con el descuento aplicado, **una propuesta que empata con su umbral está
condenada de antemano**. Y como `min_confianza_de` usa justamente el umbral del instrumento, eso
afecta a todas las señales que pasan raspando, que son la mayoría cuando el umbral está bajo.
"""
import pytest

from mesa.boss import decidir
from mesa.news import InformeNoticias
from mesa.sentiment import InformeSentimiento, ajuste_confianza
from mesa.strategy import Propuesta


def _n():
    return InformeNoticias(titulares=[], alto_impacto=False, motivo_impacto="", sesgo=0.0,
                           recientes=0, resumen="", simbolo="ETHUSD")


def _s(fng=5, funding=0.0):
    return InformeSentimiento(fng=fng, fng_texto="Extreme Fear", funding=funding, funding_fuente="Binance",
                              resumen="miedo extremo", simbolo="ETHUSD", voto=1,
                              voto_razon="miedo extremo", indicadores=[], extremo=True)


def _venta(conf=35):
    return Propuesta("VENTA", 1470.0, 1500.0, 1420.0, confianza=conf, rr=1.7, motivos=["CONSENSO"])


def test_el_descuento_existe_y_resta_diez():
    """Primero, que el mecanismo es el que se cree: F&G 5 contra una venta resta 10."""
    pen, mot = ajuste_confianza(-1, 5, 0.0)
    assert pen == -10 and "miedo extremo" in mot[0]


def test_sin_la_correccion_la_senal_del_consenso_moria():
    """Reproduce el caso del 9-dic: 35 de confianza menos 10 = 25, por debajo de su propio umbral."""
    d = decidir(_venta(35), _n(), _s(), spread_usd=3.0, simbolo="ETHUSD")
    assert d.confianza_det == 25
    assert d.confianza_det < 35, "con el descuento no llega a su umbral"


def test_con_la_correccion_la_senal_del_consenso_sobrevive():
    d = decidir(_venta(35), _n(), _s(), spread_usd=3.0, simbolo="ETHUSD", sentimiento_ya_votado=True)
    assert d.confianza_det == 35
    assert any("no se descuenta dos veces" in m for m in d.motivo.split("; "))


def test_fuera_del_consenso_el_descuento_sigue_aplicandose():
    """PA, F2, DON y la estrategia legado NO tienen al Sentimiento votando, así que ahí el descuento
    es información nueva y debe seguir restando."""
    d = decidir(_venta(80), _n(), _s(), spread_usd=3.0, simbolo="ETHUSD", sentimiento_ya_votado=False)
    assert d.confianza_det == 70


@pytest.mark.parametrize("conf", [35, 45, 55])
def test_una_propuesta_que_empata_con_su_umbral_ya_no_esta_condenada(conf):
    """Con `min_confianza_de` = umbral del instrumento, cualquier descuento condenaba a las señales
    que pasan raspando — que son la mayoría cuando el umbral está bajo."""
    d = decidir(_venta(conf), _n(), _s(), spread_usd=3.0, simbolo="ETHUSD", sentimiento_ya_votado=True)
    assert d.confianza_det >= conf


def test_el_runner_marca_el_origen_consenso():
    import inspect
    from mesa import runner
    f = inspect.getsource(runner.ciclo)
    assert "sentimiento_ya_votado=(origen == consenso.FAMILIA)" in f
