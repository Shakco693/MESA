"""ADR-0028: MOM_H1 (ETHUSD, GOLD) y SQUEEZE_H1 no abren; ORB es EXPERIMENTAL; lo ya abierto se sigue gestionando."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

from mesa import estrategia_agil as agil, estrategia_mom as mom, estrategia_squeeze as sqz, runner
from mesa.config import Settings
from mesa.runner import Estado
from mesa.strategy import Propuesta

FAMILIAS = [(mom, "_mom_en_esceptico", "mom", s) for s in ("BTCUSD", "ETHUSD", "GOLD")] + \
           [(sqz, "_sqz_en_esceptico", "sqz", s) for s in ("BTCUSD", "ETHUSD")]


@pytest.mark.parametrize("mod,fn,campo,sym", FAMILIAS, ids=lambda x: x if isinstance(x, str) else "")
def test_solo_mom_en_bitcoin_puede_abrir(tmp_path, monkeypatch, mod, fn, campo, sym):
    """Se fuerza una señal: así la prueba falla si la pausa desaparece, y no porque las velas no den señal."""
    senal = SimpleNamespace(lado=1, t="t", entrada=100.0, stop=99.0, tp=112.0, atr=1.0, dist_sl=1.0, motivo="forzada",
                            nivel_roto=99.5, chase_atr=0.1, ema=95.0, bb_width=0.1, bb_width_med=0.2)
    monkeypatch.setattr(mod, "evaluar", lambda *a, **k: (senal, "forzada"))
    fila, mt = {}, SimpleNamespace(symbol=sym, posiciones_propias=lambda: [])
    prop, origen, _ = getattr(runner, fn)(Settings(squeeze_h1=True), mt, Estado(tmp_path / "e.json"), None,
                                          Propuesta("ESPERAR"), "X", "", 0.01, fila)
    if (campo, sym) == ("mom", "BTCUSD"):
        assert (prop.accion, origen) == ("COMPRA", mom.FAMILIA)
    else:
        assert (prop.accion, origen) == ("ESPERAR", "X") and "PAUSADA" in fila[campo]


@pytest.mark.parametrize("clave,gestor,sym,comentario", [
    ("mom_abiertas", runner.gestionar_mom, "GOLD", "mesa_mom"), ("sqz_abiertas", runner.gestionar_sqz, "ETHUSD", "mesa_sqz")])
def test_una_posicion_abierta_de_una_familia_pausada_se_sigue_protegiendo(tmp_path, clave, gestor, sym, comentario):
    est, t0, movidos = Estado(tmp_path / "e.json"), datetime(2026, 12, 29, 10, tzinfo=timezone.utc), []
    est[clave] = {"7": {"simbolo": sym, "lado": 1, "entrada": 1000.0, "sl_inicial": 978.0, "atr_entrada": 10.0, "dist_sl": 22.0,
                        "mejor_precio": 1000.0, "be_activo": False, "ts_entrada": t0.isoformat(), "t": t0.isoformat()}}
    pos = SimpleNamespace(ticket=7, symbol=sym, type=0, price_open=1000.0, price_current=1035.0, sl=978.0, comment=comentario)
    mt = SimpleNamespace(symbol=sym, posiciones_propias_todas=lambda: [pos], modificar_sl=lambda p, sl: movidos.append(sl) or True)
    mt.para = lambda s: mt
    gestor(Settings(), mt, est, t0)
    assert movidos == [pytest.approx(1002.2)]


def test_el_panel_dice_lo_que_de_verdad_opera(tmp_path):
    c = runner.foto_cuenta(Settings(squeeze_h1=True), None, Estado(tmp_path / "e.json"))
    assert c["mom_h1"]["simbolos"] == ["BTCUSD"] and set(c["mom_h1"]["pausados"]) == {"ETHUSD", "GOLD"}
    assert c["squeeze_h1"]["activo"] is False and c["squeeze_h1"]["simbolos"] == []
    assert c["orb_gold"]["estado"] == "EXPERIMENTAL"


@pytest.mark.parametrize("sym,abre", [("BTCUSD", True), ("GOLD", True), ("US100Cash", True), ("ETHUSD", False), ("EURUSD", False)])
def test_agil_no_abre_en_ethereum_ni_eurusd(tmp_path, monkeypatch, sym, abre):
    """ADR-0029 y ADR-0030."""
    senal = agil.SenalAgil("t", 1, "PULLBACK_M15", 100.0, 99.0, 112.0, 1.0, "forzada")
    monkeypatch.setattr(agil, "evaluar", lambda *a, **k: (senal, "forzada"))
    velas = pd.DataFrame({"open": [100.0], "high": [101.0], "low": [99.0], "close": [100.0]}, index=pd.DatetimeIndex(["2026-12-29"]))
    mt = SimpleNamespace(symbol=sym, velas=lambda *a, **k: velas)
    fila, radar = {}, SimpleNamespace(precio=100.0, tend_h1=1, tend_h4=1, reg_h4=1)
    prop, _, _ = runner._agil_en_esceptico(Settings(agil=True), mt, Estado(tmp_path / "e.json"), None, radar,
                                           Propuesta("ESPERAR"), "X", "", 0.01, fila)
    assert (prop.accion == "COMPRA") is abre
    assert ("PAUSADA" in fila["agil"]) is not abre
