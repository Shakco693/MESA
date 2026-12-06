"""Noticias y Sentimiento para los 4 instrumentos (sin red: datos de prueba)."""
from datetime import datetime, timedelta, timezone

from mesa import news, sentiment
from mesa.consenso import votos

AHORA = datetime(2026, 12, 9, 18, 30, tzinfo=timezone.utc)


def _ev(mins, divisa="USD", impacto="High", titulo="Federal Funds Rate"):
    return {"titulo": titulo, "divisa": divisa, "impacto": impacto, "fecha": AHORA + timedelta(minutes=mins)}


def test_calendario_veta_60_antes_y_30_despues_solo_divisas_del_instrumento():
    assert news.impacto_calendario([_ev(45)], "GOLD", AHORA)[0]
    assert news.impacto_calendario([_ev(-20)], "US100Cash", AHORA)[0]
    assert not news.impacto_calendario([_ev(90)], "GOLD", AHORA)[0]
    assert not news.impacto_calendario([_ev(-40)], "GOLD", AHORA)[0]
    assert not news.impacto_calendario([_ev(10, impacto="Medium")], "GOLD", AHORA)[0]
    assert news.impacto_calendario([_ev(10, divisa="EUR", titulo="Main Refinancing Rate")], "EURUSD", AHORA)[0]
    assert not news.impacto_calendario([_ev(10, divisa="EUR")], "US100Cash", AHORA)[0]
    assert not news.impacto_calendario([_ev(10, divisa="AUD")], "EURUSD", AHORA)[0]


def test_sesgo_por_reglas_y_dolar_inverso_en_eurusd():
    T = lambda s: news.Titular(s, "x", AHORA)  # noqa: E731
    s, _ = news.sesgo_por_reglas([T("Gold rises to record high"), T("Gold climbs as yields drop")], "GOLD")
    assert s > 0
    s, _ = news.sesgo_por_reglas([T("Dollar jumps after strong payrolls")], "EURUSD")
    assert s < 0
    s, r = news.sesgo_por_reglas([T("Nasdaq earnings preview")], "US100Cash")
    assert s == 0 and "ningún" in r


def test_rss_fecha_formato_investing():
    xml = "<rss><channel><item><title>Gold edges up</title><pubDate>2026-12-05 13:18:22</pubDate></item></channel></rss>"
    t = news.parse_rss(xml, "Investing")
    assert len(t) == 1 and t[0].fecha == datetime(2026, 12, 5, 13, 18, 22, tzinfo=timezone.utc)


def test_sentimiento_por_instrumento(monkeypatch):
    monkeypatch.setattr(sentiment, "vix", lambda mt: (32.0, "VIX 32"))
    monkeypatch.setattr(sentiment, "tendencia_dolar", lambda mt: (1, "USDX alcista"))
    mt = object()
    assert sentiment.analizar(None, "US100Cash", mt).voto == 1          # miedo extremo: contrario
    assert sentiment.analizar(None, "GOLD", mt).voto == 1               # refugio
    assert sentiment.analizar(None, "EURUSD", mt).voto == -1            # dólar fuerte
    monkeypatch.setattr(sentiment, "vix", lambda mt: (18.0, "VIX 18"))
    assert sentiment.analizar(None, "GOLD", mt).voto == -1              # dólar fuerte pesa sobre el oro
    assert sentiment.analizar(None, "US100Cash", mt).voto == 0
    i = sentiment.analizar(None, "EURUSD", None)                        # sin MT5: lo dice, no inventa
    assert i.voto == 0 and any("sin conexión" in v for _, v in i.indicadores)


def test_consenso_usa_el_voto_del_sentimiento_del_instrumento():
    from tests.test_consenso import G, R
    vs = votos(R(), G(), 0.0, None, None, sent=(-1, "dólar fuerte"))
    s = [v for v in vs if v.agente == "Sentimiento"]
    assert len(s) == 1 and s[0].lado == -1 and s[0].puntos == 10 and "dólar" in s[0].razon
    assert sum(v.puntos for v in vs) == 100


def test_alerta_macro_no_salta_por_otros_bancos_centrales():
    T = lambda s: news.Titular(s, "FXStreet", AHORA - timedelta(minutes=10))  # noqa: E731
    assert not news.impacto_por_reglas([T("Australian Dollar flatlines as traders await RBA rate decision")], 2, AHORA, "EURUSD")[0]
    assert news.impacto_por_reglas([T("ECB rate decision: Lagarde signals cut")], 2, AHORA, "EURUSD")[0]
    assert news.impacto_por_reglas([T("FOMC holds rates steady")], 2, AHORA, "GOLD")[0]
