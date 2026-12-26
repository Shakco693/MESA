"""Pruebas unitarias para ORB_LON_GOLD, desactivacion de AGIL en GOLD y vela viva en datos_grafico."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from mesa import atribucion, estrategia_orb_gold as orb, runner, senal as sn
from mesa.config import Settings
from mesa.runner import Estado
from mesa.strategy import Propuesta


def _h1_gold_orb(
    hora_ultima_utc: int = 8,
    n_asia: int = 7,
    cierre_ultimo: float = 4065.0,
    asian_high: float = 4060.0,
    asian_low: float = 4045.0,
    base_ema: float = 4000.0,
    tz_server: ZoneInfo | None = None,
) -> pd.DataFrame:
    """Genera 140 velas H1 previas + velas asiaticas del dia + vela final a hora_ultima_utc."""
    dia = datetime(2026, 12, 22, 0, 0, tzinfo=timezone.utc)
    # 140 velas previas antes del dia actual
    prev_times = [dia - timedelta(hours=140 - i) for i in range(140)]
    rows = []
    for i, t in enumerate(prev_times):
        p = base_ema + i * 0.35
        rows.append((t, p - 1.5, p + 3.0, p - 3.0, p))

    # Velas asiaticas del dia (00..n_asia-1 UTC)
    for h in range(n_asia):
        t = dia + timedelta(hours=h)
        hi = asian_high if h == n_asia - 1 else asian_high - 2.0
        lo = asian_low if h == 0 else asian_low + 2.0
        op = (asian_high + asian_low) / 2.0
        cl = op + 1.0
        rows.append((t, op, hi, lo, cl))

    # Velas intermedias entre n_asia y hora_ultima_utc (si aplica)
    for h in range(max(n_asia, 7), hora_ultima_utc):
        t = dia + timedelta(hours=h)
        op = asian_high - 3.0
        rows.append((t, op, asian_high - 0.5, asian_low + 1.0, op + 0.5))

    # Vela final cerrada a hora_ultima_utc
    t_fin = dia + timedelta(hours=hora_ultima_utc)
    rows.append((t_fin, asian_high - 1.0, cierre_ultimo + 1.5, asian_high - 2.0, cierre_ultimo))

    idx = pd.DatetimeIndex([r[0] for r in rows])
    if tz_server is not None:
        idx = idx.tz_convert(tz_server).tz_localize(None)
    else:
        idx = idx.tz_localize(None)
    return pd.DataFrame(
        {
            "open": [r[1] for r in rows],
            "high": [r[2] for r in rows],
            "low": [r[3] for r in rows],
            "close": [r[4] for r in rows],
        },
        index=idx,
    )


def test_orb_solo_gold():
    df = _h1_gold_orb()
    assert orb.simbolo_activo("GOLD") is True
    assert orb.simbolo_activo("BTCUSD") is False
    assert orb.simbolo_activo("ETHUSD") is False
    sig, mot = orb.evaluar(df, 0.55, "BTCUSD")
    assert sig is None and "fuera de ORB_LON_GOLD" in mot


def test_orb_ruptura_londres_valida_y_parametros():
    df = _h1_gold_orb(hora_ultima_utc=8, n_asia=7, cierre_ultimo=4064.0, asian_high=4060.0)
    sig, mot = orb.evaluar(df, 0.55, "GOLD")
    assert sig is not None, mot
    assert sig.lado == 1
    assert sig.fecha_utc == "2026-12-22"
    assert sig.velas_asia == 7
    assert sig.asian_high == pytest.approx(4060.0)
    assert sig.dist_sl == pytest.approx(1.5 * sig.atr)
    assert sig.stop == pytest.approx(sig.entrada - sig.dist_sl)
    assert sig.tp == pytest.approx(sig.entrada + 12.0 * sig.dist_sl)


def test_orb_respeta_tz_server_xm():
    tz_xm = ZoneInfo("Europe/Athens")
    # 08:00 UTC = 10:00 EET (invierno dic) -> valido en ventana Londres 07-11 UTC
    df_ok = _h1_gold_orb(hora_ultima_utc=8, tz_server=tz_xm)
    sig_ok, mot_ok = orb.evaluar(df_ok, 0.55, "GOLD", tz_velas=tz_xm)
    assert sig_ok is not None, mot_ok

    # 12:00 UTC = 14:00 EET -> fuera de ventana Londres
    df_out = _h1_gold_orb(hora_ultima_utc=12, tz_server=tz_xm)
    sig_out, mot_out = orb.evaluar(df_out, 0.55, "GOLD", tz_velas=tz_xm)
    assert sig_out is None and "fuera de ventana Londres" in mot_out


def test_orb_requiere_min_4_velas_asia():
    df = _h1_gold_orb(hora_ultima_utc=7, n_asia=3, cierre_ultimo=4064.0)
    sig, mot = orb.evaluar(df, 0.55, "GOLD")
    assert sig is None and "rango asiatico incompleto" in mot


def test_orb_bloquea_contra_ema_y_anti_chase_y_spread():
    # Contra EMA100 (base muy alta)
    df_ema = _h1_gold_orb(hora_ultima_utc=8, cierre_ultimo=4064.0, base_ema=4500.0)
    sig_e, mot_e = orb.evaluar(df_ema, 0.55, "GOLD")
    assert sig_e is None and "EMA100" in mot_e

    # Anti-chase (> 2.0 ATR sobre asian_high)
    df_ch = _h1_gold_orb(hora_ultima_utc=8, cierre_ultimo=4090.0, asian_high=4060.0)
    sig_c, mot_c = orb.evaluar(df_ch, 0.55, "GOLD")
    assert sig_c is None and "anti-chase" in mot_c

    # Spread exagerado (dist_sl < 4.0 * spread)
    df_sp = _h1_gold_orb(hora_ultima_utc=8, cierre_ultimo=4064.0)
    sig_s, mot_s = orb.evaluar(df_sp, 5.0, "GOLD")
    assert sig_s is None and "SL insuficiente vs spread" in mot_s


def test_orb_una_senal_por_dia_utc():
    df = _h1_gold_orb(hora_ultima_utc=8, cierre_ultimo=4064.0)
    sig, _ = orb.evaluar(df, 0.55, "GOLD")
    assert sig is not None
    sig2, mot2 = orb.evaluar(df, 0.55, "GOLD", usadas={f"GOLD|{sig.fecha_utc}"})
    assert sig2 is None and "1 trade/dia" in mot2


def test_orb_gestion_be_trail_y_max_hold_24h():
    p = orb.ParamsORB()
    # Antes de +1.5R no activa BE
    nsl0, ev0 = orb.calcular_stop_gestion(4060.0, 1, 10.0, 15.0, 4045.0, 4075.0, p)
    assert nsl0 is None and ev0 == ""

    # En +1.5R (+22.5) activa BE con colchon +0.10R (+1.5)
    nsl1, ev1 = orb.calcular_stop_gestion(4060.0, 1, 10.0, 15.0, 4045.0, 4082.5, p)
    assert ev1 == "BE" and nsl1 == pytest.approx(4061.5)

    # Trailing 6.0 ATR (60.0) supera BE cuando precio sube a 4130 -> 4130 - 60 = 4070
    nsl2, ev2 = orb.calcular_stop_gestion(4060.0, 1, 10.0, 15.0, 4061.5, 4130.0, p)
    assert "TRAIL" in ev2 and nsl2 == pytest.approx(4070.0)

    # Monotonico: no retrocede
    nsl3, ev3 = orb.calcular_stop_gestion(4060.0, 1, 10.0, 15.0, 4070.0, 4110.0, p)
    assert nsl3 is None

    # Max hold 24h
    t0 = datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc)
    assert orb.expiro_tiempo(t0, t0 + timedelta(hours=23, minutes=59), p) is False
    assert orb.expiro_tiempo(t0, t0 + timedelta(hours=24), p) is True


def test_orb_atribucion_y_edad_maxima():
    assert atribucion.clasificar_estrategia(comentario="mesa_orb") == "ORB_LON_GOLD"
    assert atribucion.clasificar_estrategia(estrategia="ORB_LON_GOLD") == "ORB_LON_GOLD"
    s = Settings()
    assert sn.edad_maxima_seg(s, "ORB_LON_GOLD") == pytest.approx(900.0)
    assert orb.FAMILIA in runner.FAMILIAS_SIN_VETO_DE_TENDENCIA


def test_agil_desactivada_en_gold_pero_no_en_btcusd(tmp_path):
    s = Settings(agil=True, data_dir=tmp_path)
    est = Estado(tmp_path / "state.json")
    prop0 = Propuesta("ESPERAR", 0, 0, 0, 0, 0, [], [], [])
    fila = {}
    mt_gold = SimpleNamespace(symbol="GOLD")
    r = SimpleNamespace(precio=4060.0, atr=10.0, tend_h1=1, tend_h4=1, reg_h4=1)
    p_out, orig_out, _ = runner._agil_en_esceptico(s, mt_gold, est, None, r, prop0, "ESPERAR", "", 0.55, fila)
    assert p_out.accion == "ESPERAR" and orig_out == "ESPERAR"
    assert "DESACTIVADA en GOLD" in fila.get("agil", "")
    assert "GOLD" in runner.AGIL_SIMBOLOS_DESACTIVADOS
    assert "BTCUSD" not in runner.AGIL_SIMBOLOS_DESACTIVADOS


def test_datos_grafico_incluye_vela_viva_sin_tocar_cerradas():
    llamadas = []

    class FakeMT:
        symbol = "BTCUSD"

        def info(self):
            return SimpleNamespace(digits=2)

        def velas(self, tf: str, n: int, incluir_actual: bool = False):
            llamadas.append((tf, n, incluir_actual))
            step = {"M15": 15, "H1": 60, "H4": 240}[tf]
            base = datetime(2026, 12, 26, 10, 0)
            if incluir_actual:
                t_live = base + timedelta(minutes=step * 90)
                return pd.DataFrame(
                    {"open": [50100.0], "high": [50150.0], "low": [50080.0], "close": [50140.0]},
                    index=pd.DatetimeIndex([t_live]),
                )
            times = [base + timedelta(minutes=step * i) for i in range(90)]
            vals = [50000.0 + i for i in range(90)]
            return pd.DataFrame(
                {"open": vals, "high": [v + 10 for v in vals], "low": [v - 10 for v in vals], "close": vals},
                index=pd.DatetimeIndex(times),
            )

    out = runner.datos_grafico(FakeMT(), n=50)
    # Verifica que pidio cerradas (incluir_actual=False) y luego la vela viva (incluir_actual=True) para H4/H1/M15
    for tf in ("H4", "H1", "M15"):
        assert any(c[0] == tf and c[2] is False for c in llamadas)
        assert any(c[0] == tf and c[1] == 1 and c[2] is True for c in llamadas)
        velas = out[tf]["velas"]
        assert len(velas) == 50
        # La ultima vela debe ser la vela viva (close 50140.0)
        assert velas[-1][4] == pytest.approx(50140.0)
