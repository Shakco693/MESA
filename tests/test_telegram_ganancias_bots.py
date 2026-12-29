"""Informe de Telegram separado por MESA, bots MT5 y operaciones manuales."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest

from mesa import telegram_control
from mesa.journal import Estado
from mesa.mt5_client import MT5
from mesa.telegram import Telegram
from mesa.telegram_control import ControlTelegram


def _ts(hora, dia=28):
    h, m = (int(x) for x in hora.split(":"))
    return int((datetime(2026, 12, dia, h, m) + timedelta(hours=8) - datetime(1970, 1, 1)).total_seconds())


class _Escenario:
    def __init__(self, tmp_path, monkeypatch):
        class Reloj(datetime):
            @classmethod
            def now(cls, tz=None):
                instante = datetime(2026, 12, 28, 23, 0, tzinfo=ZoneInfo("America/Guatemala"))
                return instante.astimezone(tz) if tz else instante.replace(tzinfo=None)

        monkeypatch.setattr(telegram_control, "datetime", Reloj)
        self.deals = []
        self.anteriores = []
        self.posiciones = []
        self.api = MagicMock()
        self.api.DEAL_ENTRY_IN = 0
        self.api.DEAL_ENTRY_OUT = 1
        self.api.DEAL_ENTRY_INOUT = 2
        self.api.DEAL_ENTRY_OUT_BY = 3

        def history(*args, **kwargs):
            if "position" in kwargs:
                return [d for d in self.anteriores + self.deals if d.position_id == kwargs["position"]]
            return list(self.deals)

        self.api.history_deals_get.side_effect = history
        self.api.positions_get.side_effect = lambda **kw: list(self.posiciones)
        self.api.account_info.return_value = SimpleNamespace(balance=100000.0, equity=100000.0)
        self.settings = SimpleNamespace(
            data_dir=tmp_path, magic=7700000, simbolos=("BTCUSD", "ETHUSD", "GOLD", "US100Cash"),
            symbol="BTCUSD", tz_local="America/Guatemala",
        )
        mt = MT5.__new__(MT5)
        mt.mt5 = self.api
        mt.s = self.settings
        mt.symbol = "BTCUSD"
        self.tg = Telegram(token="fake:token", chat_id="123456")
        self.tg._call = MagicMock(return_value={"message_id": 1})
        self.ctrl = ControlTelegram(self.settings, self.tg, Estado(tmp_path / "state.json"), lambda: mt)

    def deal(self, pid, symbol, side, volume, entry, hora, magic, pnl=0.0, dia=28, reason=3,
             swap=0.0, commission=0.0, anterior=False):
        d = SimpleNamespace(
            ticket=10000 + len(self.deals) + len(self.anteriores), position_id=pid,
            symbol=symbol, type=side, volume=volume, entry=entry, time=_ts(hora, dia),
            magic=magic, profit=pnl, swap=swap, commission=commission, fee=0.0,
            reason=reason, comment="", price=1000.0,
        )
        (self.anteriores if anterior else self.deals).append(d)
        return d

    def cerrada(self, pid, symbol, side, volume, abre, cierra, magic, pnl, *,
                mano=False, dia=28, anterior=False, cierre_magic=None, reason=None, **costos):
        self.deal(pid, symbol, side, volume, 0, abre, magic, dia=dia, anterior=anterior)
        if cierre_magic is None:
            cierre_magic = 0 if mano else magic
        if reason is None:
            reason = 0 if mano else 4
        self.deal(pid, symbol, 1 - side, volume, 1, cierra, cierre_magic, pnl, reason=reason, **costos)

    def abierta(self, pid, symbol, side, volume, hora, magic, pnl):
        self.deal(pid, symbol, side, volume, 0, hora, magic)
        self.posiciones.append(SimpleNamespace(
            ticket=pid, identifier=pid, symbol=symbol, type=side, volume=volume,
            time=_ts(hora), magic=magic, profit=pnl, swap=0.0,
        ))

    def texto(self):
        return self.ctrl.manejar_accion("ganancias")[0]


@pytest.fixture
def e(tmp_path, monkeypatch):
    escenario = _Escenario(tmp_path, monkeypatch)
    yield escenario
    escenario.api.initialize.assert_not_called()


def _secciones(txt):
    titulos = ("🤖 MESA:", "🥇 GOLD_NEXUS:", "₿ NEXUS_BTC_V858:", "Ξ NEXUS_ETH:",
               "📈 NEXUS_US100:", "✋ Manual:", "🔹 Otros")
    out = {}
    actual = "cuenta"
    out[actual] = []
    for linea in txt.splitlines():
        for t in titulos:
            if linea.startswith(t):
                actual = linea.split(":", 1)[0].split(" ", 1)[1]
                out[actual] = []
                break
        out[actual].append(linea)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def cargar_dia_28(e):
    B, S = 0, 1
    e.cerrada(658432992, "US100Cash", B, .8, "07:00", "07:28", 7700000, 19.18, mano=True)
    e.cerrada(658504093, "US100Cash", B, .8, "07:45", "08:11", 7700000, 17.68, mano=True)
    e.cerrada(658550508, "US100Cash", B, .8, "08:15", "08:41", 7700000, -111.32)
    e.cerrada(658618297, "US100Cash", B, .8, "09:00", "10:45", 7700000, 8.08, mano=True)
    e.cerrada(658568748, "ETHUSD", S, 6.31, "08:30", "13:23", 7700000, -79.00)
    e.cerrada(658990067, "ETHUSD", S, 6.21, "20:15", "21:42", 7700000, -122.77)
    e.abierta(658922067, "BTCUSD", B, .1, "18:00", 7700000, 4.66)

    e.cerrada(658747939, "GOLD", S, .05, "10:51", "11:47", 20261124, 6.30, mano=True)
    e.cerrada(658783976, "GOLD", S, .05, "11:47", "17:24", 20261124, -58.71)
    e.abierta(658939365, "GOLD", B, .02, "18:45", 20261124, -14.00)

    e.cerrada(657911045, "BTCUSD", S, .12, "21:00", "10:45", 2026112806, 10.40,
              dia=27, cierre_magic=2026112806, reason=3)
    e.cerrada(658108166, "ETHUSD", S, 3.87, "01:00", "07:28", 2026122606, 26.47)
    e.cerrada(658885336, "ETHUSD", B, 5.03, "15:30", "17:59", 2026122608, 47.68, mano=True)

    e.cerrada(658484896, "GOLD", S, .2, "07:32", "08:05", 0, -200.00)
    e.cerrada(658546829, "GOLD", S, .2, "08:12", "08:52", 0, 280.40)
    e.cerrada(658781831, "US100Cash", B, .9, "11:44", "11:50", 0, 3.17)
    e.cerrada(658851741, "GOLD", S, .2, "13:51", "17:26", 0, -201.60)
    e.cerrada(658851901, "US100Cash", B, .9, "13:52", "17:59", 0, 35.98)
    e.cerrada(658851932, "US100Cash", B, .9, "13:52", "17:59", 0, 36.19)


def test_ganancias_separa_mesa_bots_y_manual_con_operaciones_del_dia(e):
    cargar_dia_28(e)
    e.api.history_deals_get.reset_mock()
    txt = e.texto()
    s = _secciones(txt)

    assert list(s) == ["cuenta", "MESA", "GOLD_NEXUS", "NEXUS_BTC_V858", "NEXUS_ETH",
                       "NEXUS_US100", "Manual"]
    cerrado = sum(d.profit + d.swap + d.commission + d.fee for d in e.deals if d.entry == 1)
    assert f"Cuenta total: {cerrado - 9.34:+.2f} USD (cerrado {cerrado:+.2f} · flotante -9.34)" in txt
    assert "🤖 MESA: -263.49 USD (cerrado -268.15 · flotante +4.66)" in s["MESA"]
    assert "• ETHUSD -201.77" in s["MESA"]
    assert "08:30→13:23 VENTA 6.31 · -79.00" in s["MESA"]
    assert "20:15→21:42 VENTA 6.21 · -122.77" in s["MESA"]
    assert "18:00 COMPRA 0.10 · abierta +4.66" in s["MESA"]

    assert s["GOLD_NEXUS"].splitlines() == [
        "🥇 GOLD_NEXUS: -66.41 USD (cerrado -52.41 · flotante -14.00)",
        "    10:51→11:47 VENTA 0.05 · +6.30 (cerrada a mano)",
        "    11:47→17:24 VENTA 0.05 · -58.71",
        "    18:45 COMPRA 0.02 · abierta -14.00",
    ]
    assert "27/12 21:00→10:45 VENTA 0.12 · +10.40" in s["NEXUS_BTC_V858"]
    assert s["NEXUS_ETH"].splitlines() == [
        "Ξ NEXUS_ETH: +74.15 USD (cerrado +74.15 · flotante +0.00)",
        "    01:00→07:28 VENTA 3.87 · +26.47",
        "    15:30→17:59 COMPRA 5.03 · +47.68 (cerrada a mano)",
    ]
    assert s["NEXUS_US100"] == "📈 NEXUS_US100: sin operaciones"
    assert s["Manual"].splitlines() == [
        "✋ Manual: -45.86 USD (cerrado -45.86 · flotante +0.00)",
        "  • GOLD -121.20",
        "    07:32→08:05 VENTA 0.20 · -200.00",
        "    08:12→08:52 VENTA 0.20 · +280.40",
        "    13:51→17:26 VENTA 0.20 · -201.60",
        "  • US100Cash +75.34",
        "    11:44→11:50 COMPRA 0.90 · +3.17",
        "    13:52→17:59 COMPRA 0.90 · +35.98",
        "    13:52→17:59 COMPRA 0.90 · +36.19",
    ]
    assert "Otros bots y manual" not in txt
    e.api.history_deals_get.assert_called()
    e.tg._call.assert_not_called()


@pytest.mark.parametrize("magic,seccion", [
    (7700000, "MESA"),
    (20261124, "GOLD_NEXUS"),
    (2026112800, "NEXUS_BTC_V858"),
    (2026112808, "NEXUS_BTC_V858"),
    (2026112899, "NEXUS_BTC_V858"),
    (2026122600, "NEXUS_ETH"),
    (2026122699, "NEXUS_ETH"),
    (2026122800, "NEXUS_US100"),
    (2026122899, "NEXUS_US100"),
    (0, "Manual"),
    (2026112799, "Otros (magic 2026112799)"),
    (2026112900, "Otros (magic 2026112900)"),
    (2026122700, "Otros (magic 2026122700)"),
    (2026122900, "Otros (magic 2026122900)"),
    (12345, "Otros (magic 12345)"),
])
def test_ganancias_atribuye_rangos_por_magic_de_apertura(e, magic, seccion):
    # El desorden del historial no cambia quién abrió la posición.
    e.cerrada(1, "US100Cash", 0, .5, "09:00", "10:00", magic, 12.50,
              swap=-.5, commission=-.25)
    e.deals[1].magic = 0  # cierre manual
    e.deals[1].reason = 1
    e.deals.reverse()
    e.abierta(2, "GOLD", 1, .1, "11:00", magic, -3.00)

    txt = e.texto()
    s = _secciones(txt)
    marca = "" if magic == 0 else " (cerrada a mano)"
    assert "09:00→10:00 COMPRA 0.50 · +11.75" + marca in s[seccion]
    assert "11:00 VENTA 0.10 · abierta -3.00" in s[seccion]
    assert "+8.75 USD (cerrado +11.75 · flotante -3.00)" in s[seccion]
    assert txt.count("09:00→10:00") == 1


def test_ganancias_recupera_apertura_anterior_a_la_ventana_reciente(e):
    e.cerrada(1, "BTCUSD", 1, .1, "20:00", "09:00", 2026112808, 150.0, dia=20,
              anterior=True, mano=True)
    txt = e.texto()
    s = _secciones(txt)
    assert "20/12 20:00→09:00 VENTA 0.10 · +150.00 (cerrada a mano)" in s["NEXUS_BTC_V858"]
    assert s["Manual"] == "✋ Manual: sin operaciones"
    e.api.history_deals_get.assert_any_call(position=1)


def test_ganancias_limites_del_dia_parciales_y_depositos(e):
    # 23:59 del día anterior y 00:00 del día siguiente en Guatemala quedan fuera.
    e.cerrada(1, "GOLD", 0, .1, "20:00", "23:59", 20261124, 900.0, dia=27)
    e.deals[-1].time = _ts("23:59", 27)
    e.cerrada(2, "GOLD", 0, .1, "22:00", "00:00", 20261124, 800.0)
    e.deals[-1].time = _ts("00:00", 29)
    e.abierta(3, "GOLD", 0, .05, "08:00", 20261124, 7.0)
    e.deal(3, "GOLD", 1, .05, 1, "09:00", 20261124, 10.0, reason=3)
    e.deal(3, "GOLD", 1, .02, 3, "10:00", 555, 2.0, reason=3)
    e.deals.append(SimpleNamespace(position_id=0, symbol="", entry=0, time=_ts("09:00"),
                                   magic=0, profit=5000, type=2))
    # Manual cerrada por otro magic sigue siendo manual.
    e.cerrada(4, "ETHUSD", 0, 1, "12:00", "12:30", 0, 3.0, cierre_magic=20261124, reason=3)

    txt = e.texto()
    s = _secciones(txt)
    assert "900" not in txt and "800" not in txt and "5000" not in txt
    assert "🥇 GOLD_NEXUS: +19.00 USD (cerrado +12.00 · flotante +7.00)" in s["GOLD_NEXUS"]
    assert "08:00→10:00 COMPRA 0.07 · +12.00 (parcial)" in s["GOLD_NEXUS"]
    assert "08:00 COMPRA 0.05 · abierta +7.00" in s["GOLD_NEXUS"]
    assert "12:00→12:30 COMPRA 1.00 · +3.00" in s["Manual"]
    assert "cerrada a mano" not in txt


def test_ganancias_avisa_si_falla_historial_mt5(e):
    ctrl = e.ctrl
    mt = ctrl.get_mt()
    mt.resumen_dia_cuenta = lambda hoy: {"realizado": 0.0}
    mt.resumen_dia = lambda hoy: {"realizado": 0.0}
    mt.operaciones_dia = lambda hoy: []
    mt.operaciones_cerradas_recientes = lambda: []
    mt._deals_cuenta = MagicMock(side_effect=RuntimeError("sin historial"))
    txt = ctrl._cmd_ganancias()
    assert "🥇 GOLD_NEXUS: historial no disponible" in txt
    assert "sin operaciones" not in txt.split("🥇 GOLD_NEXUS:")[1]


def test_ganancias_muchas_operaciones_de_bots_se_dividen(e):
    for i in range(150):
        e.cerrada(i + 1, "GOLD", 0, .01, "08:00", "09:00", 20261124, 1.0)
    e.ctrl.procesar_update({"message": {"chat": {"id": 123456}, "text": "💰 Ganancias"}})
    enviados = [c.kwargs["text"] for c in e.tg._call.call_args_list if c.args and c.args[0] == "sendMessage"]
    assert len(enviados) > 1
    assert all(len(t.encode("utf-16-le")) // 2 <= 4000 for t in enviados)
    assert "".join(enviados).count("08:00→09:00 COMPRA 0.01 · +1.00") == 150
