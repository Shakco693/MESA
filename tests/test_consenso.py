from types import SimpleNamespace

from mesa import consenso
from mesa.runner import consenso_activo
from mesa.strategy import Graficos, Radar


def R(t=1, ext=0.5):
    return Radar(precio=100.0, atr=2.0, tend_h1=t, tend_h4=t, tend_d1=t, ext_atr=ext)


def G(e=1, rup=1, exp=True):
    return Graficos(110, 90, rup, 105, 95, exp, e, 95, 105)


def test_pesos_suman_100():
    assert sum(v.puntos for v in consenso.votos(R(), G(), 0.0, 50, 0.0)) == 100


def test_consenso_claro_compra_con_sl_tp_rr2():
    p = consenso.proponer(R(1), G(1, 1), consenso.votos(R(1), G(1, 1), None, None, None), None)
    assert p.accion == "COMPRA" and p.sl == 97.0 and p.tp == 106.0 and p.confianza == 80
    assert any("Radar" in m for m in p.motivos) and any("Gráficos" in m for m in p.motivos)


def test_consenso_venta():
    assert consenso.proponer(R(-1), G(-1, -1), consenso.votos(R(-1), G(-1, -1), -0.5, None, None), None).accion == "VENTA"


def test_sin_consenso_explica_lo_que_falta():
    p = consenso.proponer(R(0), G(1, 0, False), consenso.votos(R(0), G(1, 0, False), None, None, None), None)
    assert p.accion == "ESPERAR" and "faltan" in p.motivos[0]


def test_no_persigue_y_espera_entre_entradas():
    vs = consenso.votos(R(1), G(1, 1), None, None, None)
    assert consenso.proponer(R(1, ext=3.0), G(1, 1), vs, None).accion == "ESPERAR"
    assert consenso.proponer(R(1), G(1, 1), vs, 1.0).accion == "ESPERAR"
    assert consenso.proponer(R(1), G(1, 1), vs, 5.0).accion == "COMPRA"


def test_la_espera_entre_entradas_es_configurable():
    """ESPERA_CONSENSO_HORAS: 0 = sin espera (por defecto en demo); sin argumento, la de siempre (4 h)."""
    vs = consenso.votos(R(1), G(1, 1), None, None, None)
    assert consenso.proponer(R(1), G(1, 1), vs, 1.0, espera_h=0).accion == "COMPRA"
    assert consenso.proponer(R(1), G(1, 1), vs, 1.0, espera_h=4).accion == "ESPERAR"
    assert consenso.proponer(R(1), G(1, 1), vs, 1.0).accion == "ESPERAR"


def test_consenso_solo_en_demo(monkeypatch):
    monkeypatch.setattr("mesa.runner.consenso_despliegue", lambda: {"estado": "EXPERIMENTAL"})
    assert consenso_activo(SimpleNamespace(consenso=True, modo="demo"))
    assert not consenso_activo(SimpleNamespace(consenso=True, modo="real"))
    assert not consenso_activo(SimpleNamespace(consenso=False, modo="demo"))
    monkeypatch.setattr("mesa.runner.consenso_despliegue", lambda: {"estado": "SOLO_ANALIZA"})
    assert not consenso_activo(SimpleNamespace(consenso=True, modo="demo"))


def test_umbral_del_consenso_no_es_menor_que_la_confianza_minima_del_jefe():
    """Si fuera menor, el panel mostraría consensos que el Jefe nunca puede ejecutar (bug del 6-dic: 65 vs 70)."""
    from mesa.config import Settings
    assert consenso.UMBRAL >= Settings().min_confianza
