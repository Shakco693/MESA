"""Noticias y Sentimiento para los 4 instrumentos (sin red: datos de prueba)."""
from datetime import datetime, timedelta, timezone

from mesa import consenso, news, sentiment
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
    s, _ = news.sesgo_por_reglas([T("Dollar jumps after strong payrolls"), T("Euro slides as ECB turns cautious")], "EURUSD")
    assert s < 0
    s, r = news.sesgo_por_reglas([T("U.S. stock index futures rise on Nvidia relief")], "US100Cash")
    assert s == 0 and "mínimo" in r            # un solo titular no vota
    s, r = news.sesgo_por_reglas([T("Nasdaq earnings preview")], "US100Cash")
    assert s == 0 and "ningún" in r


def test_rss_fecha_formato_investing():
    xml = "<rss><channel><item><title>Gold edges up</title><pubDate>2026-12-05 13:18:22</pubDate></item></channel></rss>"
    t = news.parse_rss(xml, "Investing")
    assert len(t) == 1 and t[0].fecha == datetime(2026, 12, 5, 13, 18, 22, tzinfo=timezone.utc)


def test_sentimiento_por_instrumento(monkeypatch):
    monkeypatch.setattr(sentiment, "vix", lambda mt: (32.0, "VIX 32"))
    monkeypatch.setattr(sentiment, "tendencia_dolar", lambda mt: (1, "USDX alcista"))
    monkeypatch.setattr(sentiment, "tendencia_vix", lambda mt: (0, "VIX H4 neutral"))
    mt = object()
    assert sentiment.analizar(None, "US100Cash", mt).voto == 1          # miedo extremo: contrario
    assert sentiment.analizar(None, "GOLD", mt).voto == 1               # refugio
    assert sentiment.analizar(None, "EURUSD", mt).voto == -1            # dólar fuerte
    monkeypatch.setattr(sentiment, "vix", lambda mt: (18.0, "VIX 18"))
    assert sentiment.analizar(None, "GOLD", mt).voto == -1              # dólar fuerte pesa sobre el oro
    assert sentiment.analizar(None, "US100Cash", mt).voto == 0          # VIX ni extremo ni con tendencia
    i = sentiment.analizar(None, "EURUSD", None)                        # sin MT5: lo dice, no inventa
    assert i.voto == 0 and any("sin conexión" in v for _, v in i.indicadores)


# ---------------------------------------------------------------- Nasdaq: el voto que faltaba
# El NIVEL del VIX solo dice algo en los extremos (≥30 o ≤13) y ahí pasa poco tiempo, así que el voto de
# Sentimiento del Nasdaq era 0 casi siempre. Sin esos 10 puntos su consenso no podía pasar de
# 10+15+10 (Radar) + 20 (estructura) + 10 (noticias) = 65, por debajo del mínimo de 70: no podía operar nunca.
def test_nasdaq_fuera_de_los_extremos_vota_con_la_tendencia_del_vix(monkeypatch):
    monkeypatch.setattr(sentiment, "vix", lambda mt: (20.8, "VIX 20.8"))
    monkeypatch.setattr(sentiment, "tendencia_vix", lambda mt: (1, "VIX H4 alcista"))
    i = sentiment.analizar(None, "US100Cash", object())
    assert i.voto == -1 and "miedo creciente" in i.voto_razon           # miedo al alza pesa sobre las acciones
    monkeypatch.setattr(sentiment, "tendencia_vix", lambda mt: (-1, "VIX H4 bajista"))
    i = sentiment.analizar(None, "US100Cash", object())
    assert i.voto == 1 and "favorece el Nasdaq" in i.voto_razon


def test_nasdaq_el_extremo_del_vix_manda_sobre_la_tendencia(monkeypatch):
    """Con miedo extremo el voto contrario sigue siendo el de antes, aunque el VIX venga subiendo."""
    monkeypatch.setattr(sentiment, "tendencia_vix", lambda mt: (1, "VIX H4 alcista"))
    monkeypatch.setattr(sentiment, "vix", lambda mt: (32.0, "VIX 32"))
    assert sentiment.analizar(None, "US100Cash", object()).voto == 1
    monkeypatch.setattr(sentiment, "vix", lambda mt: (12.0, "VIX 12"))
    assert sentiment.analizar(None, "US100Cash", object()).voto == -1


def test_nasdaq_sin_datos_del_vix_sigue_en_cero(monkeypatch):
    monkeypatch.setattr(sentiment, "vix", lambda mt: (None, "VIX sin datos"))
    monkeypatch.setattr(sentiment, "tendencia_vix", lambda mt: (None, "VIX H4 sin datos"))
    i = sentiment.analizar(None, "US100Cash", object())
    assert i.voto == 0 and "sin datos" in i.voto_razon                  # no se inventa nada


def test_el_techo_del_nasdaq_sube_de_65_a_75():
    """Aritmética del consenso: sin ruptura de 20 velas se pierden 25 puntos (ruptura 15 + volatilidad 10).
    Con las tres tendencias, la estructura y las noticias alineadas se llega a 65; el voto de Sentimiento
    es el que cruza el mínimo de 70."""
    from types import SimpleNamespace
    r = SimpleNamespace(tend_h1=-1, tend_h4=-1, tend_d1=-1)
    g = SimpleNamespace(estructura=-1, ruptura=0, bb_expansion=False)
    sin = consenso.puntuar(consenso.votos(r, g, -1.0, None, None, sent=(0, "VIX sin extremo")))
    con = consenso.puntuar(consenso.votos(r, g, -1.0, None, None, sent=(-1, "miedo creciente")))
    assert sin == (0, 65, 0)                                            # lado 0: no opera
    assert con[0] == -1 and con[1] == 75                                # VENTA con 75 a favor


# ---------------------------------------------------------------- Bitcoin congelado
def test_bitcoin_no_usa_vix_ni_dolar_ni_le_afectan_sus_cambios(monkeypatch):
    """CONGELADO por petición del usuario (2026-12-07): BTCUSD funciona y nada de lo que se toque para
    Nasdaq, Oro o EURUSD puede cambiarle el voto. Su rama sale antes de tocar VIX o USDX."""
    def explota(mt):
        raise AssertionError("BTCUSD no debe mirar el VIX ni el índice dólar")
    monkeypatch.setattr(sentiment, "vix", explota)
    monkeypatch.setattr(sentiment, "tendencia_vix", explota)
    monkeypatch.setattr(sentiment, "tendencia_dolar", explota)
    monkeypatch.setattr(sentiment, "fear_greed", lambda: (6, "Extreme Fear"))
    monkeypatch.setattr(sentiment, "funding", lambda sym="BTCUSD": (-0.0001, "Binance"))
    i = sentiment.analizar(None, "BTCUSD", object())
    assert i.voto == 1 and "F&G 6" in i.voto_razon                      # solo F&G y funding, como siempre
    assert i.fng == 6


def test_consenso_usa_el_voto_del_sentimiento_del_instrumento():
    from tests.test_consenso import G, R
    vs = votos(R(), G(), 0.0, None, None, sent=(-1, "dólar fuerte"))
    s = [v for v in vs if v.agente == "Sentimiento"]
    assert len(s) == 1 and s[0].lado == -1 and s[0].puntos == 10 and "dólar" in s[0].razon
    assert sum(v.puntos for v in vs) == 100


def test_alerta_macro_no_salta_por_otros_bancos_centrales():
    T = lambda s: news.Titular(s, "FXStreet", AHORA - timedelta(minutes=10))  # noqa: E731
    assert not news.impacto_por_reglas([T("Australian Dollar flatlines as traders await RBA rate decision")], 2, AHORA, "EURUSD")[0]
    assert news.impacto_por_reglas([T("ECB cuts rates; Lagarde signals more easing")], 2, AHORA, "EURUSD")[0]
    assert news.impacto_por_reglas([T("FOMC holds rates steady")], 2, AHORA, "GOLD")[0]


def test_alto_impacto_solo_hechos_no_opiniones():
    T = lambda s: news.Titular(s, "FXStreet", AHORA - timedelta(minutes=10))  # noqa: E731
    imp = lambda s, sym="EURUSD": news.impacto_por_reglas([T(s)], 2, AHORA, sym)[0]  # noqa: E731
    # opiniones / expectativas: NO vetan
    assert not imp("ECB’s Moulin says central bank will likely need to hike rates at upcoming meeting")
    assert not imp("US President Donald Trump demands Fed make ‘giant’ rate cut ahead of expected hike", "GOLD")
    assert not imp("Fed could cut rates in March, says Waller", "US100Cash")
    assert not imp("FOMC minutes preview: what to expect", "BTCUSD")
    # hechos: SÍ vetan
    assert imp("ECB raises interest rates by 25 bps")
    assert imp("Fed holds rates steady at 4.5%", "US100Cash")
    assert imp("Fed cuts rates in emergency meeting", "BTCUSD")
    assert imp("US CPI hotter than expected at 3.4%", "GOLD")
    assert imp("Exchange halts withdrawals after hack", "BTCUSD")


def test_filtro_fxstreet_eurusd_no_toma_otros_dolares():
    import re
    f = news.FILTRO_FUENTE[("EURUSD", "FXStreet")]
    assert not re.search(f, "australian dollar flatlines near 0.6600")
    assert re.search(f, "us dollar index climbs") and re.search(f, "eur/usd holds gains")

def test_recopilaciones_y_digests_no_disparan_alto_impacto():
    """Caso real 2026-12-27 20:00 UTC-6: un resumen semanal (Hodler's Digest) que mencionaba un exploit
    de Navidad de días atrás vetó MOM_H1|BTCUSD|VENTA pese a no haber ningún hecho nuevo ni dato macro."""
    T = lambda s: news.Titular(s, "Cointelegraph", AHORA - timedelta(minutes=15))  # noqa: E731
    imp = lambda s, sym="BTCUSD": news.impacto_por_reglas([T(s)], 2, AHORA, sym)[0]  # noqa: E731
    # Caso exacto del 27-dic-2026 (comilla tipográfica y recta)
    assert not imp("Coinbase’s Christmas exploit, Bitcoin’s Santa rally: Hodler’s Digest")
    assert not imp("Coinbase's Christmas exploit, Bitcoin's Santa rally: Hodler's Digest")
    # Otras recopilaciones/resúmenes editoriales con palabras clave de alto impacto
    assert not imp("Weekly Crypto Recap: DeFi Hack and SEC Lawsuit Lessons")
    assert not imp("Crypto Roundup: Exchange Bankruptcy Retrospective")
    assert not imp("This Week in Crypto: Flash Crash Memories")
    assert not imp("Market Wrap: Fed Cuts Rates Explained", "GOLD")
    assert not imp("Bitcoin Podcast: Exchange Exploit Postmortem")
    # Opiniones/especulación dentro de patrones cripto
    assert not imp("SEC could approve spot Bitcoin ETF next month")
    assert not imp("ETF may see outflows ahead of FOMC meeting")
    # Hechos reales de última hora SÍ siguen vetando
    assert imp("Coinbase hacked for $200M in hot wallet exploit")
    assert imp("Exchange halts withdrawals after hack")
    assert imp("SEC sues major crypto exchange over unregistered securities")
    assert imp("SEC approves spot Bitcoin ETF")
