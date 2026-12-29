"""Filtro ADX H1 agotado: solo compras PULLBACK_M15 de US100Cash."""
import pandas as pd
import pytest

from mesa import estrategia_agil as agil

MOTIVO = "US100 PULLBACK: tendencia H1 agotándose"


def _mk_h1(n: int = 80, trend: int = 1, base: float = 27000.0, step: float = 15.0) -> pd.DataFrame:
    idx = pd.date_range("2026-12-20 00:00", periods=n, freq="1h", tz="UTC")
    closes = [base + trend * step * i for i in range(n)]
    opens = [c - trend * step * 0.6 for c in closes]
    highs = [max(o, c) + step * 0.4 for o, c in zip(opens, closes)]
    lows = [min(o, c) - step * 0.4 for o, c in zip(opens, closes)]
    return pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=idx)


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



def _datos():
    h1 = _mk_h1(trend=1, base=27000.0, step=15.0)
    m15 = _mk_m15_pullback(trend=1, base=float(h1["close"].iloc[-1]), step=4.0)
    m15.index = pd.date_range(end="2026-12-26 15:00", periods=len(m15), freq="15min", tz="UTC")
    return m15, h1


def _adx(monkeypatch, actual, previo, largo=None):
    def fake(df, n=14):
        valores = pd.Series([20.0] * len(df), index=df.index, dtype=float)
        valores.iloc[-1] = actual
        valores.iloc[-5] = previo
        if largo is not None:
            return valores.tail(largo) if largo else valores.iloc[:0]
        return valores
    monkeypatch.setattr(agil, "calc_adx", fake)


def _eval(sym="US100Cash", datos=None, fn=None):
    m15, h1 = datos if datos is not None else _datos()
    fn = fn or agil.evaluar
    return fn(m15, h1, float(m15["close"].iloc[-1]), 1.5, sym, set(), tend_h1=1, tend_h4=1)


def _es_compra_pullback(sig, mot):
    assert sig is not None and sig.lado == 1 and sig.patron == "PULLBACK_M15", mot


@pytest.mark.parametrize("sym", ["US100Cash", "us100cash"])
def test_bloquea_us100_compra_pullback_adx_bajo_y_cayendo(monkeypatch, sym):
    _adx(monkeypatch, 16.68, 18.55)
    sig, mot = _eval(sym)
    assert sig is None
    assert mot == "US100 PULLBACK: tendencia H1 agotándose (ADX 16.7<20 y cayendo)"


@pytest.mark.parametrize("actual,previo", [(32.0, 38.0), (20.0, 22.0)])
def test_permite_adx_alto_aunque_caiga(monkeypatch, actual, previo):
    _adx(monkeypatch, actual, previo)
    _es_compra_pullback(*_eval())


@pytest.mark.parametrize("actual,previo", [(16.0, 14.0), (16.0, 16.0)])
def test_permite_adx_bajo_si_no_cae(monkeypatch, actual, previo):
    _adx(monkeypatch, actual, previo)
    _es_compra_pullback(*_eval())


@pytest.mark.parametrize("sym", ["GOLD", "BTCUSD", "ETHUSD"])
def test_otros_simbolos_no_afectados(monkeypatch, sym):
    _adx(monkeypatch, 16.68, 18.55)
    _es_compra_pullback(*_eval(sym))


def _girar(df):
    out = df.copy()
    eje = 2 * float(df["close"].iloc[0])
    out["open"] = eje - df["open"]
    out["close"] = eje - df["close"]
    out["high"] = eje - df["low"]
    out["low"] = eje - df["high"]
    return out


def test_otros_patrones_us100_no_afectados(monkeypatch):
    m15, h1 = _datos()
    venta = (_girar(m15), _girar(h1))
    ruptura = m15.copy()
    ultimo = float(ruptura["high"].iloc[-11:-1].max())
    ruptura.iloc[-1, ruptura.columns.get_loc("open")] = ultimo - 0.4
    ruptura.iloc[-1, ruptura.columns.get_loc("low")] = ultimo - 0.8
    ruptura.iloc[-1, ruptura.columns.get_loc("close")] = ultimo + 3.6
    ruptura.iloc[-1, ruptura.columns.get_loc("high")] = ultimo + 4.0

    _adx(monkeypatch, 30.0, 25.0)
    antes = [_eval("US100Cash", d) for d in (venta, (ruptura, h1))]
    _adx(monkeypatch, 16.68, 18.55)
    for d, (_, mot_antes) in zip((venta, (ruptura, h1)), antes):
        _, mot = _eval("US100Cash", d)
        assert MOTIVO not in mot
        assert mot == mot_antes


@pytest.mark.parametrize("actual,previo", [
    (float("nan"), 18.55), (16.68, float("nan")),
    (16.68, float("inf")), (float("-inf"), 18.55),
])
def test_no_bloquea_con_adx_invalido(monkeypatch, actual, previo):
    _adx(monkeypatch, actual, previo)
    _es_compra_pullback(*_eval())


def test_no_bloquea_con_serie_adx_insuficiente(monkeypatch):
    _adx(monkeypatch, 30.0, 35.0)
    original = agil.calc_adx
    llamadas = []

    def corto(df, n=14):
        llamadas.append(1)
        if len(llamadas) == 1:
            return original(df, n)
        return pd.Series([18.0, 16.0])

    monkeypatch.setattr(agil, "calc_adx", corto)
    _es_compra_pullback(*_eval())
    assert len(llamadas) == 2


@pytest.mark.parametrize("actual,previo,bloquea", [(16.68, 18.55, True), (34.0, 36.0, False), (16.0, 14.0, False)])
def test_sesion_asiatica_aplica_el_mismo_filtro(monkeypatch, actual, previo, bloquea):
    m15, h1 = _datos()
    m15.index = pd.date_range(end="2026-12-26 05:00", periods=len(m15), freq="15min", tz="UTC")
    _adx(monkeypatch, actual, previo)
    sig, mot = _eval(datos=(m15, h1))
    if bloquea:
        assert sig is None
        _, mot_base = _eval(datos=(m15, h1), fn=lambda *a, **k: agil._evaluar_base(*a, **k, us100_bloqueo_horas_utc=()))
        assert MOTIVO in mot_base
    else:
        _es_compra_pullback(sig, mot)


def test_adx_real_tendencia_fuerte_permite_compra():
    _es_compra_pullback(*_eval())
