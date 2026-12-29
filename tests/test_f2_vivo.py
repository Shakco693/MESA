"""F2 en vivo = F2 del simulador (paridad), despliegue y gestión de posiciones."""
from types import SimpleNamespace

import numpy as np
import pandas as pd

from mesa import estrategia_f2 as f2
from mesa import runner
from mesa.journal import Estado
from research.oro.familias import F2TendenciaD1
from research.oro.sim import mapa_ejecucion, remuestrear


def _h1(n_dias=420, semilla=3):
    rng = np.random.default_rng(semilla)
    n = 24 * n_dias
    c = 1800 + np.cumsum(rng.normal(0.05, 3, n))
    idx = pd.date_range("2022-01-03", periods=n, freq="h")
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + 1, "low": np.minimum(o, c) - 1, "close": c}, index=idx)


def test_paridad_senal_vivo_vs_simulador():
    h1 = _h1()
    d1 = remuestrear(h1, "1D")
    dec = F2TendenciaD1().decisiones(h1)
    ejec = mapa_ejecucion(h1.index, d1.index + pd.Timedelta(days=1))
    comparados = senales = 0
    for j in range(210, len(d1) - 1):
        i = int(ejec[j])
        if i not in dec:
            continue
        sim = dec[i](None).entrar                           # sin posición abierta
        dia = d1.index[j]
        vivo = f2.calcular(h1[h1.index < dia + pd.Timedelta(days=1)], (dia + pd.Timedelta(days=1)).date()).senal
        assert sim == vivo, dia
        comparados += 1
        senales += sim != 0
    assert comparados > 150 and senales > 0


def test_sin_despliegue_solo_analiza(monkeypatch, tmp_path):
    monkeypatch.setattr(f2, "DESPLIEGUE", tmp_path / "no.json")
    assert f2.despliegue("GOLD")["estado"] == "SOLO_ANALIZA"


def test_gestion_chandelier_y_giro():
    h1 = _h1()
    e = f2.calcular(h1, (h1.index[-1] + pd.Timedelta(days=1)).date())
    t0 = e.d1.index[-5]
    g = f2.gestion(e, e.reg, float(e.d1.close.iloc[-6]), t0)
    assert g["accion"] == "stop"
    ext = max(float(e.d1.close.iloc[-6]), e.d1.high.iloc[-5:].max()) if e.reg > 0 else \
        min(float(e.d1.close.iloc[-6]), e.d1.low.iloc[-5:].min())
    assert abs(g["sl"] - (ext - e.reg * 3 * e.atr)) < 1e-9
    assert f2.gestion(e, -e.reg, 1.0, t0)["accion"] == "cerrar"


def test_propuesta_f2_no_repite_la_senal_del_dia(tmp_path):
    e = SimpleNamespace(senal=1, dia=pd.Timestamp("2026-12-04"), atr=50.0, motivo=lambda: "cambio de régimen", vigente=True)
    r = SimpleNamespace(precio=3800.0)
    est = Estado(tmp_path / "s.json")
    p = runner._propuesta_f2(e, r, None, est, "GOLD")
    assert p.accion == "COMPRA" and p.confianza >= 70 and abs(p.sl - 3650) < 1e-9 and abs(p.tp - 4300) < 1e-9
    est["f2_entrada"] = {"GOLD": str(e.dia)}
    assert runner._propuesta_f2(e, r, None, est, "GOLD").accion == "ESPERAR"


def test_gestionar_f2_mueve_stop_solo_a_favor():
    movidos = []
    pos = SimpleNamespace(type=0, price_open=100.0, time=int(pd.Timestamp("2026-11-01").timestamp()), sl=80.0, ticket=1, tp=300.0)
    mt = SimpleNamespace(mt5=SimpleNamespace(POSITION_TYPE_BUY=0), posiciones_propias=lambda: [pos],
                         info=lambda: SimpleNamespace(trade_tick_size=0.01),
                         tick=lambda: SimpleNamespace(bid=125.0, ask=125.5),
                         modificar_sl=lambda p, sl: movidos.append(sl), cerrar=lambda p: {"precio": 0})
    d1 = pd.DataFrame({"high": [120.0, 130.0], "low": [90.0, 95.0], "close": [110, 125]},
                      index=pd.to_datetime(["2026-11-02", "2026-11-03"]))
    e = f2.EstadoF2(d1.index[-1], 1, 1, 125.0, 0, 0, 10.0, d1)
    runner._gestionar_f2(None, mt, e, "GOLD", str)
    assert movidos == [100.0]                                  # 130 - 3×10
    pos.sl = 105.0
    runner._gestionar_f2(None, mt, e, "GOLD", str)
    assert movidos == [100.0]                                  # nunca se aleja


def test_senal_caduca_tras_23_velas_h1(tmp_path):
    e = SimpleNamespace(senal=-1, dia=pd.Timestamp("2026-12-05"), atr=3000.0, motivo=lambda: "nuevo mínimo",
                        vigente=False, velas_desde_cierre=7)
    p = runner._propuesta_f2(e, SimpleNamespace(precio=46000.0), None, Estado(tmp_path / "s.json"), "BTCUSD")
    assert p.accion == "ESPERAR" and "caducada" in p.motivos[0]
    h1 = _h1()
    dia_fin = h1.index[-1].normalize()
    e2 = f2.calcular(h1[h1.index < dia_fin + pd.Timedelta(hours=2)], (dia_fin + pd.Timedelta(days=1)).date())
    assert e2.velas_desde_cierre == 0 and e2.vigente
    e3 = f2.calcular(h1, dia_fin.date())                   # el último día aún no terminó: vale el anterior
    assert e3.dia == dia_fin - pd.Timedelta(days=1) and e3.velas_desde_cierre == 24 and not e3.vigente
    assert f2.MAX_RETRASO_H1 == 23
    assert f2.EstadoF2(e3.dia, 1, 1, 0, 0, 0, 1, e3.d1, 23).vigente          # 23 velas tarde: aún vale
    assert not f2.EstadoF2(e3.dia, 1, 1, 0, 0, 0, 1, e3.d1, 24).vigente


def test_gestionar_f2_no_cierra_runner_agil_sin_comentario_tras_parcial(tmp_path):
    est = Estado(tmp_path / "s.json")
    est["agil_abiertas"] = {
        "656202109": {"simbolo": "GOLD", "entrada": 3613.64, "sl_inicial": 3604.14, "lado": 1, "parcial_tomado": True},
        "656202110": {"simbolo": "GOLD", "entrada": 3614.00, "sl_inicial": 3604.50, "lado": 1, "parcial_tomado": True},
    }
    est["f2_abiertas"] = {
        "999001": {"simbolo": "GOLD", "t": "2026-12-23T12:00:00+00:00"},
    }
    d1 = pd.DataFrame({"high": [3630.0, 3625.0], "low": [3600.0, 3595.0], "close": [3610.0, 3605.0]},
                      index=pd.to_datetime(["2026-12-22", "2026-12-23"]))
    e_bajista = f2.EstadoF2(d1.index[-1], -1, -1, 3605.0, 0, 0, 15.0, d1)

    p_agil_vacio = SimpleNamespace(
        ticket=656202109, symbol="GOLD", comment="", type=0,
        price_open=3613.64, time=int(pd.Timestamp("2026-12-23 20:15").timestamp()), sl=3614.59, tp=3656.0,
    )
    p_agil_from = SimpleNamespace(
        ticket=656202110, symbol="GOLD", comment="from #656202110", type=0,
        price_open=3614.00, time=int(pd.Timestamp("2026-12-23 20:15").timestamp()), sl=3614.95, tp=3656.0,
    )
    p_desconocida = SimpleNamespace(
        ticket=777001, symbol="GOLD", comment="mesa_btc", type=0,
        price_open=3610.00, time=int(pd.Timestamp("2026-12-23 18:00").timestamp()), sl=3590.00, tp=3660.0,
    )
    p_f2_propia = SimpleNamespace(
        ticket=999001, symbol="GOLD", comment="mesa_btc", type=0,
        price_open=3610.00, time=int(pd.Timestamp("2026-12-23 18:00").timestamp()), sl=3590.00, tp=3660.0,
    )

    cerradas = []
    mt = SimpleNamespace(
        mt5=SimpleNamespace(POSITION_TYPE_BUY=0),
        posiciones_propias=lambda: [p_agil_vacio, p_agil_from, p_desconocida, p_f2_propia],
        info=lambda: SimpleNamespace(trade_tick_size=0.01),
        modificar_sl=lambda p, sl: True,
        cerrar=lambda p: (cerradas.append(p.ticket), {"precio": 3624.54})[1],
    )

    runner._gestionar_f2(None, mt, e_bajista, "GOLD", str, est=est, dep={"familia": "F2", "estado": "SOLO_ANALIZA"})
    assert cerradas == [999001]

    cerradas.clear()
    runner._gestionar_f2(None, mt, e_bajista, "GOLD", str, est=est, dep={"familia": "F2", "estado": "ACTIVA"})
    assert 656202109 not in cerradas and 656202110 not in cerradas
    assert set(cerradas) == {777001, 999001}
