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


def test_consenso_claro_compra_con_su_geometria():
    """Geometría corregida el 10-dic (ADR-0015): SL 2,5 ATR y TP 4,5 ATR, R:R 1,80.

    Antes era 1,5/3,0 (R:R 2,00). El stop de 1,5 ATR estaba dentro del ruido: sobre 10 años costaba
    −237,5 R en Oro y −742,0 en Nasdaq, frente a −82,9 y −253,5 con la nueva."""
    p = consenso.proponer(R(1), G(1, 1), consenso.votos(R(1), G(1, 1), None, None, None), None)
    assert p.accion == "COMPRA" and p.confianza == 80
    assert p.sl == 100.0 - consenso.SL_ATR * 2.0        # ATR = 2 en el Radar de prueba
    assert p.tp == 100.0 + consenso.TP_ATR * 2.0
    assert p.rr == consenso.TP_ATR / consenso.SL_ATR == 1.8
    assert any("Radar" in m for m in p.motivos) and any("Gráficos" in m for m in p.motivos)


def test_el_rr_sobrevive_al_filtro_del_esceptico():
    """3,0/4,5 era la mejor del barrido pero su R:R teórico es 1,50 y el Escéptico exige >= 1,50 ya
    DESCONTADO el spread: se vetaría siempre y el consenso dejaría de operar. Esta prueba impide que
    alguien la ponga sin darse cuenta."""
    from mesa.config import load_settings
    rr = consenso.TP_ATR / consenso.SL_ATR
    assert rr > load_settings().min_rr, f"R:R {rr} no deja margen sobre min_rr: se vetaría siempre"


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


def test_el_tope_de_persecucion_es_2_5_para_todos():
    """Estuvo en 3,0 unas horas del 7-dic-2026. La autopsia de ese día mostró que dos entradas a −2,6 ATR
    —imposibles con 2,5— perdieron 118,48 USD, y que el fallo de fondo era entrar con el movimiento ya hecho.
    Volvió a 2,5. BTCUSD lo tenía así todo el tiempo porque está congelado."""
    assert consenso.max_persecucion() == 2.5
    for sym in ("GOLD", "US100Cash", "EURUSD", "BTCUSD"):
        assert consenso.max_persecucion(sym) == 2.5


def test_el_precio_estirado_se_veta_en_todos():
    vs = consenso.votos(R(1), G(1, 1), None, None, None)
    for sym in ("GOLD", "EURUSD", "US100Cash", "BTCUSD"):
        p = consenso.proponer(R(1, ext=2.8), G(1, 1), vs, 5.0, sym=sym)
        assert p.accion == "ESPERAR" and "no se persigue (máx 2.5)" in " ".join(p.motivos)
    # justo por debajo del tope sí entra
    assert consenso.proponer(R(1, ext=2.4), G(1, 1), vs, 5.0, sym="GOLD").accion == "COMPRA"


def test_el_veto_de_persecucion_dice_su_tope():
    vs = consenso.votos(R(1), G(1, 1), None, None, None)
    p = consenso.proponer(R(1, ext=4.0), G(1, 1), vs, 5.0, sym="GOLD")
    assert p.accion == "ESPERAR" and "no se persigue (máx 2.5)" in " ".join(p.motivos)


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
