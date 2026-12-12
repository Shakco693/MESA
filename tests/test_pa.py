import numpy as np
import pandas as pd
import pytest

from mesa import estrategia_pa as pa
from research.pa.sim import CostesPA, simular


def _m15(seed=4, n=96 * 60):
    rng = np.random.default_rng(seed)
    c = 60000 + np.cumsum(rng.standard_t(3, n) * 60 + 2)
    idx = pd.date_range("2025-01-01", periods=n, freq="15min")
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + np.abs(rng.normal(0, 40, n)),
                         "low": np.minimum(o, c) - np.abs(rng.normal(0, 40, n)), "close": c}, index=idx)


def test_pa_no_mira_al_futuro():
    m = _m15()
    corte = m.index[len(m) * 2 // 3]
    b = m.copy()
    b.loc[b.index > corte, ["open", "high", "low", "close"]] *= 1.3
    fa = [(s.patron, s.t, s.lado, round(s.stop, 4)) for s in pa.detectar(m) if s.t <= corte]
    fb = [(s.patron, s.t, s.lado, round(s.stop, 4)) for s in pa.detectar(b) if s.t <= corte]
    assert fa == fb and len({x[0] for x in fa}) >= 3


def test_vivo_igual_que_investigacion():
    """La señal que el vivo ve en la última vela cerrada es la misma que detecta el backtest en esa vela."""
    m = _m15()
    todas = pa.detectar(m)
    for s in todas[-25:]:
        j = m.index.get_loc(s.t)
        viv = [x for x in pa.detectar(m.iloc[:j + 1], desde=j) if x.t == s.t]
        assert any(v.patron == s.patron and v.lado == s.lado and abs(v.stop - s.stop) < 1e-6 for v in viv)


def test_stop_minimo_1atr_y_tp_minimo_3_spreads():
    for s in pa.detectar(_m15()):
        assert abs(s.cierre - s.stop) >= s.atr - 1e-6 and (s.cierre - s.stop) * s.lado > 0
    assert pa.objetivo(100.0, 90.0, 1, 40.0) == 220.0           # 3×spread > 1.5 R
    assert pa.objetivo(1000.0, 700.0, 1, 40.0) == 1450.0        # 1.5 R


def test_sim_sl_primero_be_y_tiempo():
    idx = pd.date_range("2025-01-01", periods=60, freq="15min")
    base = np.full(60, 1000.0)
    ex = pd.DataFrame({"open": base, "high": base + 1, "low": base - 1, "close": base}, index=idx)
    s = pa.SenalPA("BL", 1, idx[0], 1000.0, 900.0, 50.0, "x")
    # vela 3 toca SL y TP a la vez -> SL primero
    e1 = ex.copy(); e1.iloc[3, [1, 2]] = [2000, 800]
    o = simular(e1, [(1, s)], CostesPA(0, 0))
    assert o[0].motivo == "stop" and o[0].r == pytest.approx(-1.0)
    # llega a +1R (vela 3), luego vuelve a la entrada -> sale en break-even
    e2 = ex.copy(); e2.iloc[3, 1] = 1101; e2.iloc[5, 2] = 990
    o = simular(e2, [(1, s)], CostesPA(0, 0))
    assert o[0].motivo == "be" and o[0].r == pytest.approx(0.0)
    # sin tocar nada: sale por tiempo a las 8 h (32 velas M15)
    o = simular(ex, [(1, s)], CostesPA(0, 0))
    assert o[0].motivo == "tiempo" and (o[0].t_sal - o[0].t_ent) == pd.Timedelta(hours=8)


def test_despliegue_por_defecto_sombra(monkeypatch, tmp_path):
    monkeypatch.setattr(pa, "DESPLIEGUE", tmp_path / "no.json")
    assert pa.despliegue()["estado"] == "SOMBRA" and pa.despliegue()["patrones"] == []


def test_tp_variante_pasa_el_esceptico_sin_relajarlo():
    """Opción 1: con rr_ef_min=1,52 el R:R efectivo (con spread) que calcula strategy.esceptico es >= 1,5."""
    from mesa.strategy import Propuesta, esceptico
    p = pa.ParamsPA(rr_ef_min=1.52)
    for lado, e, stop, sp in ((1, 90000.0, 89700.0, 40.0), (-1, 90000.0, 90250.0, 55.0), (1, 90000.0, 89100.0, 40.0)):
        tp = pa.objetivo(e, stop, lado, sp, p)
        pr = esceptico(Propuesta("COMPRA" if lado > 0 else "VENTA", e, stop, tp), sp, 80.0, 1.5, veto_tendencia=False)
        assert pr.accion != "ESPERAR" and pr.rr >= 1.5
    # sin la variante (TP 1,5 R nominal) el Escéptico lo veta: por eso hacía falta
    tp = pa.objetivo(90000.0, 89700.0, 1, 40.0, pa.ParamsPA())
    pr = esceptico(Propuesta("COMPRA", 90000.0, 89700.0, tp), 40.0, 80.0, 1.5, veto_tendencia=False)
    assert pr.accion == "ESPERAR"


def test_estados_que_operan():
    """El despliegue de PA tiene que ser un estado conocido, y los patrones, patrones de verdad.

    Esta prueba NO fija cuál es el estado: eso lo deciden los ADRs y cambia (0006 la apagó, 0011 la
    reactivó, 0018 la volvió a apagar). Lo que sí fija es que el valor sea uno de los previstos —un
    estado mal escrito haría que `estado in ESTADOS_OPERA` diera False y PA dejara de operar sin que
    nadie lo hubiera decidido."""
    assert pa.ESTADOS_OPERA == ("ACTIVA", "EXPERIMENTAL")
    d = pa.despliegue()
    assert d["estado"] in ("ACTIVA", "EXPERIMENTAL", "SOMBRA", "SOLO_ANALIZA", "CORTADA")
    assert set(d["patrones"]) <= set(pa.PATRONES)


# ---------------------------------------------------------------- ventana de confirmación M5 en vivo
def _m15_con_inside_bar(n=900):
    """Serie bajista que se aplana y acaba en un inside bar breakout BAJISTA en la última vela cerrada.

    Las tres últimas velas son: madre ancha, vela interior y cierre bajo el mínimo de la madre (IB).
    Ninguna otra vela de la cola dispara patrón, para que el test mida solo la ventana de confirmación."""
    idx = pd.date_range("2026-01-01", periods=n, freq="15min")
    c = np.array([50000.0 - 5 * i if i < 600 else 47000.0 for i in range(n)])
    o = np.r_[c[0], c[:-1]]
    m = pd.DataFrame({"open": o, "high": np.maximum(o, c) + 10, "low": np.minimum(o, c) - 10, "close": c}, index=idx)
    for k, v in zip((-3, -2, -1), ((47000.0, 47005.0, 46940.0, 47000.0),      # madre
                                   (46980.0, 46990.0, 46960.0, 46980.0),      # inside bar
                                   (46975.0, 46980.0, 46930.0, 46935.0))):    # rompe por abajo -> IB VENTA
        m.iloc[k] = list(v)
    return m


def _m5_de_la_ventana(t0, cuantas, confirma_en=2):
    """Velas M5 cerradas desde el cierre de la M15 de señal. Solo la de índice `confirma_en` cierra a la baja."""
    filas, idx = [], []
    for i in range(cuantas):
        idx.append(t0 + pd.Timedelta(minutes=5 * i))
        filas.append([46940.0, 46942.0, 46900.0, 46905.0] if i == confirma_en else
                     [46935.0, 46950.0, 46933.0, 46948.0])
    return pd.DataFrame(filas, columns=["open", "high", "low", "close"], index=pd.DatetimeIndex(idx))


def _siguiente_m15(m):
    """La misma serie con la vela M15 siguiente ya cerrada (y sin patrón en ella)."""
    s = m.copy()
    s.loc[m.index[-1] + pd.Timedelta(minutes=15)] = [46935.0, 46945.0, 46930.0, 46940.0]
    return s


def test_la_tercera_vela_m5_confirma_aunque_ya_cerrara_la_m15_siguiente():
    """Regresión: la ventana de confirmación dura 15 min DESDE EL CIERRE de la M15, o sea que su última
    vela M5 cierra a la vez que la M15 siguiente. Mirando solo la última M15 cerrada, esa tercera vela no
    se veía nunca y la señal se perdía en silencio (BTCUSD 2026-12-07: IB VENTA de las 20:45 confirmada en
    M5 21:10 y jamás ejecutada; 9 de 108 confirmaciones de 10 días)."""
    p = pa.ParamsPA()
    m = _m15_con_inside_bar()
    t_senal = m.index[-1]
    t0 = t_senal + pd.Timedelta(minutes=15)
    # con 2 velas M5 cerradas y ninguna a favor: sigue esperando
    s, mot = pa.evaluar_vivo(m, _m5_de_la_ventana(t0, 2), p, set())
    assert s is None and "esperando confirmación M5 (2/3)" in mot
    # cierra la tercera M5 (a favor) a la vez que la M15 siguiente: la señal SÍ se ve
    s, mot = pa.evaluar_vivo(_siguiente_m15(m), _m5_de_la_ventana(t0, 3), p, set())
    assert s is not None and s.patron == "IB" and s.lado == -1 and s.t == t_senal
    assert s.t_confirm == t0 + pd.Timedelta(minutes=10) and "confirmado en M5" in mot


def test_la_ventana_de_confirmacion_no_resucita_senales_viejas():
    """Pasada la ventana no se mira atrás (no se persigue), y una señal ya evaluada no se repite."""
    p = pa.ParamsPA()
    m = _m15_con_inside_bar()
    t_senal = m.index[-1]
    t0 = t_senal + pd.Timedelta(minutes=15)
    sig = _siguiente_m15(m)
    vencida = _m5_de_la_ventana(t0, 4)                     # ya cerró una M5 posterior a la ventana
    s, mot = pa.evaluar_vivo(sig, vencida, p, set())
    assert s is None and "sin patrón" in mot
    s, mot = pa.evaluar_vivo(sig, _m5_de_la_ventana(t0, 3), p, {f"IB|{t_senal}"})
    assert s is None and "ya evaluado" in mot              # una señal = una operación


def test_patron_en_la_ultima_m15_se_comporta_igual_que_antes():
    """El camino de siempre (patrón en la última vela cerrada) no cambia."""
    p = pa.ParamsPA()
    m = _m15_con_inside_bar()
    t0 = m.index[-1] + pd.Timedelta(minutes=15)
    assert pa.evaluar_vivo(m, _m5_de_la_ventana(t0, 0), p, set())[1].endswith("(0/3)")
    s, mot = pa.evaluar_vivo(m, _m5_de_la_ventana(t0, 2, confirma_en=0), p, set())
    assert s is not None and s.t == m.index[-1] and s.t_confirm == t0
    assert pa.evaluar_vivo(m, _m5_de_la_ventana(t0, 2), p, {f"IB|{m.index[-1]}"})[1].endswith("ya evaluado")
    assert pa.velas_m15_de_la_ventana(p) == 1 and pa.velas_m15_de_la_ventana(pa.ParamsPA(confirm_m5=6)) == 2
