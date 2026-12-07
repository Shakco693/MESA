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
    assert consenso.proponer(R(1, ext=3.5), G(1, 1), vs, None).accion == "ESPERAR"
    assert consenso.proponer(R(1), G(1, 1), vs, 1.0).accion == "ESPERAR"
    assert consenso.proponer(R(1), G(1, 1), vs, 5.0).accion == "COMPRA"


def test_el_tope_de_persecucion_es_3_salvo_en_bitcoin():
    """A 2,5 el filtro tiraba el 76-86 % de las señales que ya habían pasado el umbral: era el freno
    dominante. A 3,0 se duplican. BTCUSD se queda en 2,5 porque está congelado (2026-12-07)."""
    assert consenso.max_persecucion() == 3.0
    assert consenso.max_persecucion("GOLD") == consenso.max_persecucion("US100Cash") == 3.0
    assert consenso.max_persecucion("EURUSD") == 3.0
    assert consenso.max_persecucion("BTCUSD") == 2.5


def test_bitcoin_sigue_vetando_donde_los_demas_ya_entran():
    """Mismo precio estirado (2,8 ATR de la EMA50): Oro entra, Bitcoin no. El congelado es real."""
    vs = consenso.votos(R(1), G(1, 1), None, None, None)
    estirado = R(1, ext=2.8)
    assert consenso.proponer(estirado, G(1, 1), vs, 5.0, sym="GOLD").accion == "COMPRA"
    assert consenso.proponer(estirado, G(1, 1), vs, 5.0, sym="EURUSD").accion == "COMPRA"
    assert consenso.proponer(estirado, G(1, 1), vs, 5.0, sym="US100Cash").accion == "COMPRA"
    p = consenso.proponer(estirado, G(1, 1), vs, 5.0, sym="BTCUSD")
    assert p.accion == "ESPERAR" and "no se persigue (máx 2.5)" in " ".join(p.motivos)


def test_el_veto_de_persecucion_dice_su_tope():
    vs = consenso.votos(R(1), G(1, 1), None, None, None)
    p = consenso.proponer(R(1, ext=4.0), G(1, 1), vs, 5.0, sym="GOLD")
    assert p.accion == "ESPERAR" and "no se persigue (máx 3)" in " ".join(p.motivos)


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
