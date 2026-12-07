"""Regla global anti-entrada tardía (mesa/senal.py): una señal se ejecuta joven o no se ejecuta.

El caso que la motivó está al final: EURUSD 2026-12-07, consenso VENTA 75 esperando cupo desde antes de las
00:28 y ejecutado a las 00:31 al cerrarse las dos posiciones de BTCUSD.
"""
from datetime import datetime, timedelta, timezone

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
    assert sn.revisar(est, s, venta(), 1.08203, T0, 30).ok
    v = sn.revisar(est, s, venta(), 1.08203, T0 + timedelta(minutes=6), 30)
    assert not v.ok and v.motivo.startswith("descartada: tarde (edad 6.0 min / movimiento +0.00 ATR)")
    assert sn.registro(est, "EURUSD")["estado"] == sn.ESTADO_TARDE


def test_dentro_de_la_ventana_sigue_valida(est, s):
    sn.revisar(est, s, venta(), 1.08203, T0, 30)
    assert sn.revisar(est, s, venta(), 1.08203, T0 + timedelta(minutes=4), 30).ok


def test_ventanas_por_familia_salen_de_config(s):
    assert sn.edad_maxima_seg(s, "CONSENSO") == s.max_edad_consenso_min * 60 == 300
    assert sn.edad_maxima_seg(s, "PA") == s.max_edad_pa_min * 60 == 300
    assert sn.edad_maxima_seg(s, "F2") == s.max_edad_f2_min * 60 == 3600
    # el consenso nunca por debajo de un ciclo: con CICLO_MIN=60 moriría antes de que el ciclo la mirara
    assert sn.edad_maxima_seg(s, "CONSENSO", 3600) == 3600


def test_pa_muere_al_salir_de_su_vela_m5(est, s):
    pa = sn.Senal("BTCUSD", "PA", "VENTA", "EP|2026-12-07 07:15", 644.0)
    assert sn.revisar(est, s, pa, 47649.95, T0, 30).ok
    assert not sn.revisar(est, s, pa, 47649.95, T0 + timedelta(minutes=5, seconds=1), 30).ok


def test_f2_cuenta_la_edad_desde_el_cierre_diario(est, s):
    """F2 no se mide desde que la vimos: la ventana es la primera hora tras el cierre del día."""
    cierre = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)
    f2 = sn.Senal("BTCUSD", "F2", "VENTA", "2026-12-06", 3370.4, nace_en=cierre, precio_nace=46400.0)
    # la vemos por primera vez 30 min después del cierre: todavía sirve
    assert sn.revisar(est, s, f2, 46400.0, cierre + timedelta(minutes=30), 30).ok
    # a los 61 min del cierre ya no, aunque sea la primera vez que el ciclo llega a ella
    est2 = Estado(est.path.with_name("otro.json"))
    v = sn.revisar(est2, s, f2, 46400.0, cierre + timedelta(minutes=61), 30)
    assert not v.ok and v.edad_min == pytest.approx(61.0)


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
    assert r.motivo.startswith("descartada: tarde (")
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
    assert "descartada: tarde (edad 26.0 min / movimiento -0.68 ATR)" in v.motivo
    assert "cartera: 2 posiciones abiertas" in v.motivo

    # la vela H1 siguiente sí puede dar una señal nueva, con su propio precio y su propio reloj
    nueva = sn.Senal("EURUSD", "CONSENSO", "VENTA", "2026-12-07 06:00:00", 0.0010933)
    assert sn.revisar(est, s, nueva, 1.08277, nace + timedelta(minutes=26), 30).ok


def test_eurusd_sin_la_regla_habria_entrado(est, s):
    """El caso no lo salva otra condición: a las 06:31 el motivo es la edad, no el movimiento."""
    sig = sn.Senal("EURUSD", "CONSENSO", "VENTA", "2026-12-07 05:00:00", 0.0010933)
    nace = datetime(2026, 12, 7, 6, 5, tzinfo=timezone.utc)
    sn.revisar(est, s, sig, 1.08203, nace, 30)
    v = sn.revisar(est, s, sig, 1.08277, nace + timedelta(minutes=26), 30)
    assert v.mov_atr < 0                       # el precio fue EN CONTRA: el movimiento solo no bastaba
    assert v.edad_min > s.max_edad_consenso_min
