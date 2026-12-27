"""Regla global anti-entrada tardía (mesa/senal.py): una señal se ejecuta joven o no se ejecuta.

El caso que la motivó está al final: EURUSD 2026-12-07, consenso VENTA 75 esperando cupo desde antes de las
00:28 y ejecutado a las 00:31 al cerrarse las dos posiciones de BTCUSD.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from mesa import senal as sn
from mesa.config import Settings
from mesa.journal import Estado

T0 = datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc)


@pytest.fixture
def est(tmp_path):
    return Estado(tmp_path / "estado.json")


@pytest.fixture
def s():
    return Settings()


def venta(sym="EURUSD", origen="CONSENSO", marca="2026-12-07 05:00", atr=0.0010933):
    return sn.Senal(sym, origen, "VENTA", marca, atr)


def compra(**kw):
    v = venta(**kw)
    return sn.Senal(v.sym, v.origen, "COMPRA", v.marca, v.atr)


# ---------------------------------------------------------------- movimiento
def test_movimiento_a_favor_segun_el_lado():
    """«A favor» es el movimiento que la operación predecía: si ya ocurrió, se entra tarde."""
    # VENTA a 100: que el precio baje a 98 es movimiento A FAVOR ya hecho
    assert sn.movimiento_atr(-1, 100.0, 98.0, 4.0) == pytest.approx(+0.5)
    # VENTA a 100 con el precio en 102: fue en contra, la entrada es MEJOR que la de la señal
    assert sn.movimiento_atr(-1, 100.0, 102.0, 4.0) == pytest.approx(-0.5)
    # COMPRA a 100 con el precio en 102: movimiento a favor ya hecho
    assert sn.movimiento_atr(+1, 100.0, 102.0, 4.0) == pytest.approx(+0.5)
    assert sn.movimiento_atr(+1, 100.0, 98.0, 4.0) == pytest.approx(-0.5)
    assert sn.movimiento_atr(-1, 100.0, 98.0, 0.0) == 0.0          # sin ATR no se puede medir: no bloquea


def test_la_senal_recien_nacida_pasa(est, s):
    v = sn.revisar(est, s, venta(), 1.08203, T0, 30)
    assert v.ok and v.nueva and v.edad_min == 0 and v.mov_atr == 0
    assert sn.registro(est, "EURUSD")["firma"] == "CONSENSO|EURUSD|VENTA|2026-12-07 05:00"


def test_guarda_hora_precio_y_atr_al_nacer(est, s):
    sn.revisar(est, s, venta(), 1.08203, T0, 30)
    r = sn.registro(est, "EURUSD")
    assert r["t"] == T0.isoformat() and r["precio"] == 1.08203 and r["atr"] == pytest.approx(0.0010933)


# ---------------------------------------------------------------- edad
def test_la_misma_senal_caduca_al_pasar_la_ventana(est, s):
    """La ventana del consenso es su vela H1 (corregido el 8-dic: antes eran 5 min fijos)."""
    assert sn.revisar(est, s, venta(), 1.08203, T0, 30).ok
    assert sn.revisar(est, s, venta(), 1.08203, T0 + timedelta(minutes=45), 30).ok   # dentro de su vela
    v = sn.revisar(est, s, venta(), 1.08203, T0 + timedelta(minutes=61), 30)
    assert not v.ok and v.motivo.startswith("descartada: tarde (edad 61.0 min / movimiento +0.00 ATR)")
    assert sn.registro(est, "EURUSD")["estado"] == sn.ESTADO_TARDE


def test_dentro_de_la_ventana_sigue_valida(est, s):
    sn.revisar(est, s, venta(), 1.08203, T0, 30)
    assert sn.revisar(est, s, venta(), 1.08203, T0 + timedelta(minutes=4), 30).ok


def test_la_ventana_es_la_vida_de_su_propia_vela(s):
    """Corregido el 8-dic-2026. La intencion estaba escrita desde el principio -«CONSENSO: un ciclo de su
    vela»- pero el codigo ponia 5 min fijos a una senal nacida del cierre de una vela H1 y 60 min a una
    nacida del cierre diario: ejecutables el 8 % y el 4 % de su vela. Ese dia las 177 evaluaciones
    rechazadas lo fueron TODAS por edad y NINGUNA por movimiento (+0,00 ATR de media en consenso), o sea
    se descartaban senales que no perseguian nada. Del tarde protege el MOVIMIENTO; el reloj solo impide
    que una senal sobreviva a la vela que la creo."""
    assert sn.edad_maxima_seg(s, "CONSENSO", 0, 3600) == 3600         # su vela H1
    assert sn.edad_maxima_seg(s, "PA", 0, 5 * 60) == 300              # su vela M5
    assert sn.edad_maxima_seg(s, "F2", 0, 24 * 3600) == 86400         # su vela D1
    # el tope de config nunca puede AMPLIAR mas alla de la vela
    assert sn.edad_maxima_seg(s, "CONSENSO", 0, 900) == 900           # vela de 15 min -> 15 min
    # el consenso nunca por debajo de un ciclo: con CICLO_MIN=60 moriría antes de que el ciclo la mirara
    assert sn.edad_maxima_seg(s, "CONSENSO", 3600) == 3600


def test_pa_muere_al_salir_de_su_vela_m5(est, s):
    pa = sn.Senal("BTCUSD", "PA", "VENTA", "EP|2026-12-07 07:15", 644.0)
    assert sn.revisar(est, s, pa, 47649.95, T0, 30).ok
    assert not sn.revisar(est, s, pa, 47649.95, T0 + timedelta(minutes=5, seconds=1), 30).ok


def test_f2_cuenta_la_edad_desde_el_cierre_diario(est, s):
    """F2 no se mide desde que la vimos: la edad cuenta desde el cierre del día que la creó."""
    cierre = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)
    f2 = sn.Senal("BTCUSD", "F2", "VENTA", "2026-12-06", 3370.4, nace_en=cierre, precio_nace=46400.0,
                  vela_seg=24 * 3600)
    # la vemos por primera vez 30 min después del cierre: todavía sirve
    assert sn.revisar(est, s, f2, 46400.0, cierre + timedelta(minutes=30), 30).ok
    # y 6 h después también: su vela es el DÍA entero, no la primera hora (corregido el 8-dic)
    est2 = Estado(est.path.with_name("otro.json"))
    assert sn.revisar(est2, s, f2, 46400.0, cierre + timedelta(hours=6), 30).ok
    # pasado el día ya no: hace falta un cierre nuevo
    est3 = Estado(est.path.with_name("tres.json"))
    v = sn.revisar(est3, s, f2, 46400.0, cierre + timedelta(hours=25), 30)
    assert not v.ok and v.edad_min == pytest.approx(1500.0)


# ---------------------------------------------------------------- movimiento ya hecho
def test_si_el_movimiento_ya_ocurrio_no_se_entra(est, s):
    """VENTA a 100 con ATR 4: a 98,9 el precio ya recorrió 0,275 ATR a favor. Se entraría persiguiendo."""
    v = venta(marca="m", atr=4.0)
    assert sn.revisar(est, s, v, 100.0, T0, 30).ok
    r = sn.revisar(est, s, v, 98.9, T0 + timedelta(minutes=1), 30)
    assert not r.ok and r.mov_atr == pytest.approx(0.275) and "movimiento +0.27 ATR" in r.motivo


def test_el_movimiento_en_contra_no_descarta(est, s):
    """Si el precio fue en contra, la entrada es MEJOR que la de la señal: no es tarde."""
    v = venta(marca="m", atr=4.0)
    sn.revisar(est, s, v, 100.0, T0, 30)
    r = sn.revisar(est, s, v, 102.0, T0 + timedelta(minutes=1), 30)
    assert r.ok and r.mov_atr == pytest.approx(-0.5)


def test_justo_en_el_limite_todavia_entra(est, s):
    v = compra(marca="m", atr=4.0)
    sn.revisar(est, s, v, 100.0, T0, 30)
    assert sn.revisar(est, s, v, 101.0, T0 + timedelta(minutes=1), 30).ok      # exactamente 0,25 ATR


# ---------------------------------------------------------------- una sola oportunidad
def test_quemada_no_se_reintenta_aunque_se_libere_el_cupo(est, s):
    v = venta()
    assert sn.revisar(est, s, v, 1.08203, T0, 30).ok
    sn.quemar(est, "EURUSD", "cartera: 2 posiciones abiertas (máx 2)")
    r = sn.revisar(est, s, v, 1.08203, T0 + timedelta(minutes=1), 30)
    assert not r.ok
    # la tumbó el CUPO, no el reloj: el motivo no puede llamarse "tarde"
    assert r.motivo.startswith("descartada (")
    assert "tarde" not in r.motivo
    assert "cartera: 2 posiciones abiertas" in r.motivo


def test_una_senal_nueva_vuelve_a_tener_su_oportunidad(est, s):
    sn.revisar(est, s, venta(), 1.08203, T0, 30)
    sn.quemar(est, "EURUSD", "cupo lleno")
    otra = venta(marca="2026-12-07 06:00")                 # vela H1 siguiente = señal nueva
    r = sn.revisar(est, s, otra, 1.08250, T0 + timedelta(minutes=60), 30)
    assert r.ok and r.nueva and not sn.registro(est, "EURUSD").get("quemada")


def test_quemar_dos_veces_no_pisa_el_primer_motivo(est, s):
    sn.revisar(est, s, venta(), 1.08203, T0, 30)
    sn.quemar(est, "EURUSD", "cupo lleno")
    sn.quemar(est, "EURUSD", "otra cosa")
    assert sn.registro(est, "EURUSD")["motivo"] == "cupo lleno"


# ------------------------------------------- una señal = una operación (sin topes de cantidad)
def test_la_senal_ejecutada_no_abre_una_segunda_posicion(est, s):
    """Sin topes de cantidad (demo) nada frenaría a la misma señal en el ciclo siguiente: la frena su firma."""
    v = venta()
    assert sn.revisar(est, s, v, 1.08203, T0, 30).ok
    sn.marcar_ejecutada(est, v, 123456)
    r = sn.revisar(est, s, v, 1.08203, T0 + timedelta(seconds=30), 30)
    assert not r.ok and "una señal = una operación" in r.motivo
    assert sn.registro(est, "EURUSD")["estado"] == sn.ESTADO_EJECUTADA


def test_la_firma_ejecutada_no_revive_aunque_otra_senal_pise_el_registro(est, s):
    """El registro vivo es uno por instrumento; la lista de ejecutadas no."""
    v = venta()
    sn.revisar(est, s, v, 1.08203, T0, 30)
    sn.marcar_ejecutada(est, v, 1)
    otra = sn.Senal("EURUSD", "PA", "COMPRA", "EP|2026-12-07 06:05", 0.001)
    assert sn.revisar(est, s, otra, 1.08203, T0 + timedelta(minutes=1), 30).ok      # otra señal sí puede operar
    assert not sn.revisar(est, s, v, 1.08203, T0 + timedelta(minutes=2), 30).ok     # la ejecutada, nunca más


def test_la_vela_siguiente_si_puede_operar(est, s):
    v = venta()
    sn.revisar(est, s, v, 1.08203, T0, 30)
    sn.marcar_ejecutada(est, v, 1)
    assert sn.revisar(est, s, venta(marca="2026-12-07 06:00"), 1.08203, T0 + timedelta(minutes=5), 30).ok


def test_el_simulacro_no_marca_la_senal_como_ejecutada(est, s):
    v = venta()
    sn.revisar(est, s, v, 1.08203, T0, 30)
    sn.marcar_ejecutada(est, v, 1, anotar=False)
    assert sn.revisar(est, s, v, 1.08203, T0 + timedelta(seconds=10), 30).ok


def test_el_simulacro_no_toca_el_estado(est, s):
    sn.revisar(est, s, venta(), 1.08203, T0, 30, anotar=False)
    assert sn.registro(est, "EURUSD") is None


# ---------------------------------------------------------------- el caso real
def test_eurusd_2026_12_07_no_se_ejecuta_al_liberarse_el_cupo(est, s):
    """Consenso VENTA 75 en EURUSD, vela H1 de las 05:00 UTC. Durante media hora el único motivo fue
    «cartera: 2 posiciones abiertas (máx 2)» por las dos de BTCUSD; a las 06:31 UTC saltaron sus stops y la
    orden entró a 1,08277, 26 minutos después de la señal. Con la regla ya no entra: hace falta una señal nueva."""
    sig = sn.Senal("EURUSD", "CONSENSO", "VENTA", "2026-12-07 05:00:00", 0.0010933)
    nace = datetime(2026, 12, 7, 6, 5, tzinfo=timezone.utc)
    precio_senal = 1.08203

    # 06:05 — nace y lo intenta: la cartera estaba llena, así que gasta su turno
    assert sn.revisar(est, s, sig, precio_senal, nace, 30).ok
    sn.quemar(est, "EURUSD", "cartera: 2 posiciones abiertas (máx 2)")

    # 06:28 — sigue bloqueada; ya no es solo el cupo, la señal está descartada
    v = sn.revisar(est, s, sig, 1.08221, nace + timedelta(minutes=23), 30)
    assert not v.ok and v.edad_min == pytest.approx(23.0)

    # 06:31 — se libera el cupo y el precio está en 1,08277. ANTES aquí se abría la orden; ahora no.
    v = sn.revisar(est, s, sig, 1.08277, nace + timedelta(minutes=26), 30)
    assert not v.ok
    assert "descartada (edad 26.0 min / movimiento -0.68 ATR)" in v.motivo
    assert "cartera: 2 posiciones abiertas" in v.motivo

    # la vela H1 siguiente sí puede dar una señal nueva, con su propio precio y su propio reloj
    nueva = sn.Senal("EURUSD", "CONSENSO", "VENTA", "2026-12-07 06:00:00", 0.0010933)
    assert sn.revisar(est, s, nueva, 1.08277, nace + timedelta(minutes=26), 30).ok


def test_eurusd_sin_la_regla_habria_entrado(est, s):
    """El caso que motivó la regla sigue bloqueado con la ventana corregida.

    La señal salió de la vela H1 que cerró a las 04:00 UTC; la orden entró a las 06:31, 151 min después.
    Su vela dura 60, así que sigue fuera. El movimiento por sí solo no la habría frenado —el precio fue
    EN CONTRA—, de modo que es la edad la que hace el trabajo."""
    vela = datetime(2026, 12, 7, 4, 0, tzinfo=timezone.utc)
    sig = sn.Senal("EURUSD", "CONSENSO", "VENTA", "2026-12-07 05:00:00", 0.0010933,
                   nace_en=vela, precio_nace=1.08203, vela_seg=3600)
    sn.revisar(est, s, sig, 1.08203, vela + timedelta(minutes=125), 30)
    v = sn.revisar(est, s, sig, 1.08277, vela + timedelta(minutes=151), 30)
    assert v.mov_atr < 0                       # el precio fue EN CONTRA: el movimiento solo no bastaba
    assert not v.ok and v.edad_min == pytest.approx(151.0)


# ---------------------------------------------------------------- la señal se fecha por SU VELA
# El índice de mt.velas() viene en hora de SERVIDOR naive (Europe/Athens, UTC+2 en invierno y +3 en verano).
# Tomarlo por UTC restaba 2-3 h a la edad y dejaba la ventana de F2 abierta 3-4 h en vez de 1.
import pandas as pd                                                          # noqa: E402

from mesa.runner import _senal_de, _utc                                      # noqa: E402


def _h1(apertura="2026-12-07 05:00", cierre_px=1.08203):
    i = pd.to_datetime([apertura])
    return pd.DataFrame({"open": [1.0], "high": [1.0], "low": [1.0], "close": [cierre_px]}, index=i)


def _e2(dia="2026-12-06", atr=3370.4, cierre=46400.0):
    return SimpleNamespace(dia=pd.Timestamp(dia), atr=atr, cierre=cierre)


def test_utc_traduce_la_hora_de_servidor():
    """Invierno EET (UTC+2) y verano EEST (UTC+3): la vela de las 00:00 de servidor no son las 00:00 UTC."""
    assert _utc(pd.Timestamp("2026-12-06 00:00")) == datetime(2026, 12, 5, 22, 0, tzinfo=timezone.utc)
    assert _utc(pd.Timestamp("2026-07-06 00:00")) == datetime(2026, 7, 5, 21, 0, tzinfo=timezone.utc)
    # el desplazamiento se suma ya en UTC
    assert _utc(pd.Timestamp("2026-12-06 00:00"), timedelta(days=1)) == datetime(2026, 12, 6, 22, 0, tzinfo=timezone.utc)


def test_f2_nace_en_el_cierre_real_del_dia_no_en_las_00_utc(est, s):
    """El día de servidor 2026-12-06 cerró a las 22:00 UTC, no a las 00:00 UTC del 7."""
    sen = _senal_de("F2", "BTCUSD", "VENTA", _h1(), _e2(), {}, SimpleNamespace(precio=46400.0, atr=1.0))
    assert sen.nace_en == datetime(2026, 12, 6, 22, 0, tzinfo=timezone.utc)
    assert sen.precio_nace == 46400.0 and sen.atr == pytest.approx(3370.4)
    assert sen.vela_seg == 24 * 3600                       # su vela es el día entero
    # a las 00:00 UTC del 7 han pasado 2 h: la edad se cuenta bien y sigue dentro de su día
    v = sn.revisar(est, s, sen, 46400.0, datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc), 30)
    assert v.ok and v.edad_min == pytest.approx(120.0)
    # pasado el día ya no: hace falta un cierre nuevo
    est2 = Estado(est.path.with_name("b.json"))
    v2 = sn.revisar(est2, s, sen, 46400.0, datetime(2026, 12, 7, 23, 30, tzinfo=timezone.utc), 30)
    assert not v2.ok and v2.edad_min == pytest.approx(1530.0)


def test_consenso_nace_al_cerrar_su_vela_h1(est, s):
    """La vela de servidor que abre a las 05:00 cierra a las 06:00 de servidor = 04:00 UTC."""
    sen = _senal_de("CONSENSO", "EURUSD", "VENTA", _h1(), None, {}, SimpleNamespace(precio=1.0821, atr=0.0010933))
    assert sen.nace_en == datetime(2026, 12, 7, 4, 0, tzinfo=timezone.utc)
    assert sen.precio_nace == 1.08203                      # el cierre de la vela, no el precio del ciclo


def test_una_senal_vieja_no_resucita_con_edad_cero(est, s):
    """El fallo que arreglaba esto: si un veto (spread, tendencia, R:R) dura 40 min, al levantarse el ciclo
    veía la MISMA señal por primera vez y, fechándola por el primer avistamiento, entraba con edad 0."""
    sen = _senal_de("CONSENSO", "EURUSD", "VENTA", _h1(), None, {}, SimpleNamespace(precio=1.0821, atr=0.0010933))
    # primer avistamiento 40 min después de que cerrara la vela (antes estuvo vetada y no se registró)
    v = sn.revisar(est, s, sen, 1.08203, datetime(2026, 12, 7, 4, 40, tzinfo=timezone.utc), 30)
    assert v.nueva                                          # es la primera vez que la vemos...
    assert v.edad_min == pytest.approx(40.0)                # ...pero consta con 40 min, NO con edad 0
    # dentro de su vela todavía sirve; pasada la vela, no
    est2 = Estado(est.path.with_name("c.json"))
    v2 = sn.revisar(est2, s, sen, 1.08203, datetime(2026, 12, 7, 5, 10, tzinfo=timezone.utc), 30)
    assert not v2.ok and v2.edad_min == pytest.approx(70.0)


def test_pa_se_fecha_en_su_vela_m5_de_confirmacion(est, s):
    fila = {"pa_patron": "EP", "pa_t": "2026-12-07 07:15:00", "pa_atr": 644.0,
            "pa_confirm": "2026-12-07 07:35:00", "pa_precio": 47649.95}
    sen = _senal_de("PA", "BTCUSD", "VENTA", _h1(), None, fila, SimpleNamespace(precio=47649.95, atr=1.0))
    # la M5 que confirmó abre a las 07:35 de servidor y cierra a las 07:40 = 05:40 UTC; se entra en la siguiente
    assert sen.nace_en == datetime(2026, 12, 7, 5, 40, tzinfo=timezone.utc)
    assert sn.revisar(est, s, sen, 47649.95, datetime(2026, 12, 7, 5, 42, tzinfo=timezone.utc), 30).ok
    est2 = Estado(est.path.with_name("c.json"))
    assert not sn.revisar(est2, s, sen, 47649.95, datetime(2026, 12, 7, 5, 46, tzinfo=timezone.utc), 30).ok


def test_vetada_al_nacer_no_entra_cuando_se_levanta_el_veto(est, s):
    """Spread alto a las 04:01, señal vetada y quemada. A las 04:03 el spread baja: ya no entra."""
    sen = _senal_de("CONSENSO", "EURUSD", "VENTA", _h1(), None, {}, SimpleNamespace(precio=1.0821, atr=0.0010933))
    t = datetime(2026, 12, 7, 4, 1, tzinfo=timezone.utc)
    assert sn.revisar(est, s, sen, 1.08203, t, 30).ok
    sn.quemar(est, "EURUSD", "vetada al nacer: spread 0.0009 > 0.0006")
    v = sn.revisar(est, s, sen, 1.08203, t + timedelta(minutes=2), 30)
    assert not v.ok and "spread 0.0009" in v.motivo


# ---------------------------------------------------------------- AGIL anti-tarde (0.75 ATR M15)
def test_agil_permite_movimiento_fresco_entre_038_y_072_atr_m15(est, s):
    """En cripto M15, 0.25 ATR equivale casi al spread; AGIL usa su tope propio de 0.75 ATR M15."""
    for idx, mov_objetivo in enumerate((0.38, 0.55, 0.72)):
        sen = sn.Senal(
            "BTCUSD", "AGIL", "COMPRA", f"PULLBACK_M15|2026-12-26 20:{idx:02d}",
            atr=100.0, nace_en=T0, precio_nace=49_000.0, vela_seg=15 * 60,
        )
        v = sn.revisar(est, s, sen, 49_000.0 + mov_objetivo * 100.0, T0 + timedelta(seconds=15), 30)
        assert v.ok, f"AGIL +{mov_objetivo:.2f} ATR debería pasar, recibió: {v.motivo}"
        assert v.mov_atr == pytest.approx(mov_objetivo)


def test_agil_rechaza_movimiento_mayor_a_075_atr_y_mantiene_una_senal_un_trade(est, s):
    sen_tarde = sn.Senal(
        "ETHUSD", "AGIL", "COMPRA", "RUPTURA_M15|2026-12-26 21:00",
        atr=10.0, nace_en=T0, precio_nace=1_580.0, vela_seg=15 * 60,
    )
    v_tarde = sn.revisar(est, s, sen_tarde, 1_587.6, T0 + timedelta(seconds=10), 30)  # +0.76 ATR > 0.75
    assert not v_tarde.ok
    assert v_tarde.motivo.startswith("descartada: tarde")
    assert sn.registro(est, "ETHUSD")["estado"] == sn.ESTADO_TARDE

    # 1 señal = 1 trade sigue intacto para AGIL
    sen_ok = sn.Senal(
        "BTCUSD", "AGIL", "VENTA", "PULLBACK_M15|2026-12-26 21:15",
        atr=100.0, nace_en=T0, precio_nace=49_500.0, vela_seg=15 * 60,
    )
    assert sn.revisar(est, s, sen_ok, 49_450.0, T0 + timedelta(seconds=10), 30).ok  # +0.50 ATR
    sn.marcar_ejecutada(est, sen_ok, ticket=12345)
    v_dup = sn.revisar(est, s, sen_ok, 49_450.0, T0 + timedelta(seconds=20), 30)
    assert not v_dup.ok and "ya ejecutada" in v_dup.motivo


def test_no_agil_mantiene_tope_estricto_025_atr(est, s):
    """CONSENSO, MOM_H1, SQUEEZE_H1 y PA siguen estrictamente limitados a 0.25 ATR."""
    for origen in ("CONSENSO", "MOM_H1", "SQUEEZE_H1", "PA"):
        sen = sn.Senal(
            f"SYM_{origen}", origen, "COMPRA", "2026-12-26 21:00",
            atr=100.0, nace_en=T0, precio_nace=50_000.0, vela_seg=3600,
        )
        v = sn.revisar(est, s, sen, 50_038.0, T0 + timedelta(seconds=10), 30)  # +0.38 ATR > 0.25
        assert not v.ok, f"{origen} no debería permitir +0.38 ATR"
        assert v.motivo.startswith("descartada: tarde")
