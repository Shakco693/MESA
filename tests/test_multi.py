"""Mesa multi-instrumento: topes, CSV, mercado cerrado, recorrido por instrumento."""
import csv
from types import SimpleNamespace

import pytest

from mesa import runner
from mesa.config import TOPE_SPREAD, Settings, load_settings
from mesa.journal import COLUMNAS, Estado, registrar
from mesa.mt5_client import MT5
from mesa.risk import Contexto, puede_operar


def _env(monkeypatch, tmp_path, **kw):
    for k in ("SIMBOLOS", "MAX_SPREAD_USD", "MAX_SPREAD_GOLD", "MAX_SPREAD_EURUSD", "MODO"):
        monkeypatch.delenv(k, raising=False)
    for k, v in kw.items():
        monkeypatch.setenv(k, v)
    return load_settings(tmp_path / "no_existe.env")


def test_por_defecto_todos_los_del_catalogo(monkeypatch, tmp_path):
    """Sin SIMBOLOS en el entorno, la Mesa coge todo TOPE_SPREAD. ETHUSD entró el 8-dic-2026."""
    s = _env(monkeypatch, tmp_path)
    assert s.simbolos == list(TOPE_SPREAD) and s.symbol == "BTCUSD"
    assert "ETHUSD" in s.simbolos
    assert s.max_spread == TOPE_SPREAD


def test_env_no_puede_subir_topes_ni_anadir_simbolos(monkeypatch, tmp_path):
    s = _env(monkeypatch, tmp_path, SIMBOLOS="GOLD,XAUJPY,EURUSD", MAX_SPREAD_GOLD="50", MAX_SPREAD_EURUSD="0.0002",
             MAX_SPREAD_USD="500")
    assert s.simbolos == ["GOLD", "EURUSD"]                    # XAUJPY no está permitido
    assert s.max_spread["GOLD"] == TOPE_SPREAD["GOLD"]          # 50 no sube el tope
    assert s.max_spread["EURUSD"] == 0.0002                     # bajar sí
    assert s.max_spread["BTCUSD"] == 80.0


def test_limites_siguen_topados(monkeypatch, tmp_path):
    s = _env(monkeypatch, tmp_path)
    assert (s.max_posiciones, s.max_ops_dia, s.stop_diario_pct, s.riesgo_pct) == (1, 3, 0.75, 0.25)


def test_spread_por_instrumento_en_filtro_duro():
    lim = runner.limites(SimpleNamespace(min_confianza=70, max_spread_usd=80.0, max_posiciones=1, max_ops_dia=3,
                                         stop_diario_pct=1.0), max_spread=0.0006)
    base = dict(modo="demo", cuenta_demo=True, pausado=False, confianza=80, posiciones_propias=0, ops_hoy=0,
                pnl_hoy=0.0, balance_inicio_dia=10_000)
    assert puede_operar(Contexto(spread_usd=0.0003, **base), lim)[0]
    ok, motivo = puede_operar(Contexto(spread_usd=0.0009, **base), lim)
    assert not ok and "spread" in motivo


def test_csv_viejo_se_migra_con_simbolo_btc(tmp_path):
    p = tmp_path / "decisiones.csv"
    viejas = [c for c in COLUMNAS if c != "simbolo"]
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=viejas)
        w.writeheader()
        w.writerow({**{c: "" for c in viejas}, "accion": "ESPERAR", "precio": "44000"})
    registrar(p, {"simbolo": "GOLD", "accion": "ESPERAR"})
    filas = list(csv.DictReader(p.open(encoding="utf-8")))
    assert [f["simbolo"] for f in filas] == ["BTCUSD", "GOLD"] and filas[0]["precio"] == "44000"
    assert (tmp_path / "decisiones_formato_anterior.csv").exists()


class _MT5Falso:
    """Solo lo que usa mercado_abierto."""
    SYMBOL_TRADE_MODE_DISABLED = 0

    def __init__(self, ticks, modo=4):
        self.ticks, self.modo = ticks, modo

    def symbol_info_tick(self, sym):
        t = self.ticks.get(sym)
        return None if t is None else SimpleNamespace(time=t, bid=1.0, ask=1.1)

    def symbol_info(self, sym):
        return SimpleNamespace(trade_mode=self.modo, digits=2)


def _mt(sym, ticks, modo=4):
    m = MT5.__new__(MT5)
    m.mt5, m.s, m.symbol = _MT5Falso(ticks, modo), SimpleNamespace(symbol="BTCUSD"), sym
    return m


def test_mercado_abierto_por_antiguedad_del_tick():
    ticks = {"BTCUSD": 1_000_000, "GOLD": 1_000_000 - 60, "EURUSD": 1_000_000 - 2 * 86400}
    assert _mt("BTCUSD", ticks).mercado_abierto()
    assert _mt("GOLD", ticks).mercado_abierto()
    assert not _mt("EURUSD", ticks).mercado_abierto()          # fin de semana: último tick de hace 2 días
    assert not _mt("US100Cash", ticks).mercado_abierto()       # sin tick
    assert not _mt("GOLD", ticks, modo=0).mercado_abierto()    # trading deshabilitado


def test_ciclo_mesa_salta_cerrados_y_no_repite(monkeypatch, tmp_path):
    corridos = []
    monkeypatch.setattr(runner, "ciclo", lambda s, m, *a, **k: corridos.append(m.symbol) or {"accion": "ESPERAR"})
    abiertos = {"BTCUSD", "GOLD"}

    class M:
        def __init__(self, sym="BTCUSD"):
            self.symbol = sym

        def para(self, sym):
            return M(sym)

        def mercado_abierto(self):
            return self.symbol in abiertos

    s = SimpleNamespace(simbolos=["BTCUSD", "US100Cash", "GOLD", "EURUSD"])
    est = Estado(tmp_path / "state.json")
    hechos = {"BTCUSD"}                                         # ya analizado en esta hora antes de un corte
    runner.ciclo_mesa(s, M(), None, est, hechos=hechos)
    assert corridos == ["GOLD"]
    assert hechos == {"BTCUSD", "US100Cash", "GOLD", "EURUSD"}
    inst = est.d["instrumentos"]
    assert inst["EURUSD"]["estado"] == "mercado cerrado" and inst["GOLD"]["accion"] == "ESPERAR"


# ------------------------------------------------------- ciclo continuo (cada N min, 24 h)
from datetime import datetime, timedelta, timezone  # noqa: E402


def _sv(h, m, s_=0):
    """Hora de El Salvador (UTC-6) -> datetime UTC."""
    return datetime(2026, 12, 7, h, m, s_, tzinfo=timezone.utc) + timedelta(hours=6)


def _s5():
    return SimpleNamespace(ciclo_min=5, hora_inicio=0, hora_fin=23, tz_local="America/El_Salvador")


def test_ciclo_cada_5_min_24h():
    s = _s5()
    ok, clave = runner.toca_ciclo(s, _sv(3, 7), "")
    assert ok and clave == "2026-12-07 03:05"                   # madrugada: también analiza
    assert not runner.toca_ciclo(s, _sv(3, 9), "2026-12-07 03:05")[0]   # mismo turno ya hecho
    assert runner.toca_ciclo(s, _sv(3, 10, 1), "2026-12-07 03:05")[0]   # turno siguiente
    assert not runner.toca_ciclo(s, _sv(4, 0, 5), "2026-12-07 03:55")[0]  # en punto: espera cierre de vela H1
    assert runner.toca_ciclo(s, _sv(4, 0, 25), "2026-12-07 03:55")[0]


def test_proximo_ciclo_5_min():
    p = runner.proximo_ciclo(_s5(), _sv(3, 7, 40))
    assert (p.hour, p.minute) == (3, 10)
    p = runner.proximo_ciclo(_s5(), _sv(3, 57))
    assert (p.hour, p.minute, p.second) == (4, 0, 20)


def test_ciclo_min_invalido_vuelve_a_horario(monkeypatch, tmp_path):
    assert _env(monkeypatch, tmp_path, CICLO_MIN="7").ciclo_min == 60
    assert _env(monkeypatch, tmp_path, CICLO_MIN="5").ciclo_min == 5


def test_panel_lee_solo_el_final_del_csv(tmp_path):
    from mesa.panel import _decisiones
    p = tmp_path / "decisiones.csv"
    for i in range(500):
        registrar(p, {"ts_utc": f"t{i}", "ts_local": f"l{i}", "simbolo": "GOLD", "accion": "ESPERAR"})
    filas = _decisiones(p, 25)
    assert len(filas) == 25 and filas[0]["ts_local"] == "l499" and filas[-1]["ts_local"] == "l475"


# ------------------------------------------------------- ciclo cada 30 s
def _s30():
    return SimpleNamespace(ciclo_min=5, ciclo_seg=30, hora_inicio=0, hora_fin=23, tz_local="America/El_Salvador",
                           pausa_visual=0.8)


def test_ciclo_cada_30_seg():
    s = _s30()
    assert runner.segundos_ciclo(s) == 30 and runner.texto_ciclo(s) == "cada 30 s"
    ok, clave = runner.toca_ciclo(s, _sv(3, 7, 12), "")
    assert ok and clave == "2026-12-07 03:07:00"
    assert not runner.toca_ciclo(s, _sv(3, 7, 29), "2026-12-07 03:07:00")[0]
    ok, clave = runner.toca_ciclo(s, _sv(3, 7, 31), "2026-12-07 03:07:00")
    assert ok and clave == "2026-12-07 03:07:30"
    assert not runner.toca_ciclo(s, _sv(4, 0, 5), "2026-12-07 03:59:30")[0]     # vela H1 recién cerrada
    assert runner.toca_ciclo(s, _sv(4, 0, 21), "2026-12-07 03:59:30")[0]
    assert runner.pausa_efectiva(s) <= 0.15


def test_proximo_ciclo_30_seg():
    p = runner.proximo_ciclo(_s30(), _sv(3, 7, 12))
    assert (p.minute, p.second) == (7, 30)
    p = runner.proximo_ciclo(_s30(), _sv(3, 59, 45))
    assert (p.hour, p.minute, p.second) == (4, 0, 20)


def test_ciclo_seg_invalido_se_ignora(monkeypatch, tmp_path):
    assert _env(monkeypatch, tmp_path, CICLO_SEG="3").ciclo_seg == 0
    assert _env(monkeypatch, tmp_path, CICLO_SEG="30").ciclo_seg == 30


def test_fuentes_externas_cacheadas_5_min():
    runner._CACHE.clear()
    llamadas = []
    f = lambda: llamadas.append(1) or len(llamadas)          # noqa: E731
    t0 = _sv(3, 0)
    assert runner._cacheado("x", t0, f) == 1
    assert runner._cacheado("x", t0 + timedelta(seconds=290), f) == 1
    assert runner._cacheado("x", t0 + timedelta(seconds=301), f) == 2


def test_csv_no_repite_esperar_cada_30_s():
    runner._ULTIMA_FILA.clear()
    s, t0 = _s30(), _sv(3, 0)
    esp = {"accion": "ESPERAR", "motivo": "sin gatillo", "ejecutada": False}
    assert runner._anotar_en_csv(s, "GOLD", esp, t0, False)
    assert not runner._anotar_en_csv(s, "GOLD", esp, t0 + timedelta(seconds=30), False)
    assert runner._anotar_en_csv(s, "GOLD", {**esp, "motivo": "otro"}, t0 + timedelta(seconds=60), False)
    assert runner._anotar_en_csv(s, "GOLD", {**esp, "motivo": "otro"}, t0 + timedelta(seconds=400), False)
    assert runner._anotar_en_csv(s, "GOLD", {"accion": "COMPRA", "motivo": "x"}, t0 + timedelta(seconds=410), False)


@pytest.mark.parametrize("minuto", [0, 14, 15, 30, 59])
def test_ciclo_seg_analiza_toda_la_hora_aunque_ciclo_min_sea_60(minuto):
    """Con CICLO_SEG=30 y CICLO_MIN por defecto (60), la Mesa solo analizaba de :00 a :14."""
    s = Settings(ciclo_seg=30, hora_inicio=0, hora_fin=23)
    assert s.ciclo_min == 60
    assert runner.toca_ciclo(s, datetime(2026, 12, 29, 15, minuto, 40, tzinfo=timezone.utc), "")[0]
    # el ciclo horario conserva su ventana de reintento de 15 minutos
    assert runner.toca_ciclo(Settings(hora_inicio=0, hora_fin=23), datetime(2026, 12, 29, 15, minuto, 40, tzinfo=timezone.utc), "")[0] is (minuto < 15)
