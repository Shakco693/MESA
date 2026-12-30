"""ADR-0031: con el activo más agitado de lo normal, DON, MOM y ORB arriesgan menos. Nunca más, y nunca se pierde una operación."""
from datetime import timedelta
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mesa import estrategia_agil as agil, estrategia_don as don, estrategia_mom as mom, estrategia_orb_gold as orb, runner, volatilidad
from mesa.config import Settings, load_settings
from mesa.news import InformeNoticias
from mesa.runner import Estado
from mesa.sentiment import InformeSentimiento


def _dias(final: float, n: int = 420, normal: float = 0.01) -> pd.Series:
    """Cierres diarios con movimientos de ±1 % y las últimas 40 sesiones de ±`final`."""
    pasos = np.full(n, normal); pasos[-40:] = final
    return pd.Series(40_000 * np.cumprod(1 + pasos * np.where(np.arange(n) % 2, 1, -1)))


@pytest.mark.parametrize("final,esperado", [(0.01, 1.0), (0.002, 1.0), (0.015, 0.70), (0.05, 0.5)])
def test_solo_recorta_y_como_mucho_a_la_mitad(final, esperado):
    assert volatilidad.peso(_dias(final)) == pytest.approx(esperado, abs=0.05)


@pytest.mark.parametrize("mala", [None, pd.Series(dtype=float), _dias(0.05).tail(100), pd.Series([100.0] * 420),
                                  pd.Series([0.0] * 420), pd.Series([float("nan")] * 420)])
def test_sin_datos_fiables_no_toca_el_riesgo(mala):
    assert volatilidad.peso(mala) == 1.0


def test_coincide_con_la_formula_de_gs_quant():
    """exponential_volatility = desviación exponencial con alpha = 1 − beta, sin ajuste; la anualización se cancela."""
    c = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(4).normal(0, .01, 420) * np.linspace(1, 2, 420))))
    v = c.pct_change().ewm(alpha=.06, adjust=False).std()
    assert volatilidad.peso(c) == pytest.approx(max(.5, min(1., v.iloc[-252:].median() / v.iloc[-1])))


def test_solo_toca_las_familias_medidas():
    assert set(volatilidad.FAMILIAS) == {"DON", mom.FAMILIA, orb.FAMILIA}
    assert runner.don_despliegue(don.despliegue()["simbolos"][0])["familia"] in volatilidad.FAMILIAS
    assert agil.FAMILIA not in volatilidad.FAMILIAS


def test_se_puede_apagar_desde_el_env(tmp_path, monkeypatch):
    monkeypatch.delenv("VOL_RECORTE", raising=False)
    assert load_settings(tmp_path / "no.env").vol_recorte is True
    monkeypatch.setenv("VOL_RECORTE", "0")
    assert load_settings(tmp_path / "no.env").vol_recorte is False


def _abre(tmp_path, monkeypatch, d1, balance=80_000.0, racha=0, abiertas=(), registro=None, **ajustes):
    """Ciclo entero de la Mesa con una señal MOM forzada en BTCUSD. Devuelve los lotes de la orden."""
    t = pd.date_range("2026-12-01", periods=300, freq="1h"); base = np.linspace(47_000, 48_000, 300)
    h1 = pd.DataFrame(dict(open=base, high=base + 60, low=base - 60, close=base + 5), index=t)
    precio = float(h1.close.iloc[-1]); ahora = (t[-1] - timedelta(hours=1) + timedelta(seconds=40)).to_pydatetime().replace(tzinfo=runner.timezone.utc)
    dias = pd.DataFrame({k: d1.to_numpy() for k in ("open", "high", "low", "close")}, index=pd.date_range(end="2026-12-12", periods=len(d1)))
    senal = SimpleNamespace(lado=1, t=t[-1], entrada=precio, stop=precio - 500, tp=precio + 6000, atr=227.0, dist_sl=500.0, motivo="forzada",
                            nivel_roto=precio - 5, chase_atr=0.1, ema=47_000.0)
    monkeypatch.setattr(mom, "evaluar", lambda *a, **k: (senal, "forzada"))
    monkeypatch.setattr(runner, "don_despliegue", lambda sym: {"estado": "SOMBRA", "familia": "DON", "riesgo_pct": 0.0})
    monkeypatch.setattr(runner.f2, "calcular", lambda *a, **k: SimpleNamespace(senal=0, motivo=lambda: "sin señal", vigente=False, dia=ahora, atr=10.0, cierre=precio))
    monkeypatch.setattr(runner.sn, "revisar", lambda *a, **k: SimpleNamespace(ok=True, motivo="ok", edad_min=1.0, mov_atr=0.0))
    monkeypatch.setattr(runner.news, "calendario_cacheado", lambda *a, **k: [])
    monkeypatch.setattr(runner.news, "analizar", lambda *a, **k: InformeNoticias(resumen="ok", simbolo="BTCUSD"))
    monkeypatch.setattr(runner.sentiment, "analizar", lambda *a, **k: InformeSentimiento(resumen="ok", simbolo="BTCUSD", indicadores=[]))
    lotes, dia = [], {"ops_hoy": 0, "pnl_hoy": 0.0, "balance_inicio_dia": balance}

    def velas(tf, n, incluir_actual=False):
        return {"H1": h1, "H4": h1.iloc[::4], "D1": dias.tail(n), "M15": h1}[tf]

    mt = SimpleNamespace(
        symbol="BTCUSD", velas=velas, spread_usd=lambda: 20.0, dia_servidor=lambda: ahora.date(), mercado_abierto=lambda: True, es_demo=lambda: True,
        info=lambda: SimpleNamespace(digits=2, trade_tick_value=0.01, trade_tick_size=0.01, volume_min=0.01, volume_step=0.01, volume_max=100.0),
        cuenta=lambda: SimpleNamespace(margin_mode=2, balance=balance, equity=balance), tick=lambda: SimpleNamespace(ask=precio + 10, bid=precio - 10),
        resumen_dia=lambda *a, **k: dia, cierres_ajenos_hoy=lambda d: [], posiciones_propias=lambda: list(abiertas), posiciones_propias_todas=lambda: list(abiertas),
        perdidas_seguidas_hoy=lambda d: racha, perdidas_simbolo_hoy=lambda *a: 0, riesgo_abierto_usd=lambda: 0.0,
        abrir=lambda lado, vol, d_sl, d_tp, comentario="": lotes.append(vol) or {"ticket": 1, "deal": 1, "precio": precio, "volumen": vol, "sl": precio - 500, "tp": precio + 6000})
    s = Settings(modo="demo", symbol="BTCUSD", simbolos=["BTCUSD"], agil=False, hora_inicio=0, hora_fin=23, data_dir=tmp_path, log_dir=tmp_path,
                 max_perdidas_seguidas=0, stop_diario_pct=0.0, max_riesgo_abierto_pct=0.0, **ajustes)
    est = Estado(tmp_path / "e.json")
    for clave, v in (registro or {}).items():
        est[clave] = v
    fila = runner.ciclo(s, mt, SimpleNamespace(enviar=lambda *a, **k: None), est, ahora=ahora, pausa_visual=0.0)
    if abiertas:
        return lotes, fila, est
    assert lotes, fila.get("motivo_ejecucion")
    return lotes[0]


@pytest.mark.parametrize("d1,balance,racha,ajustes,lotes", [
    (_dias(0.01), 80_000, 0, {}, 0.16),                              # calma: 0,10 % de 80.000 con stop de 500
    (_dias(0.05), 80_000, 0, {}, 0.08),                              # agitado: la mitad
    (_dias(0.05), 80_000, 0, {"vol_recorte": False}, 0.16),          # apagado: como siempre
    (_dias(0.05), 80_000, 2, {}, 0.04),                              # se suma a la defensa por racha
    (_dias(0.05).tail(80), 80_000, 0, {}, 0.16),                     # poca historia: no recorta
    (_dias(0.05), 6_000, 0, {}, 0.01),                               # cuenta pequeña: lote mínimo, la operación no se pierde
])
def test_el_lote_que_sale_a_mt5(tmp_path, monkeypatch, d1, balance, racha, ajustes, lotes):
    assert _abre(tmp_path, monkeypatch, d1, float(balance), racha, **ajustes) == pytest.approx(lotes)


def test_si_fallan_las_velas_diarias_se_opera_con_el_riesgo_de_siempre():
    def velas(*a, **k): raise RuntimeError("sin datos")
    assert runner._peso_volatilidad(SimpleNamespace(velas=velas), "BTCUSD") == 1.0
