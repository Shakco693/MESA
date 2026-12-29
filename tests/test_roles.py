from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import mesa.boss as boss
from mesa.config import load_settings
from mesa.journal import COLUMNAS, Estado, registrar
from mesa.llm import parse_json
from mesa.news import InformeNoticias, Titular, impacto_por_reglas, parse_rss
from mesa.risk import Contexto, puede_operar
from mesa.runner import limites, procesar_comando
from mesa.sentiment import InformeSentimiento, ajuste_confianza
from mesa.strategy import Propuesta, Radar
from mesa.telegram import Telegram

AHORA = datetime(2026, 12, 5, 18, 0, tzinfo=timezone.utc)


def settings(**kw):
    base = dict(llm_on=True, max_spread_usd=80.0, min_rr=1.5, magic=7700000, modo="solo_senales",
                max_ops_dia=3, hora_inicio=7, hora_fin=22, tz_local="America/El_Salvador")
    base.update(kw)
    return SimpleNamespace(**base)


def prop(accion="COMPRA", conf=85):
    r = Radar(precio=50_000, atr=500, tend_h1=1, tend_h4=1, tend_d1=1, ext_atr=1, atr_h4=1000, ema_h4=1, cruce_h4=1)
    return Propuesta(accion, 50_000, 48_500, 53_000, conf, 1.9, ["test"], [], r)


# ----------------------------------------------------------------- noticias
RSS = """<?xml version="1.0"?><rss><channel>
<item><title>Major exchange hacked, $400M drained</title><pubDate>Sat, 05 Dec 2026 17:30:00 GMT</pubDate></item>
<item><title>Analyst says BTC could reach 100k</title><pubDate>Sat, 05 Dec 2026 17:50:00 GMT</pubDate></item>
<item><title>Old news: SEC sues exchange</title><pubDate>Fri, 04 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>sin fecha</title></item>
</channel></rss>"""


def test_parse_rss():
    t = parse_rss(RSS, "X")
    assert len(t) == 3 and all(x.fecha.tzinfo for x in t)


def test_impacto_reglas_ventana():
    t = parse_rss(RSS, "X")
    imp, mot = impacto_por_reglas(t, 2.0, AHORA)
    assert imp and "hacked" in mot
    # la de la SEC es vieja: sola no dispara
    imp2, _ = impacto_por_reglas([x for x in t if "SEC" in x.titulo], 2.0, AHORA)
    assert not imp2


def test_opinion_no_es_alto_impacto():
    t = [Titular("Analyst says BTC could reach 100k", "X", AHORA - timedelta(minutes=5))]
    assert not impacto_por_reglas(t, 2.0, AHORA)[0]


def test_rss_invalido():
    assert parse_rss("<<no xml", "X") == []


# -------------------------------------------------------------- sentimiento
def test_ajuste_sentimiento_solo_penaliza():
    assert ajuste_confianza(1, 90, 0.001) == (-15, pytest.approx(ajuste_confianza(1, 90, 0.001)[1]))
    assert ajuste_confianza(-1, 9, None)[0] == -10
    assert ajuste_confianza(1, 9, -0.001)[0] == 0     # miedo extremo no penaliza compra
    assert ajuste_confianza(1, None, None) == (0, [])


# --------------------------------------------------------------------- jefe
def test_llm_no_puede_subir_confianza(monkeypatch):
    monkeypatch.setattr(boss, "pedir_json", lambda *a, **k: {"decision": "CONFIRMAR", "confianza": 100, "motivo": "x"})
    d = boss.decidir(prop(conf=72), InformeNoticias(), InformeSentimiento(), 40.0, settings())
    assert d.confianza == 72 and d.accion == "COMPRA" and d.sl == 48_500 and d.tp == 53_000


def test_llm_puede_bajar_y_vetar(monkeypatch):
    monkeypatch.setattr(boss, "pedir_json", lambda *a, **k: {"decision": "ESPERAR", "confianza": 40})
    d = boss.decidir(prop(), InformeNoticias(), InformeSentimiento(), 40.0, settings())
    assert d.accion == "ESPERAR" and d.confianza == 40 and d.llm == "veto"


def test_llm_caido_usa_reglas(monkeypatch):
    monkeypatch.setattr(boss, "pedir_json", lambda *a, **k: None)
    d = boss.decidir(prop(conf=80), InformeNoticias(), InformeSentimiento(), 40.0, settings())
    assert d.accion == "COMPRA" and d.confianza == 80 and d.llm == "error"


def test_llm_basura_no_rompe(monkeypatch):
    monkeypatch.setattr(boss, "pedir_json", lambda *a, **k: {"confianza": "mucha"})
    d = boss.decidir(prop(conf=80), InformeNoticias(), InformeSentimiento(), 40.0, settings())
    assert d.confianza == 80


def test_noticia_alto_impacto_veta(monkeypatch):
    monkeypatch.setattr(boss, "pedir_json", lambda *a, **k: pytest.fail("no debe llamar al LLM si ya hay veto"))
    d = boss.decidir(prop(), InformeNoticias(alto_impacto=True), InformeSentimiento(), 40.0, settings())
    assert d.accion == "ESPERAR" and any("noticia" in v for v in d.vetos)


def test_sentimiento_extremo_baja_de_70(monkeypatch):
    d = boss.decidir(prop(conf=75), InformeNoticias(), InformeSentimiento(fng=90), 40.0, settings(llm_on=False))
    assert d.confianza == 65 and d.llm == "off"


def test_parse_json_tolerante():
    assert parse_json('bla {"a": 1} fin') == {"a": 1}
    assert parse_json("nada") is None


# ----------------------------------------------------------------- telegram
def test_comandos_solo_chat_autorizado(monkeypatch):
    tg = Telegram("t", "123")
    upd = [
        {"update_id": 10, "message": {"chat": {"id": 123}, "text": "/estado"}},
        {"update_id": 11, "message": {"chat": {"id": 999}, "text": "/cerrar_todo"}},
        {"update_id": 12, "message": {"chat": {"id": 123}, "text": "/pausa@MiBot"}},
        {"update_id": 13, "message": {"chat": {"id": 123}, "text": "hola"}},
    ]
    monkeypatch.setattr(tg, "_call", lambda *a, **k: upd)
    cmds, off = tg.leer_comandos(0)
    assert cmds == ["/estado", "/pausa"] and off == 14


def test_telegram_sin_config_no_envia():
    assert Telegram("", "").enviar("x") is None


def test_pausa_reanudar(tmp_path):
    est = Estado(tmp_path / "s.json")
    s = settings()
    procesar_comando("/pausa", s, None, est)
    assert Estado(tmp_path / "s.json")["pausado"] is True
    procesar_comando("/reanudar", s, None, est)
    assert Estado(tmp_path / "s.json")["pausado"] is False
    assert "MT5 no conectado" in procesar_comando("/cerrar_todo", s, None, est)


# ------------------------------------------------------------ config/journal
CLAVES_CANTIDAD = ("MAX_POSICIONES", "MAX_OPS_DIA", "MAX_POSICIONES_GLOBAL", "MAX_OPS_DIA_GLOBAL",
                   "MAX_PERDIDAS_SEGUIDAS", "STOP_DIARIO_PCT", "MAX_RIESGO_ABIERTO_PCT", "ESPERA_CONSENSO_HORAS")


def _env_limpio(monkeypatch, modo: str):
    for k in ("MODO", "RIESGO_PCT", "MIN_CONFIANZA", "MAX_SPREAD_USD", "MIN_RR") + CLAVES_CANTIDAD:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MODO", modo)


def test_config_topes_no_relajables(monkeypatch, tmp_path):
    _env_limpio(monkeypatch, "real")
    for k, v in dict(RIESGO_PCT="5", MAX_OPS_DIA="50", MAX_POSICIONES="9", MIN_CONFIANZA="10",
                     MAX_SPREAD_USD="500", STOP_DIARIO_PCT="20", MIN_RR="0.5").items():
        monkeypatch.setenv(k, v)
    s = load_settings(tmp_path / "no.env")
    assert (s.riesgo_pct, s.max_ops_dia, s.max_posiciones, s.min_confianza, s.max_spread_usd, s.stop_diario_pct,
            s.min_rr) == (0.25, 3, 1, 70, 80.0, 0.75, 1.5)


def test_demo_sin_topes_de_cantidad_por_defecto(monkeypatch, tmp_path):
    """MODO=demo: 0 = sin límite y es el valor por defecto de todos los topes de CANTIDAD."""
    _env_limpio(monkeypatch, "demo")
    s = load_settings(tmp_path / "no.env")
    assert (s.max_posiciones, s.max_ops_dia, s.max_posiciones_global, s.max_ops_dia_global,
            s.max_perdidas_seguidas) == (0, 0, 0, 0, 3)
    assert (s.stop_diario_pct, s.max_riesgo_abierto_pct, s.espera_consenso_horas) == (0.0, 0.0, 0.0)
    # lo que NO se toca en demo
    assert (s.riesgo_pct, s.min_confianza, s.min_rr, s.max_spread_usd) == (0.25, 70, 1.5, 80.0)
    # cada familia aguanta su propia vela (corregido el 8-dic): H1, M5 y D1
    assert (s.max_edad_consenso_min, s.max_edad_pa_min, s.max_edad_f2_min, s.max_mov_atr) == (60.0, 5.0, 1440.0, 0.25)


def test_demo_respeta_el_tope_que_ponga_el_env(monkeypatch, tmp_path):
    _env_limpio(monkeypatch, "demo")
    monkeypatch.setenv("MAX_OPS_DIA", "20")
    monkeypatch.setenv("MAX_POSICIONES", "4")
    s = load_settings(tmp_path / "no.env")
    assert (s.max_ops_dia, s.max_posiciones) == (20, 4)


def test_real_mantiene_los_limites_de_hoy(monkeypatch, tmp_path):
    _env_limpio(monkeypatch, "real")
    s = load_settings(tmp_path / "no.env")
    assert (s.max_posiciones, s.max_ops_dia, s.max_posiciones_global, s.max_ops_dia_global,
            s.max_perdidas_seguidas, s.stop_diario_pct, s.max_riesgo_abierto_pct) == (1, 3, 6, 12, 3, 0.75, 1.50)


def test_en_real_un_cero_del_env_no_quita_los_topes(monkeypatch, tmp_path):
    """(b) En real 0 NO es «sin límite»: se mantienen los clamps de siempre y el motor sigue bloqueando."""
    _env_limpio(monkeypatch, "real")
    for k in CLAVES_CANTIDAD:
        monkeypatch.setenv(k, "0")
    s = load_settings(tmp_path / "no.env")
    assert (s.max_posiciones, s.max_ops_dia) == (0, 0)              # mismo clamp que antes: min(x, tope)
    assert (s.max_posiciones_global, s.max_ops_dia_global, s.max_perdidas_seguidas) == (1, 1, 1)
    ok, _ = puede_operar(Contexto(modo="real", cuenta_demo=False, pausado=False, confianza=80, spread_usd=1.0,
                                  posiciones_propias=0, ops_hoy=0, pnl_hoy=0.0, balance_inicio_dia=10_000.0),
                         limites(s))
    assert not ok


def test_config_modo_por_defecto(monkeypatch, tmp_path):
    monkeypatch.delenv("MODO", raising=False)
    assert load_settings(tmp_path / "no.env").modo == "solo_senales"
    monkeypatch.setenv("MODO", "yolo")
    with pytest.raises(ValueError):
        load_settings(tmp_path / "no.env")


def test_el_panel_y_el_log_dicen_sin_limite(monkeypatch, tmp_path):
    """(e) Con el tope desactivado, el panel y el log escriben «sin límite», no un 0."""
    from mesa.runner import foto_cuenta, texto_limites
    _env_limpio(monkeypatch, "demo")
    s = load_settings(tmp_path / "no.env")
    d = foto_cuenta(s, None, Estado(tmp_path / "s.json"))
    assert d["sin_limite_ops"] and d["sin_limite_posiciones"] and d["stop_diario_texto"] == "sin límite"
    assert "sin límite" in d["limites_texto"] and "sin espera" in d["limites_texto"]
    _env_limpio(monkeypatch, "real")
    r = load_settings(tmp_path / "no.env")
    assert "sin límite" not in texto_limites(r) and "stop diario 0.75%" in texto_limites(r)
    assert not foto_cuenta(r, None, Estado(tmp_path / "s2.json"))["sin_limite_ops"]


def test_csv_incluye_esperar(tmp_path):
    p = tmp_path / "d.csv"
    registrar(p, {"accion": "ESPERAR", "motivo": "sin gatillo"})
    registrar(p, {"accion": "COMPRA", "extra_ignorado": 1})
    lineas = p.read_text(encoding="utf-8").splitlines()
    assert lineas[0].split(",") == COLUMNAS and len(lineas) == 3 and "ESPERAR" in lineas[1]


# ---------------------------------------------------------- horario/reintento
from mesa.runner import toca_ciclo  # noqa: E402


def _t(h, m, s_=0):
    # hora El Salvador = UTC-6
    return datetime(2026, 12, 5, h + 6, m, s_, tzinfo=timezone.utc) if h + 6 < 24 else \
        datetime(2026, 12, 6, h + 6 - 24, m, s_, tzinfo=timezone.utc)


def test_toca_ciclo_en_punto_tras_20s():
    s = settings()
    assert toca_ciclo(s, _t(13, 0, 10), "")[0] is False
    ok, clave = toca_ciclo(s, _t(13, 0, 25), "")
    assert ok and clave == "2026-12-05 13"


def test_ciclo_fallido_se_reintenta_hasta_min_15():
    s = settings()
    assert toca_ciclo(s, _t(21, 3), "2026-12-05 20")[0]      # 21:00 falló -> 21:03 reintenta
    assert toca_ciclo(s, _t(21, 14, 59), "2026-12-05 20")[0]
    assert not toca_ciclo(s, _t(21, 15), "2026-12-05 20")[0]  # pasada la ventana, se salta


def test_ciclo_hecho_no_se_repite_y_fuera_de_horario():
    s = settings()
    assert not toca_ciclo(s, _t(21, 2), "2026-12-05 21")[0]
    assert not toca_ciclo(s, _t(6, 0, 30), "")[0]
    assert not toca_ciclo(s, _t(23, 0, 30), "")[0]
    assert toca_ciclo(s, _t(22, 0, 30), "")[0]


# ------------------------------------------------------------------ alertas
from mesa.runner import Alertas  # noqa: E402


def test_corte_breve_no_alarma():
    a = Alertas(gracia=600, pausa=3600)
    assert a.error("IPC send failed", 0) is None
    assert a.error("IPC send failed", 300) is None
    assert a.ok(330) is None                      # se recuperó solo: silencio total


def test_corte_largo_avisa_una_vez_y_recupera():
    a = Alertas(gracia=600, pausa=3600)
    a.error("x", 0)
    m = a.error("x", 600)
    assert m and "10 min" in m
    assert a.error("x", 900) is None              # no repite dentro de la pausa
    assert "recuperada" in a.ok(1000)
    assert a.ok(1005) is None
