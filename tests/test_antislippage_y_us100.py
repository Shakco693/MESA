"""Tests para desactivacion de RUPTURA_M15 en US100Cash y guardia anti-slippage adverso."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pandas as pd

from mesa import estrategia_agil as agil, runner as run_mod
from mesa.config import Settings
from mesa.journal import Estado


def _mk_h1(n: int = 80, trend: int = 1, base: float = 27000.0, step: float = 15.0) -> pd.DataFrame:
    idx = pd.date_range("2026-12-20 00:00", periods=n, freq="1h", tz="UTC")
    closes = [base + trend * step * i for i in range(n)]
    opens = [c - trend * step * 0.6 for c in closes]
    highs = [max(o, c) + step * 0.4 for o, c in zip(opens, closes)]
    lows = [min(o, c) - step * 0.4 for o, c in zip(opens, closes)]
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)


def _mk_m15_ruptura(n: int = 80, trend: int = 1, base: float = 27800.0, step: float = 4.0) -> pd.DataFrame:
    idx = pd.date_range("2026-12-26 00:00", periods=n, freq="15min", tz="UTC")
    closes = [base + trend * step * 0.1 * i for i in range(n)]
    opens = [c - trend * step * 0.05 for c in closes]
    highs = [max(o, c) + step * 0.3 for o, c in zip(opens, closes)]
    lows = [min(o, c) - step * 0.3 for o, c in zip(opens, closes)]
    df = pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)
    if trend > 0:
        prev_hi = float(df["high"].iloc[-11:-1].max())
        df.iloc[-1, df.columns.get_loc("open")] = prev_hi - step * 0.1
        df.iloc[-1, df.columns.get_loc("low")] = prev_hi - step * 0.2
        df.iloc[-1, df.columns.get_loc("close")] = prev_hi + step * 0.9
        df.iloc[-1, df.columns.get_loc("high")] = prev_hi + step * 1.0
    else:
        prev_lo = float(df["low"].iloc[-11:-1].min())
        df.iloc[-1, df.columns.get_loc("open")] = prev_lo + step * 0.1
        df.iloc[-1, df.columns.get_loc("high")] = prev_lo + step * 0.2
        df.iloc[-1, df.columns.get_loc("close")] = prev_lo - step * 0.9
        df.iloc[-1, df.columns.get_loc("low")] = prev_lo - step * 1.0
    return df


def _mk_m15_pullback(n: int = 80, trend: int = 1, base: float = 27800.0, step: float = 4.0) -> pd.DataFrame:
    idx = pd.date_range("2026-12-26 00:00", periods=n, freq="15min", tz="UTC")
    closes = [base + trend * step * 0.35 * i for i in range(n)]
    opens = [c - trend * step * 0.25 for c in closes]
    highs = [max(o, c) + step * 0.35 for o, c in zip(opens, closes)]
    lows = [min(o, c) - step * 0.35 for o, c in zip(opens, closes)]
    df = pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)
    ema20 = float(df["close"].ewm(span=20, adjust=False).mean().iloc[-2])
    if trend > 0:
        df.iloc[-3, df.columns.get_loc("high")] = df["high"].iloc[-3] + step * 6.0
        df.iloc[-1, df.columns.get_loc("open")] = ema20 - step * 0.05
        df.iloc[-1, df.columns.get_loc("low")] = ema20 - step * 0.30
        df.iloc[-1, df.columns.get_loc("close")] = ema20 + step * 1.1
        df.iloc[-1, df.columns.get_loc("high")] = ema20 + step * 1.25
    else:
        df.iloc[-3, df.columns.get_loc("low")] = df["low"].iloc[-3] - step * 6.0
        df.iloc[-1, df.columns.get_loc("open")] = ema20 + step * 0.05
        df.iloc[-1, df.columns.get_loc("high")] = ema20 + step * 0.30
        df.iloc[-1, df.columns.get_loc("close")] = ema20 - step * 1.1
        df.iloc[-1, df.columns.get_loc("low")] = ema20 - step * 1.25
    return df


def test_us100_agil_permite_pullback_y_bloquea_ruptura():
    h1 = _mk_h1(trend=1, base=27000.0, step=15.0)
    # RUPTURA_M15 en US100Cash debe bloquearse
    m15_rup = _mk_m15_ruptura(trend=1, base=float(h1["close"].iloc[-1]), step=4.0)
    sig_rup, mot_rup = agil.evaluar(
        m15_rup, h1, float(m15_rup["close"].iloc[-1]), 1.5, "US100Cash", set(),
        us100_bloqueo_horas_utc=(), tend_h1=1, tend_h4=1,
    )
    assert sig_rup is None
    assert "RUPTURA_M15 bloqueada" in mot_rup

    # PULLBACK_M15 en US100Cash sigue activo
    m15_pb = _mk_m15_pullback(trend=1, base=float(h1["close"].iloc[-1]), step=4.0)
    sig_pb, mot_pb = agil.evaluar(
        m15_pb, h1, float(m15_pb["close"].iloc[-1]), 1.5, "US100Cash", set(),
        us100_bloqueo_horas_utc=(), tend_h1=1, tend_h4=1,
    )
    assert sig_pb is not None and sig_pb.patron == "PULLBACK_M15" and sig_pb.lado == 1, mot_pb


def test_antislippage_bloquea_desviacion_adversa_y_permite_favorable_y_spread():
    # Caso real ETHUSD #658568748 (VENTA): señal 1542.15 vs vivo 1535.98, dist_sl 13.08 -> 47% > 25% (bloqueado)
    ok_eth, mot_eth = agil.verificar_anti_salto_ejecucion(
        lado=-1, precio_senal=1542.15, precio_ejec=1535.98, dist_sl=13.08, max_salto_r=0.25, spread_usd=2.0
    )
    assert ok_eth is False
    assert "desviacion precio señal->vivo" in mot_eth and "47%" in mot_eth

    # Desviacion FAVORABLE en VENTA (precio reboto ARRIBA de la señal -> mejor fill): SIEMPRE permitida
    ok_fav_sell, mot_fav_sell = agil.verificar_anti_salto_ejecucion(
        lado=-1, precio_senal=1542.15, precio_ejec=1550.00, dist_sl=13.08, max_salto_r=0.25, spread_usd=2.0
    )
    assert ok_fav_sell is True and mot_fav_sell == ""

    # Desviacion FAVORABLE en COMPRA (Ask mas bajo que señal -> mejor fill): SIEMPRE permitida
    ok_fav_buy, mot_fav_buy = agil.verificar_anti_salto_ejecucion(
        lado=1, precio_senal=27814.67, precio_ejec=27760.00, dist_sl=117.34, max_salto_r=0.25, spread_usd=2.0
    )
    assert ok_fav_buy is True and mot_fav_buy == ""

    # COMPRA con spread normal (Ask = señal + spread, 0 movimiento adverso real): permitida
    ok_spr, mot_spr = agil.verificar_anti_salto_ejecucion(
        lado=1, precio_senal=1542.15, precio_ejec=1546.15, dist_sl=13.08, max_salto_r=0.25, spread_usd=4.0
    )
    assert ok_spr is True and mot_spr == ""

    # COMPRA con deriva adversa real > 25% tras descontar spread: bloqueada
    ok_adv_buy, mot_adv_buy = agil.verificar_anti_salto_ejecucion(
        lado=1, precio_senal=27814.67, precio_ejec=27850.00, dist_sl=117.34, max_salto_r=0.25, spread_usd=2.0
    )
    assert ok_adv_buy is False and "desviacion precio señal->vivo" in mot_adv_buy


def test_runner_bloquea_por_desviacion_adversa_y_permite_fill_favorable(tmp_path, monkeypatch):
    monkeypatch.setattr("mesa.runner.AGIL_SIMBOLOS_DESACTIVADOS", ())   # aquí ETHUSD es solo el ejemplo (ADR-0029)
    from mesa.news import InformeNoticias
    from mesa.sentiment import InformeSentimiento

    h1 = _mk_h1(trend=1, base=1500.0, step=1.5)
    h4 = _mk_h1(trend=1, base=1450.0, step=2.0)
    d1 = _mk_h1(trend=1, base=1300.0, step=5.0)
    m15 = _mk_m15_pullback(trend=1, base=float(h1["close"].iloc[-1]), step=0.6)
    cierre_bid = float(m15["close"].iloc[-1])
    t_vela = m15.index[-1]
    ahora = (t_vela - timedelta(hours=2) + timedelta(minutes=15, seconds=5)).to_pydatetime()

    monkeypatch.setattr(run_mod.news, "calendario_cacheado", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod.news, "analizar", lambda *_a, **_k: InformeNoticias(resumen="ok", simbolo="ETHUSD"))
    monkeypatch.setattr(run_mod.sentiment, "analizar", lambda *_a, **_k: InformeSentimiento(resumen="ok", simbolo="ETHUSD", indicadores=[]))
    monkeypatch.setattr(run_mod.f2, "calcular", lambda *_a, **_k: SimpleNamespace(senal=0, motivo=lambda: "sin senal", vigente=False, dia=ahora, atr=10.0, cierre=1500.0))

    def _correr(ticks_seq: list[tuple[float, float]], tag: str):
        opened = []
        idx = {"i": 0}
        class FakeMT:
            symbol = "ETHUSD"
            def velas(self, tf, n):
                return {"M15": m15, "H1": h1, "H4": h4, "D1": d1}[tf]
            def spread_usd(self): return 1.0
            def dia_servidor(self): return ahora.date()
            def mercado_abierto(self): return True
            def es_demo(self): return True
            def info(self):
                return SimpleNamespace(digits=2, trade_tick_value=0.01, trade_tick_size=0.01,
                                       volume_min=0.01, volume_step=0.01, volume_max=1000.0)
            def cuenta(self): return SimpleNamespace(balance=80_000.0, equity=80_000.0)
            def tick(self):
                i = min(idx["i"], len(ticks_seq) - 1)
                idx["i"] += 1
                b, a = ticks_seq[i]
                return SimpleNamespace(bid=b, ask=a)
            def resumen_dia(self, _d, simbolo=None): return {"ops_hoy": 0, "pnl_hoy": 0.0, "balance_inicio_dia": 80_000.0}
            def cierres_ajenos_hoy(self, _d): return []
            def posiciones_propias(self): return []
            def posiciones_propias_todas(self): return []
            def perdidas_seguidas_hoy(self, _d): return 0
            def perdidas_simbolo_hoy(self, _d, _sym=None): return 0
            def riesgo_abierto_usd(self): return 0.0
            def abrir(self, lado, vol, d_sl, d_tp, comentario=""):
                opened.append((lado, vol))
                return {"ticket": 777, "deal": 1, "precio": cierre_bid + 1.0, "volumen": vol, "sl": 1400.0, "tp": 1700.0}

        s = Settings(
            modo="demo", symbol="ETHUSD", simbolos=["ETHUSD"], agil=True, ciclo_seg=30,
            hora_inicio=0, hora_fin=23, data_dir=tmp_path / tag, log_dir=tmp_path / tag,
            max_posiciones=0, max_ops_dia=0, max_posiciones_global=0, max_ops_dia_global=0,
            max_perdidas_seguidas=3, max_perdidas_simbolo_dia=2, racha_riesgo_mitad=2,
            stop_diario_pct=0.0, max_riesgo_abierto_pct=0.0, min_sl_spreads=0.0,
            max_mov_atr=0.25, max_desviacion_r=0.25, agil_max_salto_ejecucion_r=0.25,
            agil_riesgo_estandar_pct=0.15, agil_riesgo_aplus_pct=0.25,
        )
        s.data_dir.mkdir(parents=True, exist_ok=True)
        est = Estado(s.data_dir / "st.json")
        tg = SimpleNamespace(enviar=lambda *_a, **_k: None)
        fila = run_mod.ciclo(s, FakeMT(), tg, est, ahora=ahora, pausa_visual=0.0)
        return opened, fila

    # 1) Tick adverso justo antes de abrir (+20 USD sobre cierre_bid): bloqueado
    opened_blk, fila_blk = _correr(
        [(cierre_bid, cierre_bid + 1.0), (cierre_bid, cierre_bid + 1.0), (cierre_bid + 19.0, cierre_bid + 20.0)],
        "adv",
    )
    assert opened_blk == []
    assert "desviacion precio señal->vivo" in str(fila_blk.get("motivo_ejecucion", ""))

    # 2) Tick favorable justo antes de abrir (-5 USD bajo cierre_bid): ejecutado
    opened_ok, fila_ok = _correr(
        [(cierre_bid, cierre_bid + 1.0), (cierre_bid, cierre_bid + 1.0), (cierre_bid - 6.0, cierre_bid - 5.0)],
        "fav",
    )
    assert len(opened_ok) == 1 and opened_ok[0][0] == 1
    assert fila_ok.get("ejecutada") is True
