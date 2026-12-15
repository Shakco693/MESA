"""Familia DIA: tendencia en velas diarias, los dos lados.

Lo que estas pruebas vigilan, por orden de peligro:

1. **El trailing de las VENTAS.** Es lo único estructuralmente nuevo frente a DON, que solo compra.
   Un trailing que suba el stop en una venta la cerraría al instante o la dejaría sin protección, y
   el error no se vería hasta tener una venta abierta en vivo.
2. **Que el día en curso no cuente.** La señal se calcula sobre el último día COMPLETO. Si colara el
   día a medias, la decisión se tomaría con una vela que todavía puede cambiar.
3. **Que el canal excluya el día de la señal.** Si el máximo de 20 días incluyera el propio día, el
   cierre nunca podría superarlo y la familia no abriría nunca... o peor, abriría por redondeo.
4. **Que el nombre del módulo no choque con la variable local `dia` del ciclo.**

Todas EJECUTAN el código. Una prueba que mirase el texto de runner.py no habría visto nada de esto.
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mesa import estrategia_dia as dia


def _h1(dias=120, paso=0.0, ruido=0.0, semilla=7):
    """Serie H1 sintética de `dias` días completos, con deriva `paso` por día."""
    rng = np.random.default_rng(semilla)
    n = dias * 24
    t = pd.date_range("2026-01-01", periods=n, freq="h")
    base = 1000 + np.arange(n) * (paso / 24)
    if ruido:
        base = base + rng.normal(0, ruido, n).cumsum() * 0.1
    c = pd.Series(base, index=t)
    return pd.DataFrame({"open": c.shift().fillna(c.iloc[0]), "high": c + 1.0,
                         "low": c - 1.0, "close": c}, index=t)


# ------------------------------------------------------------------ 1 · el trailing de las ventas
def test_trailing_de_una_venta_baja_el_stop():
    p = dia.ParamsDIA(sl_atr=1.5, trail_atr=6.0)
    entrada, atr = 100.0, 2.0
    inicial = entrada + 1.5 * atr                       # 103.0, por ENCIMA en una venta
    assert dia.trailing(entrada, atr, entrada, -1, p) == pytest.approx(inicial)
    # el precio cae a 80: el stop debe BAJAR a 80 + 6*2 = 92
    assert dia.trailing(entrada, atr, 80.0, -1, p) == pytest.approx(92.0)
    # y nunca puede quedar por encima del inicial
    assert dia.trailing(entrada, atr, 999.0, -1, p) == pytest.approx(inicial)


def test_trailing_de_una_compra_sube_el_stop():
    p = dia.ParamsDIA(sl_atr=1.5, trail_atr=6.0)
    entrada, atr = 100.0, 2.0
    inicial = entrada - 1.5 * atr                       # 97.0
    assert dia.trailing(entrada, atr, entrada, 1, p) == pytest.approx(inicial)
    assert dia.trailing(entrada, atr, 120.0, 1, p) == pytest.approx(108.0)
    assert dia.trailing(entrada, atr, 0.0, 1, p) == pytest.approx(inicial)


def test_el_trailing_nunca_afloja_en_ninguno_de_los_dos_lados():
    """Es la propiedad que lo define: con el extremo avanzando, el stop solo aprieta."""
    p = dia.ParamsDIA()
    for lado in (1, -1):
        previo = dia.trailing(100.0, 2.0, 100.0, lado, p)
        for k in range(1, 40):
            extremo = 100.0 + lado * k
            ahora = dia.trailing(100.0, 2.0, extremo, lado, p)
            assert (ahora - previo) * lado >= -1e-9, f"el stop aflojó en lado {lado}"
            previo = ahora


# ------------------------------------------------------------------ 2 y 3 · las velas diarias
def test_descarta_el_dia_en_curso():
    h1 = _h1(dias=60)
    d1 = dia.diarias(h1)
    assert len(d1) == 59, "tiene que sobrar exactamente el día incompleto"
    assert d1.index[-1].date() < h1.index[-1].date()


def test_el_canal_no_incluye_el_dia_de_la_senal():
    """Con una serie que sube todos los días, el cierre del último SÍ supera el canal previo.

    Si el canal incluyera el propio día, su máximo sería >= el cierre y nunca habría señal."""
    h1 = _h1(dias=120, paso=5.0)
    sig, mot = dia.evaluar(h1, dia.ParamsDIA())
    assert sig is not None, f"sin señal en una tendencia alcista limpia: {mot}"
    assert sig.lado == 1
    assert sig.entrada > sig.nivel


def test_tendencia_bajista_da_venta():
    h1 = _h1(dias=120, paso=-5.0)
    sig, mot = dia.evaluar(h1, dia.ParamsDIA())
    assert sig is not None, f"sin señal en una tendencia bajista limpia: {mot}"
    assert sig.lado == -1
    assert sig.stop > sig.entrada > sig.tp, "en una venta el stop va arriba y el objetivo abajo"


def test_sin_tendencia_no_hay_senal():
    h1 = _h1(dias=120, paso=0.0)
    sig, mot = dia.evaluar(h1, dia.ParamsDIA())
    assert sig is None and "canal" in mot


def test_no_repite_el_mismo_dia():
    h1 = _h1(dias=120, paso=5.0)
    sig, _ = dia.evaluar(h1, dia.ParamsDIA())
    assert sig is not None
    repe, mot = dia.evaluar(h1, dia.ParamsDIA(), usadas={str(sig.t.date())})
    assert repe is None and "ya se evaluó" in mot


def test_pide_historia_suficiente():
    sig, mot = dia.evaluar(_h1(dias=10), dia.ParamsDIA())
    assert sig is None and "faltan" in mot


# ------------------------------------------------------------------ 4 · despliegue y choque de nombres
def test_solo_opera_los_simbolos_del_despliegue():
    """ETHUSD se añadió el 15-dic. Oro y Nasdaq siguen fuera, y por motivos distintos."""
    d = dia.despliegue()
    assert d["estado"] in dia.ESTADOS_OPERA
    assert dia.opera("BTCUSD") is True
    assert dia.opera("ETHUSD") is True
    assert dia.opera("GOLD") is False, "Oro: grado C, walk-forward 6 de 9"
    assert dia.opera("US100Cash") is False, "Nasdaq: t +0,19, no tiene ventaja"


def test_ethusd_trae_su_evidencia_y_su_aviso():
    """Se desplegó incumpliendo el listón de solape, a petición del usuario. El incumplimiento y
    su coste tienen que estar escritos: un despliegue fuera de norma sin registro es el principio
    de que nadie recuerde por qué algo está como está."""
    e = dia.despliegue()["evidencia"]["ETHUSD"]
    assert e["t"] >= 2.0 and e["percentil_azar"] >= 95
    assert e["walk_forward"].startswith("4 de 4")
    sol = e["solape_con_don"]
    assert sol["ops_que_nacen_dentro_de_don_pct"] > 50, "si ya cumple el listón, quita el aviso"
    assert "INCUMPLE" in sol["aviso"]
    assert sol["de_las_ventas_pct"] == 0.0, "las ventas son lo único que DON no puede hacer"
    nota = dia.despliegue()["ethusd_anadido_15dic"]
    assert "lo_que_cuesta" in nota and "lo_que_NO_resuelve" in nota


def test_el_runner_no_tapa_el_modulo_con_la_variable_local():
    """El ciclo usa `dia` como variable local (mt.resumen_dia). Si el módulo se importara con ese
    mismo nombre, quedaría tapado dentro del ciclo y el fallo solo saltaría al abrir una posición."""
    from mesa import runner
    assert getattr(runner, "diaria", None) is dia
    assert getattr(runner, "dia", None) is None


def test_la_evidencia_del_despliegue_coincide_con_lo_medido():
    """Los números del JSON son los que justifican que esto opere: no pueden irse a la deriva."""
    e = dia.despliegue()["evidencia"]["BTCUSD"]
    assert e["t"] >= 2.0 and e["percentil_azar"] >= 95
    assert e["solape_con_don"]["ops_que_nacen_dentro_de_don_pct"] < 50
    assert dia.despliegue()["evidencia"]["GOLD_no_opera"]["walk_forward"].startswith("6 de 9")


# ------------------------------------------------------------------ 5 · las velas que recibe
def test_el_ciclo_le_da_a_dia_las_velas_que_necesita():
    """DIA necesita ~1.800 velas H1 y el ciclo solo trae 900: las suficientes para DON (419).

    Pasó el 13-dic-2026: DIA quedó enganchada y respondía «faltan velas H1 (900 de ~1800)» en cada
    ciclo. Nunca habría disparado, y el motivo parecía un mensaje normal de «todavía no».
    La solución fue que DIA pida las suyas; esta prueba fija que VELAS_H1 cubre lo que `evaluar`
    exige, sea cual sea el parámetro que se despliegue.
    """
    from mesa.strategy import VENTANA
    p = dia.params_desplegados("BTCUSD")
    necesita = (p.ema_lenta + p.canal_dias + 5) * 24
    assert dia.VELAS_H1 >= necesita, (
        f"VELAS_H1={dia.VELAS_H1} no cubre las {necesita} que pide evaluar() con los parámetros "
        f"desplegados (EMA{p.ema_lenta} + canal {p.canal_dias} días)")
    assert VENTANA["H1"] < necesita, (
        "si el ciclo ya trajera suficientes, sobra que DIA pida las suyas: simplifícalo")


def test_dia_dispara_con_las_velas_que_pide():
    """Con VELAS_H1 velas de una tendencia limpia tiene que haber señal, no «faltan velas»."""
    h1 = _h1(dias=dia.VELAS_H1 // 24, paso=5.0)
    sig, mot = dia.evaluar(h1, dia.params_desplegados("BTCUSD"))
    assert sig is not None, f"con {len(h1)} velas seguía sin poder evaluar: {mot}"


# ------------------------------------------------------------ el comment lo escribe el bróker
# Mismo fallo que se corrigió en `gestionar_don` el 15-dic-2026, y DIA sí está operando
# (EXPERIMENTAL en BTCUSD y ETHUSD). Ver tests/test_gestor_don.py para el detalle.

def test_dia_sigue_gestionando_aunque_el_broker_pise_el_comment():
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from mesa.runner import gestionar_dia
    from mesa import estrategia_dia as diaria

    ahora = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    p = diaria.params_desplegados("BTCUSD")
    entrada, atr = 100.0, 2.0
    movidos = []

    class _MT:
        symbol, magic = "BTCUSD", 7700000
        mt5 = SimpleNamespace(POSITION_TYPE_BUY=0)
        def posiciones_propias_todas(self):
            return [x]
        def para(self, sym):
            return self
        def cerrar(self, pos):
            pass
        def modificar_sl(self, pos, nuevo):
            movidos.append((pos.ticket, nuevo))
            pos.sl = nuevo

    # bien arriba, para que el trailing tenga algo que mover con cualquier geometría
    x = SimpleNamespace(ticket=31, symbol="BTCUSD", type=0, comment="[sl 98.4]", magic=7700000,
                        price_open=entrada, sl=entrada - p.sl_atr * atr,
                        price_current=entrada + 20 * atr)

    class _Estado(dict):
        @property
        def d(self):
            return self

    est = _Estado(dia_abiertas={"31": {"entrada": entrada, "atr": atr, "extremo": entrada,
                                       "lado": 1, "t": (ahora - timedelta(hours=2)).isoformat()}})
    gestionar_dia(SimpleNamespace(modo="demo"), _MT(), est, ahora)
    assert movidos, "la posición perdió el trailing por el comment"
    assert "31" in est["dia_abiertas"], "se borró del estado estando VIVA"
