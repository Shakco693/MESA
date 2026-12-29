"""SWEEP_M15 GOLD: paridad con el backtest, ejecucion y salida RUNNER_ATR."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from mesa import atribucion
from mesa import estrategia_agil as agil
from mesa import estrategia_sweep as sweep
from mesa import runner as run_mod
from mesa.config import Settings
from mesa.journal import Estado

CASOS = {
    c["nombre"]: c
    for c in json.loads((Path(__file__).parent / "fixtures" / "gold_sweep_m15.json").read_text(encoding="utf-8"))
}


def datos(nombre):
    c = CASOS[nombre]
    out = {}
    for tf in ("M15", "H1"):
        df = pd.DataFrame(c[tf], columns=["time", "open", "high", "low", "close"])
        df.index = pd.to_datetime(df.pop("time"))
        out[tf] = df
    return out["M15"], out["H1"], c["spread"], c["esperado"]


@pytest.mark.parametrize("nombre", list(CASOS))
def test_detector_coincide_con_simulacion(nombre):
    m, h, sp, esperado = datos(nombre)
    d = sweep.detectar(m, h, sp, "GOLD")
    if esperado is None:
        assert d is None
        return
    assert d is not None
    assert d["lado"] == esperado["lado"]
    assert d["stop"] == pytest.approx(esperado["stop"], abs=1e-6)
    extremo = float(m.high.iloc[-1] if d["lado"] < 0 else m.low.iloc[-1])
    if d["lado"] > 0:
        assert d["stop"] == pytest.approx(min(extremo - 0.20 * d["atr_m15"], float(m.close.iloc[-1]) - 0.50 * d["atr_m15"]))
    else:
        assert d["stop"] == pytest.approx(max(extremo + 0.20 * d["atr_m15"], float(m.close.iloc[-1]) + 0.50 * d["atr_m15"]))


@pytest.mark.parametrize("nombre", ["buy", "sell", "buy_2", "sell_2"])
def test_agil_emite_sweep_gold_ambas_direcciones(nombre):
    m, h, sp, esperado = datos(nombre)
    px = float(m.close.iloc[-1])
    sig, mot = agil.evaluar(m.tail(80), h, px, sp, "GOLD", set(), tz_velas=ZoneInfo("Europe/Athens"),
                            cargar_m15_sweep=lambda: m)
    assert sig is not None, mot
    assert sig.patron == "SWEEP_M15"
    assert sig.lado == esperado["lado"]
    assert sig.stop == pytest.approx(esperado["stop"], abs=1e-6)
    sig2, _ = agil.evaluar(m.tail(80), h, px, sp, "GOLD", {f"GOLD|{m.index[-1]}"},
                           cargar_m15_sweep=lambda: m)
    assert sig2 is None


@pytest.mark.parametrize("sym", ["BTCUSD", "ETHUSD", "US100Cash"])
@pytest.mark.parametrize("nombre", ["buy", "sell"])
def test_sweep_apagado_en_otros_instrumentos(sym, nombre):
    m, h, sp, _ = datos(nombre)
    px = float(m.close.iloc[-1])
    assert sweep.detectar(m, h, sp, sym) is None

    def no_cargar():
        raise AssertionError("solo GOLD debe cargar historial adicional")

    base = agil._evaluar_base(m.tail(80), h, px, sp, sym, set())
    nuevo = agil.evaluar(m.tail(80), h, px, sp, sym, set(), cargar_m15_sweep=no_cargar)
    assert nuevo[0] is None or nuevo[0].patron != "SWEEP_M15"
    if base[0] is not None:
        assert nuevo == base


def test_pullback_gold_conserva_prioridad_y_valores():
    m, h, sp, _ = datos("overlap")
    px = float(m.close.iloc[-1])
    base = agil._evaluar_base(m.tail(80), h, px, sp, "GOLD", set(), tz_velas=ZoneInfo("Europe/Athens"))
    nuevo = agil.evaluar(m.tail(80), h, px, sp, "GOLD", set(), tz_velas=ZoneInfo("Europe/Athens"),
                         cargar_m15_sweep=lambda: m)
    assert base[0] is not None and base[0].patron == "PULLBACK_M15"
    assert nuevo == base
    assert abs(base[0].entrada - base[0].stop) == pytest.approx(
        max(agil.CRIPTO_SL_ATR_H1 * float(agil.calc_atr(h, 14).iloc[-1]), agil.MIN_SL_SPREADS * sp)
    )


@pytest.mark.parametrize("nombre", ["buy", "sell"])
def test_sweep_rechaza_condiciones_invalidas(nombre):
    m, h, sp, esperado = datos(nombre)
    lado = esperado["lado"]
    px = float(m.close.iloc[-1])
    d = sweep.detectar(m, h, sp, "GOLD")
    atr = d["atr_m15"]

    tarde, mot = agil.evaluar(m, h, px + lado * 0.80 * atr, sp, "GOLD", set())
    assert tarde is None or tarde.patron != "SWEEP_M15"

    # Sin rechazo: cierra fuera del nivel barrido.
    sin_rechazo = m.copy()
    if lado < 0:
        sin_rechazo.iloc[-1, sin_rechazo.columns.get_loc("close")] = float(m.high.iloc[-1])
    else:
        sin_rechazo.iloc[-1, sin_rechazo.columns.get_loc("close")] = float(m.low.iloc[-1])
    assert sweep.detectar(sin_rechazo, h, sp, "GOLD") is None

    # Barrido demasiado profundo.
    profundo = m.copy()
    col = profundo.columns.get_loc("high" if lado < 0 else "low")
    profundo.iloc[-1, col] = float(profundo.iloc[-1, col]) - lado * 4.0 * atr
    assert sweep.detectar(profundo, h, sp, "GOLD") is None

    # H1 contrario.
    contrario = h.copy()
    for c in ("open", "high", "low", "close"):
        contrario[c] = 2 * px - h[c]
    contrario[["high", "low"]] = contrario[["low", "high"]].to_numpy()
    assert sweep.detectar(m, contrario, sp, "GOLD") is None

    assert sweep.detectar(m, h, 1.30, "GOLD") is None

    bloqueado = m.copy()
    desplazamiento = pd.Timedelta(hours=(21 - m.index[-1].hour))
    bloqueado.index = bloqueado.index + desplazamiento
    h2 = h.copy()
    h2.index = h2.index + desplazamiento
    assert sweep.detectar(bloqueado, h2, sp, "GOLD") is None


def _resolver(tmp_path, monkeypatch, nombre, modo_caso="normal", repetir=False):
    from mesa.news import InformeNoticias
    from mesa.sentiment import InformeSentimiento

    m, h, sp, esperado = datos(nombre)
    lado = esperado["lado"]
    px = float(m.close.iloc[-1])
    ahora = run_mod._utc(m.index[-1], timedelta(minutes=15, seconds=5))
    if modo_caso == "tarde":
        ahora += timedelta(minutes=5)

    monkeypatch.setattr(run_mod.news, "calendario_cacheado", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod.news, "analizar", lambda *_a, **_k: InformeNoticias(resumen="ok", simbolo="GOLD"))
    monkeypatch.setattr(run_mod.sentiment, "analizar", lambda *_a, **_k: InformeSentimiento(resumen="ok", simbolo="GOLD", indicadores=[]))
    monkeypatch.setattr(run_mod.f2, "calcular", lambda *_a, **_k: SimpleNamespace(senal=0, motivo=lambda: "sin senal", vigente=False, dia=ahora, atr=10.0, cierre=px))

    # Aislar AGIL de otras familias del oro.
    monkeypatch.setattr(run_mod, "proponer", lambda *_a, **_k: run_mod.Propuesta("ESPERAR"))
    for fn in ("_don_en_esceptico", "_dia_en_esceptico"):
        monkeypatch.setattr(run_mod, fn, lambda s, mt, est, *a, **k: (run_mod.Propuesta("ESPERAR"), "legado", ""))
    monkeypatch.setattr(run_mod, "_lh_en_ciclo", lambda s, mt, est, fila, ahora, sym, prop, origen, gatillo, sim=False: (prop, origen, gatillo))
    monkeypatch.setattr(run_mod, "_mom_en_esceptico", lambda s, mt, est, h1, prop, origen, gatillo, *a, **k: (prop, origen, gatillo))
    monkeypatch.setattr(run_mod, "_orb_en_esceptico", lambda s, mt, est, h1, prop, origen, gatillo, *a, **k: (prop, origen, gatillo))
    monkeypatch.setattr(run_mod, "_sqz_en_esceptico", lambda s, mt, est, h1, prop, origen, gatillo, *a, **k: (prop, origen, gatillo))

    abierto, mensajes, externas = [], [], []
    if modo_caso in ("manual_misma", "manual_contraria"):
        manual_lado = lado if modo_caso == "manual_misma" else -lado
        externas.append(SimpleNamespace(ticket=99, symbol="GOLD", type=0 if manual_lado > 0 else 1,
                                        magic=0, comment="", volume=0.2))

    class FakeMT:
        symbol = "GOLD"
        n_tick = 0

        def velas(self, tf, n, **kw):
            if tf == "M15":
                return m.tail(n).copy()
            return h.tail(n).copy()

        def spread_usd(self): return sp
        def dia_servidor(self): return ahora.date()
        def mercado_abierto(self): return True
        def es_demo(self): return True
        def info(self):
            return SimpleNamespace(digits=2, point=0.01, trade_stops_level=0, trade_tick_value=1.0,
                                   trade_tick_size=0.01, volume_min=0.01, volume_step=0.01, volume_max=1000.0)
        def cuenta(self): return SimpleNamespace(balance=80000.0, equity=80000.0)
        def tick(self):
            self.n_tick += 1
            b = px
            if modo_caso == "slippage" and self.n_tick >= 3:
                b = px + lado * 0.40 * abs(px - esperado["stop"])
            return SimpleNamespace(bid=b, ask=b + sp)
        def resumen_dia(self, _d, simbolo=None): return {"ops_hoy": 0, "pnl_hoy": 0.0, "balance_inicio_dia": 80000.0}
        def cierres_ajenos_hoy(self, _d): return []
        def posiciones_propias(self): return []
        def posiciones_propias_todas(self): return []
        def posiciones_cuenta(self): return list(externas)
        def perdidas_seguidas_hoy(self, _d): return 0
        def perdidas_simbolo_hoy(self, _d, _sym=None): return 0
        def riesgo_abierto_usd(self): return 0.0
        def abrir(self, ld, vol, d_sl, d_tp, comentario=""):
            precio = px + sp if ld > 0 else px
            orden = dict(ticket=888, deal=1, lado=ld, precio=precio, volumen=vol,
                         sl=round(precio - ld * d_sl, 2), tp=round(precio + ld * d_tp, 2), comentario=comentario)
            abierto.append(orden)
            return orden

    s = Settings(
        modo="demo", symbol="GOLD", simbolos=["GOLD"], agil=True, ciclo_seg=30,
        hora_inicio=0, hora_fin=23, data_dir=tmp_path, log_dir=tmp_path,
        max_posiciones=0, max_ops_dia=0, max_posiciones_global=0, max_ops_dia_global=0,
        max_perdidas_seguidas=3, max_perdidas_simbolo_dia=2, racha_riesgo_mitad=2,
        stop_diario_pct=0.0, max_riesgo_abierto_pct=0.0, min_sl_spreads=0.0,
        max_mov_atr=0.25, max_desviacion_r=0.25, agil_max_salto_ejecucion_r=0.25,
    )
    est = Estado(tmp_path / "st.json")
    tg = SimpleNamespace(enviar=lambda *a, **k: mensajes.append(a[0] if a else k))
    mt = FakeMT()
    fila = run_mod.ciclo(s, mt, tg, est, ahora=ahora, pausa_visual=0.0)
    # Guardar metadatos antes del segundo ciclo: el doble de MT5 no devuelve posiciones abiertas.
    fila["_test_meta_primera_ejecucion"] = dict(est.d.get("agil_abiertas", {}).get("888", {}))
    if repetir:
        run_mod.ciclo(s, mt, tg, est, ahora=ahora + timedelta(seconds=20), pausa_visual=0.0)
    return abierto, mensajes, fila, est, ahora


@pytest.mark.parametrize("nombre", ["buy", "sell"])
@pytest.mark.parametrize("modo_caso", ["normal", "manual_misma"])
def test_ciclo_abre_sweep_con_sl_estructural_y_una_alerta(tmp_path, monkeypatch, nombre, modo_caso):
    _, _, _, esperado = datos(nombre)
    abierto, mensajes, fila, est, _ = _resolver(tmp_path, monkeypatch, nombre, modo_caso, repetir=True)
    assert len(abierto) == 1, fila
    o = abierto[0]
    assert o["lado"] == esperado["lado"]
    assert o["sl"] == pytest.approx(esperado["stop"], abs=0.011)
    assert abs(o["tp"] - o["precio"]) == pytest.approx(12 * abs(o["precio"] - o["sl"]), abs=0.15)
    assert o["comentario"] == "mesa_agil_sweep"
    meta = fila["_test_meta_primera_ejecucion"]
    assert meta["patron"] == "SWEEP_M15" and meta["perfil"] == sweep.PERFIL
    assert len(mensajes) == 1
    assert "Par:" in str(mensajes[0]) and "SL:" in str(mensajes[0])


@pytest.mark.parametrize("nombre", ["buy", "sell"])
@pytest.mark.parametrize("modo_caso", ["manual_contraria", "slippage", "tarde"])
def test_ciclo_sweep_respeta_bloqueos_sin_alerta(tmp_path, monkeypatch, nombre, modo_caso):
    abierto, mensajes, fila, est, _ = _resolver(tmp_path, monkeypatch, nombre, modo_caso)
    assert abierto == [], fila
    assert mensajes == []


@pytest.mark.parametrize("lado", [1, -1])
@pytest.mark.parametrize("adoptada", [False, True])
def test_salida_runner_atr(tmp_path, lado, adoptada):
    t0 = datetime(2026, 12, 24, 10, 0, 5, tzinfo=timezone.utc)
    entrada = 3600.0
    dist = 10.0
    sl = entrada - lado * dist
    tp = entrada + lado * 12 * dist
    est = Estado(tmp_path / "state.json")
    if adoptada:
        est["agil_abiertas"] = {}
    else:
        est["agil_abiertas"] = {"501": {
            "simbolo": "GOLD", "patron": "SWEEP_M15", "perfil": sweep.PERFIL, "entrada": entrada,
            "sl_inicial": sl, "tp_inicial": tp, "lado": lado, "t": t0.isoformat(),
            "atr_m15": 4.0, "max_precio": entrada, "be_activo": False,
        }}
    pos = SimpleNamespace(ticket=501, symbol="GOLD", comment="mesa_agil_sweep", type=0 if lado > 0 else 1,
                          volume=0.1, price_open=entrada, sl=sl, tp=tp, price_current=entrada,
                          time=int(t0.astimezone(ZoneInfo("Europe/Athens")).replace(tzinfo=timezone.utc).timestamp()))
    cambios, cerrados, parciales = [], [], []
    n = 100
    idx = pd.date_range(end="2026-12-24 11:45", periods=n, freq="15min")
    bars = pd.DataFrame({"open": entrada, "high": entrada + 2, "low": entrada - 2, "close": entrada}, index=idx)

    class FakeMT:
        symbol = "GOLD"
        def posiciones_propias(self): return [pos]
        def velas(self, tf, k): return bars.tail(k).copy()
        def tick(self): return SimpleNamespace(bid=pos.price_current, ask=pos.price_current)
        def cerrar(self, p): cerrados.append(p.ticket)
        def cerrar_parcial(self, p, v): parciales.append(p.ticket)
        def modificar_sl(self, p, nuevo):
            cambios.append(nuevo)
            p.sl = nuevo
            return True
        def info(self): return SimpleNamespace(point=0.01, trade_stops_level=10)

    mt = FakeMT()
    # +1.4R despues de 3 horas: mantiene SL inicial, sin parcial ni time-stop.
    pos.price_current = entrada + lado * 14
    run_mod.gestionar_agil(Settings(agil=True), mt, est, ahora=t0 + timedelta(hours=3))
    assert not cambios and not cerrados and not parciales

    pos.price_current = entrada + lado * 15
    run_mod.gestionar_agil(Settings(agil=True), mt, est, ahora=t0 + timedelta(hours=3, minutes=1))
    # A +15 el trailing 2.5*ATR (10) deja +5, mejor que el BE de +0.05R.
    assert pos.sl == pytest.approx(entrada + lado * 5.0)

    pos.price_current = entrada + lado * 40
    run_mod.gestionar_agil(Settings(agil=True), mt, est, ahora=t0 + timedelta(hours=4))
    assert pos.sl == pytest.approx(entrada + lado * (40 - 2.5 * 4.0))

    anterior = pos.sl
    pos.price_current = entrada + lado * 34
    run_mod.gestionar_agil(Settings(agil=True), mt, est, ahora=t0 + timedelta(hours=4, minutes=1))
    assert pos.sl == pytest.approx(anterior)
    assert not cerrados and not parciales
    assert pos.tp == tp
    meta = Estado(tmp_path / "state.json").d["agil_abiertas"]["501"]
    assert meta["perfil"] == sweep.PERFIL
    assert meta["sl_inicial"] == pytest.approx(sl)


@pytest.mark.parametrize("kwargs", [
    {"comentario": "mesa_agil_sweep"},
    {"comentario": "mesa_agil", "patron": "SWEEP_M15"},
    {"comentario": "mesa_agil", "estrategia": "AGIL EXPERIMENTAL", "patron": "SWEEP_M15"},
    {"estrategia": "AGIL", "patron": "SWEEP_M15"},
    {"estrategia": "AGIL_SWEEP_M15"},
])
def test_atribucion_sweep(kwargs):
    assert atribucion.clasificar_estrategia(magic=7700000, **kwargs) == "AGIL_SWEEP_M15"
    assert atribucion.clasificar_estrategia(magic=7700000, comentario="mesa_agil", patron="PULLBACK_M15") == "AGIL_PULLBACK_M15"


@pytest.mark.parametrize("lado", [1, -1])
def test_runner_atr_breakeven(lado):
    sl, fuente, activo = sweep.calcular_trailing(
        lado, 3600.0, 10.0, 3600.0 + lado * 15.0, 1.5, 10.0,
        3600.0 - lado * 10.0, 3600.0 + lado * 15.0,
    )
    assert activo and fuente == "be_sweep"
    assert sl == pytest.approx(3600.0 + lado * 0.5)
