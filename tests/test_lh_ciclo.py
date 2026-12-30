"""LH enganchada al ciclo.

SIEMPRE detecta y registra en `data/lh_senales.csv`; OPERA solo si su despliegue está en ESTADOS_OPERA.
Está en SOMBRA desde el 29-dic-2026 (ADR-0032). Estas pruebas cubren las dos caras: que en SOMBRA no toque la propuesta y que en
EXPERIMENTAL respete la prioridad de las familias con más evidencia.
"""
import csv
from datetime import datetime, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

from mesa import estrategia_lh as lh
from mesa import runner
from mesa.journal import Estado


@pytest.fixture
def est(tmp_path):
    return Estado(tmp_path / "estado.json")


@pytest.fixture
def s(tmp_path):
    return SimpleNamespace(data_dir=tmp_path, tz_local="America/El_Salvador", min_confianza=70)


def _vela(c, rango=1.0):
    o = c - 0.2
    return (o, max(o, c) + rango / 4, min(o, c) - rango / 4, c)


def _velas_con_senal():
    """El mismo escenario completo que usa tests/test_lh.py: barrido, recuperación, desplazamiento,
    primer retroceso (que no se opera), segundo retroceso y confirmación."""
    h4 = pd.DataFrame([(100, 101, 99, 100), (100, 104, 96, 103)],
                      columns=["open", "high", "low", "close"],
                      index=pd.date_range("2026-12-01", periods=2, freq="4h"))
    v = ([_vela(99, rango=0.6) for _ in range(20)] +
         [(97.5, 97.8, 95.5, 95.8), (95.8, 96.2, 95.2, 95.9),
          (95.9, 96.8, 95.8, 96.6), (96.6, 97.4, 96.4, 97.2)] +
         [_vela(97.2 + i * 0.5, rango=0.6) for i in range(1, 5)] +
         [(99.2, 99.3, 97.8, 98.9), (98.9, 99.5, 98.7, 99.4),
          (99.4, 99.5, 97.9, 98.8), (98.8, 99.6, 98.6, 99.5)])
    m1 = pd.DataFrame(v, columns=["open", "high", "low", "close"],
                      index=pd.date_range("2026-12-01 04:00", periods=len(v), freq="min"))
    return h4, m1


class MT:
    """MT5 de mentira: devuelve las velas que se le den."""
    def __init__(self, h4, m1, spread=0.5, revienta=False):
        self._h4, self._m1, self._sp, self._revienta = h4, m1, spread, revienta

    def velas(self, tf, n, incluir_actual=False):
        if self._revienta:
            raise RuntimeError("MT5 caído")
        return {"H4": self._h4, "M1": self._m1}[tf]

    def spread_usd(self):
        return self._sp


AHORA = datetime(2026, 12, 7, 23, 30, tzinfo=timezone.utc)


ESPERAR = SimpleNamespace(accion="ESPERAR", radar=None, graficos=None)


def _sombra(s, est, mt, sym="GOLD", simulacro=False, params=None, monkeypatch=None, prop=None):
    """Llama a la función del ciclo y devuelve (fila, propuesta resultante)."""
    fila = {}
    if params is not None and monkeypatch is not None:
        monkeypatch.setattr(lh, "params_desplegados", lambda: params)
    p, o, g = runner._lh_en_ciclo(s, mt, est, fila, AHORA, sym, prop or ESPERAR, "legado", "x", simulacro)
    return fila, p, o


# ---------------------------------------------------------------- no opera, nunca
def test_nunca_abre_la_orden_por_su_cuenta():
    """Propone; abrir es cosa del Jefe, que pasa los filtros duros. LH no toca MT5."""
    import inspect
    fuente = inspect.getsource(runner._lh_en_ciclo)
    for prohibido in ("mt.abrir", "mt.cerrar", "puede_operar"):
        assert prohibido not in fuente, f"LH no debería poder {prohibido}"


def test_en_sombra_no_cambia_la_propuesta(monkeypatch):
    """Si alguien la devuelve a SOMBRA, vuelve a ser un observador puro."""
    monkeypatch.setattr(lh, "despliegue", lambda: {"estado": "SOMBRA", "simbolos": ["GOLD"], "params": {}})
    assert "SOMBRA" not in lh.ESTADOS_OPERA


def test_respeta_la_prioridad_de_las_demas_familias(s, est, monkeypatch):
    """Si F2, PA o DON ya propusieron, LH no pisa: tienen más evidencia detrás."""
    h4, m1 = _velas_con_senal()
    p = lh.ParamsLH(desplaza_atr=0.8, rango_velas=20)
    ya = SimpleNamespace(accion="COMPRA", radar=None, graficos=None)
    fila, prop, origen = _sombra(s, est, MT(h4, m1), params=p, monkeypatch=monkeypatch, prop=ya)
    assert prop is ya and origen == "legado"            # no la ha tocado


# ---------------------------------------------------------------- qué registra
def test_un_instrumento_fuera_de_la_lista_se_ignora(s, est):
    h4, m1 = _velas_con_senal()
    fila, _p, _o = _sombra(s, est, MT(h4, m1), sym="BTCUSD")
    assert fila == {}                                    # BTCUSD no está en el despliegue de LH


def test_sin_senal_deja_el_motivo_en_la_fila(s, est):
    plano = pd.DataFrame([(100, 100.5, 99.5, 100)] * 3, columns=["open", "high", "low", "close"],
                         index=pd.date_range("2026-12-01", periods=3, freq="4h"))
    m1 = pd.DataFrame([(100, 100.1, 99.9, 100)] * 200, columns=["open", "high", "low", "close"],
                      index=pd.date_range("2026-12-01 08:00", periods=200, freq="min"))
    fila, _p, _o = _sombra(s, est, MT(plano, m1))
    assert fila["lh"].startswith(lh.despliegue()["estado"] + ":") and "fase 1" in fila["lh"]
    assert not (s.data_dir / runner.LH_CSV).exists()     # sin señal no se escribe nada


def test_con_senal_escribe_el_csv_y_no_abre_nada(s, est, monkeypatch):
    h4, m1 = _velas_con_senal()
    p = lh.ParamsLH(desplaza_atr=0.8, rango_velas=20)
    monkeypatch.setattr(lh, "despliegue", lambda: {"estado": "EXPERIMENTAL", "simbolos": ["GOLD"], "params": {}})
    fila, _p, _o = _sombra(s, est, MT(h4, m1), params=p, monkeypatch=monkeypatch)
    assert "SEÑAL" in fila["lh"] and "entrada" in fila["lh"]
    assert _o == "LH"                                      # en EXPERIMENTAL sí propone
    f = s.data_dir / runner.LH_CSV
    assert f.exists()
    filas = list(csv.DictReader(f.open(encoding="utf-8")))
    assert len(filas) == 1
    r = filas[0]
    assert r["simbolo"] == "GOLD" and r["lado"] == "COMPRA"
    assert float(r["stop"]) < float(r["entrada"]) < float(r["tp"])      # compra: stop abajo, TP arriba
    assert float(r["r_puntos"]) > 0
    assert r["motivo"]


def test_la_misma_senal_no_se_registra_dos_veces(s, est, monkeypatch):
    h4, m1 = _velas_con_senal()
    p = lh.ParamsLH(desplaza_atr=0.8, rango_velas=20)
    mt = MT(h4, m1)
    _sombra(s, est, mt, params=p, monkeypatch=monkeypatch)
    fila, _p, _o = _sombra(s, est, mt, params=p, monkeypatch=monkeypatch)
    assert "SEÑAL" in fila["lh"]                                        # se sigue viendo...
    filas = list(csv.DictReader((s.data_dir / runner.LH_CSV).open(encoding="utf-8")))
    assert len(filas) == 1                                              # ...pero no se duplica
    assert len(est.d["lh_usadas"]) == 1


def test_el_simulacro_no_escribe_nada(s, est, monkeypatch):
    h4, m1 = _velas_con_senal()
    p = lh.ParamsLH(desplaza_atr=0.8, rango_velas=20)
    fila, _p, _o = _sombra(s, est, MT(h4, m1), simulacro=True, params=p, monkeypatch=monkeypatch)
    assert "SEÑAL" in fila["lh"]
    assert not (s.data_dir / runner.LH_CSV).exists()
    assert "lh_usadas" not in est.d


# ---------------------------------------------------------------- nunca tumba el ciclo
def test_si_mt5_falla_la_sombra_lo_dice_y_sigue(s, est):
    fila, _p, _o = _sombra(s, est, MT(None, None, revienta=True))
    assert "sin velas" in fila["lh"]


def test_si_el_detector_revienta_el_ciclo_no_se_entera(s, est, monkeypatch):
    def explota(*a, **k):
        raise ValueError("boom")
    monkeypatch.setattr(lh, "evaluar", explota)
    h4, m1 = _velas_con_senal()
    fila, _p, _o = _sombra(s, est, MT(h4, m1))
    assert "error del detector" in fila["lh"]


def test_el_csv_lleva_todo_lo_que_hace_falta_para_medir_despues():
    """La muestra que se acumule tiene que bastar para reproducir el backtest: entrada, stop, TP, R y spread."""
    for col in ("ts_utc", "simbolo", "lado", "entrada", "stop", "tp", "r_puntos", "spread", "atr_m1"):
        assert col in runner.LH_COLS
