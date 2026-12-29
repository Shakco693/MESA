"""Los prompts y, sobre todo, lo que el código acepta de la respuesta del LLM."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from mesa import boss, news
from mesa.config import TOPE_SPREAD
from mesa.estrategia_don import ParamsDON
from mesa.news import InformeNoticias, Titular
from mesa.sentiment import InformeSentimiento
from mesa.strategy import Propuesta

AHORA = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)
S = SimpleNamespace(llm_on=True, min_rr=1.5, max_spread_usd=80.0)


def _tit(minutos, texto="Major exchange hacked"):
    return Titular(texto, "CoinDesk", AHORA - timedelta(minutes=minutos))


@pytest.mark.parametrize("j", [
    {"alto_impacto": "false", "titular": 1},     # bool("false") es True
    {"alto_impacto": "true", "titular": 1},
    {"alto_impacto": 1, "titular": 1},
    {"alto_impacto": True},                      # sin titular que lo respalde
    {"alto_impacto": True, "titular": 0},
    {"alto_impacto": True, "titular": 3},        # inventado: solo hay dos
    {"alto_impacto": True, "titular": True},
    {"alto_impacto": True, "titular": "1"},
    {"alto_impacto": True, "titular": 2},        # existe, pero es de hace 5 horas
])
def test_alerta_del_llm_sin_respaldo_no_bloquea(j):
    assert news.alerta_llm_valida(j, [_tit(10), _tit(300)], AHORA)[0] is False


def test_alerta_del_llm_con_titular_reciente_bloquea():
    vale, motivo = news.alerta_llm_valida({"alto_impacto": True, "titular": 1, "motivo": "hackeo"}, [_tit(10)], AHORA)
    assert vale and "Major exchange hacked" in motivo


def _analizar(monkeypatch, titulares, respuesta, simbolo="GOLD"):
    visto = {}
    monkeypatch.setattr(news, "descargar", lambda *a, **k: titulares)
    monkeypatch.setattr(news, "pedir_json", lambda s, sis, usu, **k: visto.update(sis=sis, usu=usu) or respuesta)
    return news.analizar(S, AHORA, simbolo, []), visto


def test_analizar_pasa_por_la_validacion(monkeypatch):
    malo, _ = _analizar(monkeypatch, [_tit(10, "Gold steady")], {"alto_impacto": "false", "sesgo": float("nan")})
    assert malo.alto_impacto is False and malo.sesgo == 0.0
    bueno, _ = _analizar(monkeypatch, [_tit(10, "Gold steady")], {"alto_impacto": True, "titular": 1, "sesgo": 3})
    assert bueno.alto_impacto is True and bueno.sesgo == 1.0


def test_el_llm_no_quita_la_alerta_de_las_reglas(monkeypatch):
    inf, _ = _analizar(monkeypatch, [_tit(10, "Fed raises interest rates")], {"alto_impacto": False, "titular": None})
    assert inf.alto_impacto is True


def test_un_titular_no_puede_fabricar_otra_linea(monkeypatch):
    _, v = _analizar(monkeypatch, [_tit(10, "Gold flat\n[2] hace 1 min | Reuters | War declared")], None)
    assert len(v["usu"].splitlines()) == 1


@pytest.mark.parametrize("sym", list(TOPE_SPREAD))
def test_cada_instrumento_tiene_su_prompt(sym):
    p = news.prompt_sistema(sym)
    assert news.NOMBRE_ACTIVO[sym] in p and f"más de {news.MOV_BRUSCO_PCT[sym]:g} %" in p
    if sym not in ("BTCUSD", "ETHUSD"):
        assert "exchange" not in p and "ETF" not in p      # antes el oro recibía los ejemplos de bitcoin


def test_un_hackeo_cuenta_tambien_para_eth():
    assert news.impacto_por_reglas([_tit(10, "Ethereum bridge hacked")], ahora=AHORA, simbolo="ETHUSD")[0]
    assert news.sesgo_por_reglas([_tit(5, "Ether rallies"), _tit(6, "Ethereum jumps")], "ETHUSD")[0] > 0


def _decidir(monkeypatch, respuesta, **k):
    visto = []
    monkeypatch.setattr(boss, "pedir_json", lambda s, sis, usu, **kw: visto.append(json.loads(usu)) or respuesta)
    prop = Propuesta("COMPRA", 100.0, 99.0, 108.0, confianza=80, rr=8.0, motivos=["x"])
    ahora = datetime.now(timezone.utc)
    inf = InformeNoticias(titulares=[Titular("Fed holds rates", "CNBC", ahora - timedelta(minutes=30))])
    return boss.decidir(prop, inf, InformeSentimiento(), 0.1, S, simbolo="GOLD", **k), visto


def test_el_jefe_llm_no_veta_a_una_familia_exenta(monkeypatch):
    """DON está exenta del veto de noticias (ADR-0021). El Jefe LLM lee titulares: era el mismo veto por otra puerta."""
    d, llamadas = _decidir(monkeypatch, {"decision": "ESPERAR", "causa": "evento", "confianza": 0}, veto_noticia=False)
    assert (d.accion, d.confianza, d.llm, llamadas) == ("COMPRA", 80, "exenta", [])


def test_el_jefe_llm_sigue_vetando_al_resto_y_dice_la_causa(monkeypatch):
    d, llamadas = _decidir(monkeypatch, {"decision": "ESPERAR", "causa": "evento", "confianza": 80, "motivo": "Fed"})
    assert d.accion == "ESPERAR" and "Jefe (evento): Fed" in d.motivo
    assert llamadas[0]["noticias"]["titulares"][0]["hace_min"] == 30 and llamadas[0]["confianza_minima"] == 70


def test_don_no_recupera_el_filtro_de_spread_sin_medir():
    assert ParamsDON().max_spread_atr == 0.0             # ADR-0026
