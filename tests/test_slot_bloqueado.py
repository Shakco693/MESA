"""Una propuesta que NO se puede ejecutar no debe silenciar a las demás familias (9-dic-2026).

El ciclo da prioridad a la estrategia del instrumento: DON, PA, LH y el consenso se saltan el
instrumento con `if prop.accion != "ESPERAR"`. Tiene sentido mientras la propuesta que ocupa el sitio
sea ejecutable.

El 9-dic no lo era. F2 usa un stop «chandelier» de 3 × ATR22 diario —2.644 puntos en US100Cash, 327 en
GOLD— y con un balance de 82.077 el LOTE MÍNIMO del bróker arriesga 264,40 y 327,14 USD, por encima del
tope del usuario (0,25 % = 205,19). La orden no llegaba a enviarse nunca.

Mientras tanto, esa señal muerta bloqueaba al resto. En US100Cash el consenso puntuaba **65 sobre un
umbral de 55** y pasaba media mañana sin disparar.

Arreglo inmediato: F2 pasa a SOLO_ANALIZA en los dos instrumentos donde no puede dimensionar.
"""
import json
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
DEP = RAIZ / "research" / "instrumentos" / "despliegue.json"


def dep():
    return json.loads(DEP.read_text(encoding="utf-8"))


def test_f2_no_opera_donde_no_puede_dimensionar():
    d = dep()
    for sym in ("US100Cash", "GOLD"):
        assert d[sym]["estado"] == "SOLO_ANALIZA", f"F2 sigue ocupando el sitio en {sym}"
        assert "LOTE MINIMO" in d[sym]["corte"]


def test_f2_sigue_donde_si_puede():
    """En BTCUSD el lote mínimo arriesga 110,72 USD, que cabe en el tope de 205,19."""
    assert dep()["BTCUSD"]["estado"] in ("INCUBACION", "ACTIVA")   # 9-dic: el usuario pidio sacar F2 de INCUBACION


def test_el_ciclo_da_prioridad_a_la_estrategia_del_instrumento():
    """La regla existe y es deliberada; lo que no vale es que la ocupe algo inejecutable."""
    import inspect
    from mesa import runner
    assert 'prop.accion != "ESPERAR"' in inspect.getsource(runner._don_en_esceptico)
    assert "otra familia tiene prioridad" in inspect.getsource(runner._don_en_esceptico)


def test_el_lote_cero_se_detecta_antes_de_enviar():
    """Si el lote sale 0 y el respaldo del mínimo tampoco cabe, la orden no se manda."""
    import inspect
    from mesa import runner
    f = inspect.getsource(runner.ciclo)
    assert "el lote mínimo excede el riesgo permitido" in f
    assert 'if vol <= 0 and dep["estado"] in' in f


@pytest.mark.parametrize("sym,riesgo_min", [("US100Cash", 264.40), ("GOLD", 327.14)])
def test_las_cifras_que_motivaron_el_corte(sym, riesgo_min):
    """Si la cuenta creciera lo bastante, estos cortes deberían revisarse: con 0,25 % de tope harían
    falta ~105.800 de balance para US100Cash y ~130.900 para GOLD."""
    assert str(int(riesgo_min)) in dep()[sym]["corte"].replace(",", ".")
    necesario = riesgo_min / 0.0025
    assert necesario > 82_077, "con el balance actual no cabe; por eso se corta"


def test_f2_cede_el_sitio_cuando_no_opera():
    """Poner F2 en SOLO_ANALIZA NO bastaba: el estado solo frena la ejecución, no la propuesta, y la
    propuesta seguía ocupando el sitio. Comprobado en vivo el 9-dic a las 19:39: F2 figuraba ya como
    SOLO_ANALIZA y seguía siendo la estrategia de la fila, con DON y el consenso saltados."""
    import inspect
    from mesa import runner
    f = inspect.getsource(runner.ciclo)
    assert "F2_OPERA" in f and "f2_cede" in f
    assert '_replace(prop, accion="ESPERAR")' in f
    assert "SOLO_ANALIZA" not in runner.F2_OPERA
    assert set(runner.F2_OPERA) >= {"INCUBACION", "ACTIVA"}


def test_la_rama_de_ceder_el_sitio_se_ejecuta_de_verdad():
    """La primera versión usaba `replace` cuando el módulo importa `replace as _replace`: NameError en
    cada ciclo. Las pruebas pasaron porque solo miraban el texto del fuente — la trampa nº 5 de
    PUNTOS-EN-COMUN, cometida mientras se documentaba. Esta EJECUTA la operación."""
    from mesa import runner
    from mesa.strategy import Propuesta
    assert hasattr(runner, "_replace"), "el ciclo usa _replace: tiene que existir"
    p = Propuesta("VENTA", 100.0, 101.0, 98.0, confianza=80)
    neutra = runner._replace(p, accion="ESPERAR")
    assert neutra.accion == "ESPERAR"
    assert (neutra.sl, neutra.tp, neutra.confianza) == (101.0, 98.0, 80)   # no destruye el resto


def test_el_sitio_libre_llega_a_don_y_al_consenso():
    """El orden del ciclo: F2 propone, y si cede, PA/DON/LH/consenso encuentran ESPERAR y pueden actuar."""
    import inspect
    from mesa import runner
    f = inspect.getsource(runner.ciclo)
    assert f.index("f2_cede") < f.index("_don_en_esceptico")
    assert f.index("f2_cede") < f.index("consenso_activo")
