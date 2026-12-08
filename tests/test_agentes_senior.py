"""Los seis agentes, revisados tras una jornada de medición (8-dic-2026).

Cada mejora de aquí sale de un hueco concreto que se encontró mirando lo que el agente informaba frente a
lo que el sistema realmente opera. No son adornos: son los datos que le faltaban para hacer su trabajo.
"""
import pandas as pd
import pytest

from mesa import news, sentiment
from mesa.config import TOPE_SPREAD, NOMBRE
from mesa.runner import CRIPTO
from mesa.strategy import Params, graficos


def h1(n=400, base=100.0, pend=0.05):
    import numpy as np
    c = base + pend * np.arange(n)
    return pd.DataFrame({"open": c, "high": c + 0.5, "low": c - 0.5, "close": c},
                        index=pd.date_range("2026-01-01", periods=n, freq="h"))


# ---------------------------------------------------------------- Gráficos
def test_graficos_mira_el_canal_que_de_verdad_se_opera():
    """Informaba del canal de 20 velas, que NINGUNA estrategia opera. La familia con ventaja demostrada
    (DON: PF 1,68-1,87 en cuatro instrumentos) dispara con el de 200."""
    p = Params()
    assert p.donchian_largo == 200
    g = graficos(h1(), p)
    assert g.dc_alto_largo > 0 and g.dc_bajo_largo > 0
    assert g.dc_alto_largo >= g.dc_alto                   # el canal largo contiene al corto
    assert g.dc_bajo_largo <= g.dc_bajo


def test_graficos_dice_cuanto_falta_para_el_disparo_en_atr():
    """En ATR, no en puntos: «a 2 ATR» significa lo mismo en el Oro que en Bitcoin; «a 36 puntos», no."""
    g = graficos(h1(), Params())
    assert isinstance(g.dist_ruptura_atr, float)
    # serie alcista limpia: el cierre está en su máximo, así que la ruptura está al caer
    assert g.dist_ruptura_atr <= 1.0


def test_el_canal_largo_se_mide_sin_la_vela_actual():
    """Si se incluyera, el precio nunca podría romper su propio máximo."""
    import numpy as np
    c = list(np.linspace(100.0, 120.0, 399)) + [200.0]     # último cierre disparado
    d = pd.DataFrame({"open": c, "high": c, "low": c, "close": c},
                     index=pd.date_range("2026-01-01", periods=400, freq="h"))
    g = graficos(d, Params())
    assert g.dc_alto_largo < 200.0                         # no se ha incluido a sí misma
    assert g.dist_ruptura_atr < 0                          # y por tanto consta como YA ROTO


# ---------------------------------------------------------------- Sentimiento
def test_cada_cripto_mira_su_propio_funding():
    """Medir el apalancamiento de Ethereum con el funding de Bitcoin era una lectura prestada."""
    assert sentiment.PERPETUO["BTCUSD"][0] == "BTCUSDT"
    assert sentiment.PERPETUO["ETHUSD"][0] == "ETHUSDT"
    assert sentiment.PERPETUO["BTCUSD"] != sentiment.PERPETUO["ETHUSD"]


def test_el_funding_pide_el_par_del_instrumento(monkeypatch):
    pedidos = []

    def falso(url):
        pedidos.append(url)
        return {"lastFundingRate": "0.0001"}

    monkeypatch.setattr(sentiment, "_get", falso)
    sentiment.funding("ETHUSD")
    assert "ETHUSDT" in pedidos[0] and "BTCUSDT" not in pedidos[0]


def test_ethereum_recibe_analisis_de_cripto(monkeypatch):
    """Sin esto, ETHUSD caía en la rama de los índices y se quedaba sin F&G ni funding."""
    monkeypatch.setattr(sentiment, "fear_greed", lambda: (10, "Extreme Fear"))
    monkeypatch.setattr(sentiment, "funding", lambda sym="BTCUSD": (-0.0002, "Binance"))
    i = sentiment.analizar(None, "ETHUSD", None)
    assert i.fng == 10 and i.funding == -0.0002
    assert i.voto == 1                                      # miedo extremo: contexto contrario
    assert any("Fear & Greed" in k for k, _ in i.indicadores)
    assert any("ETHUSDT" in k for k, _ in i.indicadores)    # dice de qué par es el funding


def test_el_runner_tiene_a_ethereum_por_cripto():
    assert "ETHUSD" in CRIPTO and "BTCUSD" in CRIPTO
    assert "GOLD" not in CRIPTO and "US100Cash" not in CRIPTO


# ---------------------------------------------------------------- Noticias
def test_noticias_cubre_a_todos_los_instrumentos_de_la_mesa():
    """Un instrumento sin divisa registrada se queda sin filtro de calendario propio."""
    for sym in TOPE_SPREAD:
        assert sym in news.DIVISAS, f"{sym} no está en news.DIVISAS"


def test_ethereum_tiene_divisa_y_nombre():
    assert news.DIVISAS["ETHUSD"] == ("USD",)
    assert NOMBRE["ETHUSD"] == "Ethereum"


def test_cada_instrumento_tiene_su_tope_de_spread():
    """Sin tope, el Escéptico no puede vetar por spread y entraría a cualquier precio."""
    for sym in TOPE_SPREAD:
        assert TOPE_SPREAD[sym] > 0
    assert TOPE_SPREAD["ETHUSD"] == 6.0                     # el bróker cobra ~3,00


# ---------------------------------------------------------------- coherencia del equipo
def test_todo_instrumento_operable_lo_entienden_los_cuatro_agentes():
    """Radar y Gráficos son genéricos; Noticias y Sentimiento necesitan registro explícito.
    Esta prueba falla si se añade un instrumento y se olvida darle de alta en los dos."""
    for sym in TOPE_SPREAD:
        assert sym in news.DIVISAS                          # Noticias
        assert sym in NOMBRE                                # panel y avisos
        es_cripto = sym in CRIPTO
        tiene_perpetuo = sym in sentiment.PERPETUO
        assert es_cripto == tiene_perpetuo, f"{sym}: CRIPTO y PERPETUO no concuerdan"
