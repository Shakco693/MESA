"""Pruebas unitarias del control interactivo de la Mesa desde Telegram."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pandas as pd
import pytest

from mesa.journal import Estado
from mesa.telegram import Telegram
from mesa.telegram_control import (
    ControlTelegram,
    ControlTelegramPoller,
    TTL_CONFIRMACION_S,
    normalizar_comando,
    teclado_principal,
)


@dataclass
class _FakeSettings:
    data_dir: Path
    modo: str = "demo"
    magic: int = 7700000
    simbolos: tuple[str, ...] = ("BTCUSD", "ETHUSD", "GOLD", "US100Cash")
    tz_local: str = "America/El_Salvador"
    riesgo_pct: float = 0.10
    max_posiciones_por_grupo: int = 2
    bloquear_apilamiento_cuenta: bool = True
    panel_port: int = 8777
    miniapp_port: int = 8788


class _FakeTelegram(Telegram):
    def __init__(self, token: str = "fake:token", chat_id: str = "123456"):
        super().__init__(token, chat_id)
        self.calls: list[tuple[str, dict]] = []

    def _call(self, metodo: str, **params):
        self.calls.append((metodo, params))
        if metodo == "sendMessage":
            return {"message_id": len(self.calls)}
        if metodo == "answerCallbackQuery":
            return True
        if metodo == "deleteWebhook":
            return True
        return []


def _pos(ticket=101, symbol="BTCUSD", side=0, volume=0.10, entry=50000.0, sl=49500.0, tp=51500.0, profit=45.0, magic=7700000):
    return SimpleNamespace(
        ticket=ticket, symbol=symbol, type=side, volume=volume,
        price_open=entry, sl=sl, tp=tp, profit=profit, magic=magic,
    )


def _make_mt(posiciones=None, ops_hoy=None):
    mt = MagicMock()
    pos_list = list(posiciones or [])
    mt.cuenta.return_value = SimpleNamespace(
        login=999001, balance=100000.0, equity=100120.0, margin=500.0, margin_free=99620.0
    )
    mt.es_demo.return_value = True
    mt.posiciones_cuenta.return_value = pos_list
    mt.posiciones_propias_todas.return_value = [p for p in pos_list if p.magic == 7700000]
    mt.resumen_dia_cuenta.return_value = {"realizado": 120.5, "pnl_hoy": 165.5, "ops_hoy": 2}
    mt.resumen_dia.return_value = {"realizado": 80.0, "pnl_hoy": 125.0, "ops_hoy": 1}
    mt.operaciones_dia.return_value = list(ops_hoy or [
        {"symbol": "BTCUSD", "pnl": 80.0},
        {"symbol": "GOLD", "pnl": 40.5},
    ])
    mt.info.return_value = SimpleNamespace(
        digits=2, trade_tick_value=1.0, trade_tick_size=1.0,
        volume_min=0.01, volume_step=0.01, volume_max=10.0,
    )
    mt.tick.return_value = SimpleNamespace(bid=50000.0, ask=50010.0)
    mt.spread_usd.return_value = 10.0
    df = pd.DataFrame({
        "high": [50100.0 + i * 5 for i in range(25)],
        "low": [49900.0 + i * 5 for i in range(25)],
        "close": [50000.0 + i * 5 for i in range(25)],
    })
    mt.velas.return_value = df
    mt.para.side_effect = lambda sym: mt
    mt.abrir.return_value = {
        "ticket": 888001, "deal": 999001, "precio": 50010.0, "volumen": 0.25, "sl": 49610.0, "tp": 51010.0
    }
    mt.modificar_sl.return_value = True
    mt.cerrar.side_effect = lambda p: {"ticket": p.ticket, "symbol": p.symbol, "precio": 50200.0}
    mt.cerrar_todo.return_value = [{"ticket": 101, "symbol": "BTCUSD", "precio": 50200.0}]
    return mt


def _make_ctrl(tmp_path: Path, mt=None, clock=None):
    s = _FakeSettings(data_dir=tmp_path)
    est = Estado(tmp_path / "state.json")
    tg = _FakeTelegram()
    ctrl = ControlTelegram(s, tg, est, lambda: mt, clock=clock or (lambda: 1000.0))
    return ctrl, tg, est, s


def test_normalizar_todos_los_botones_y_comandos():
    casos = [
        ("🟢 Comprar", "comprar"), ("comprar", "comprar"), ("/comprar", "comprar"),
        ("🔴 Vender", "vender"), ("VENDER", "vender"), ("/vender@MiBot", "vender"),
        ("📈 Grafico", "grafico"), ("Gráfico", "grafico"), ("/grafico", "grafico"),
        ("📊 Estado", "estado"), ("Estado", "estado"), ("/estado", "estado"),
        ("💼 Posiciones", "posiciones"), ("posiciones", "posiciones"), ("/posiciones", "posiciones"),
        ("🏠 Menu", "menu"), ("Menú", "menu"), ("/start", "menu"), ("/menu", "menu"),
        ("💰 Ganancias", "ganancias"), ("ganancias", "ganancias"), ("/ganancias", "ganancias"),
        ("🏆 Winner", "winner"), ("winner", "winner"), ("/winner", "winner"),
        ("🛡️ BE todo", "be_todo"), ("be todo", "be_todo"), ("/be", "be_todo"),
        ("🎯 Plan", "plan"), ("plan", "plan"), ("/plan", "plan"),
        ("⏯️ Robot ON/OFF", "robot_toggle"), ("Robot ON/OFF", "robot_toggle"), ("/robot", "robot_toggle"),
        ("/pausa", "pausa"), ("/reanudar", "reanudar"), ("/cerrar_todo", "cerrar_todo"),
    ]
    for texto, esperado in casos:
        assert normalizar_comando(texto) == esperado, f"Falló {texto!r}"
    assert normalizar_comando("hola mundo cualquiera") is None


def test_rechaza_chat_no_autorizado_en_mensaje_y_callback(tmp_path):
    mt = _make_mt([_pos()])
    ctrl, tg, est, _ = _make_ctrl(tmp_path, mt=mt)
    r1 = ctrl.procesar_update({"message": {"chat": {"id": 999999}, "text": "⏯️ Robot ON/OFF"}})
    r2 = ctrl.procesar_update({"callback_query": {"id": "cb1", "from": {"id": 999999}, "message": {"chat": {"id": 999999}}, "data": "ord_prev:BUY:BTCUSD"}})
    assert r1 is None
    assert r2 is None
    assert est["pausado"] is False
    assert tg.calls == []
    mt.abrir.assert_not_called()


def test_menu_y_teclado_5_filas(tmp_path):
    mt = _make_mt([_pos()])
    ctrl, tg, _, _ = _make_ctrl(tmp_path, mt=mt)
    res = ctrl.procesar_update({"message": {"chat": {"id": 123456}, "text": "/start"}})
    assert res is not None
    assert "Control MESA" in res["texto"]
    kb = res["reply_markup"]["keyboard"]
    assert len(kb) == 3
    assert [b["text"] for b in kb[0]] == ["🟢 Comprar", "🔴 Vender"]
    assert [b["text"] for b in kb[1]] == ["📊 Estado", "💼 Posiciones", "💰 Ganancias"]
    assert [b["text"] for b in kb[2]] == ["🎯 Plan", "⏯️ Robot ON/OFF"]


def test_estado_ganancias_grafico_plan(tmp_path, monkeypatch):
    mt = _make_mt([_pos(ticket=101, profit=55.0)])
    ctrl, _, _, _ = _make_ctrl(tmp_path, mt=mt)

    # Estado
    txt_est, _ = ctrl.manejar_accion("estado")
    assert "Balance: USD 100,000.00" in txt_est
    assert "Margen usado: USD 500.00" in txt_est
    assert "ACTIVO" in txt_est

    # Ganancias
    txt_gan, _ = ctrl.manejar_accion("ganancias")
    assert "Ganancias de hoy" in txt_gan
    assert "BTCUSD" in txt_gan
    assert "XAUUSD" in txt_gan

    # Grafico
    txt_gr, _ = ctrl.manejar_accion("grafico")
    assert "http://127.0.0.1:8777/grafico" in txt_gr
    assert "http://127.0.0.1:8788/app" in txt_gr
    assert "Bid 50,000.00" in txt_gr

    # Plan
    fake_analisis = {
        "digitos": 2, "tf_real": "M15",
        "plan_entrada": {
            "accion": "ENTRAR COMPRA", "lado": "COMPRA",
            "entrada": 4274.0, "entrada_zona": [4274.0, 4267.0],
            "sl": 4255.0, "tp1": 4280.0, "tp": 4284.0,
        },
    }
    monkeypatch.setattr("mesa.telegram_control.construir_analisis_grafico", lambda *a, **kw: fake_analisis)
    txt_plan, _ = ctrl.manejar_accion("plan")
    assert "Par: XAUUSD" in txt_plan
    assert "operación: Compra" in txt_plan


def test_robot_toggle_persiste_en_estado(tmp_path):
    ctrl, _, est, _ = _make_ctrl(tmp_path, mt=None)
    assert est["pausado"] is False
    t1, _ = ctrl.manejar_accion("robot_toggle")
    assert "PAUSADO" in t1 and est["pausado"] is True
    t2, _ = ctrl.manejar_accion("robot_toggle")
    assert "ACTIVO" in t2 and est["pausado"] is False


def test_be_todo_con_confirmacion_y_cancelacion(tmp_path):
    p_ok = _pos(ticket=201, entry=50000.0, sl=49500.0, profit=60.0)
    p_ya_be = _pos(ticket=202, entry=50000.0, sl=50050.0, profit=80.0)
    mt = _make_mt([p_ok, p_ya_be])
    ctrl, _, _, _ = _make_ctrl(tmp_path, mt=mt)

    txt, kb = ctrl.manejar_accion("be_todo")
    assert "#201" in txt and "#202" not in txt
    cb_confirm = kb["inline_keyboard"][0][0]["callback_data"]
    assert cb_confirm.startswith("be_all_confirm:")
    mt.modificar_sl.assert_not_called()

    # Confirmar
    res_txt, _ = ctrl.manejar_callback(cb_confirm)
    assert "#201" in res_txt and "SL en BE" in res_txt
    mt.modificar_sl.assert_called_once_with(p_ok, 50000.0)

    # Reusar el mismo token no debe re-ejecutar
    res_dup, _ = ctrl.manejar_callback(cb_confirm)
    assert "expirada" in res_dup.lower()


def test_winner_proteger_ganadoras(tmp_path):
    p_win = _pos(ticket=301, entry=50000.0, sl=49500.0, profit=120.0)
    mt = _make_mt([p_win])
    ctrl, _, _, _ = _make_ctrl(tmp_path, mt=mt)

    txt, kb = ctrl.manejar_accion("winner")
    assert "#301" in txt
    cb = kb["inline_keyboard"][0][0]["callback_data"]
    assert cb.startswith("win_confirm:")
    res, _ = ctrl.manejar_callback(cb)
    assert "#301" in res and "protegido" in res
    mt.modificar_sl.assert_called_once()


def test_posiciones_botones_inline_y_cierre_confirmado(tmp_path):
    p_prop = _pos(ticket=401, profit=30.0, magic=7700000)
    p_ajena = _pos(ticket=402, profit=15.0, magic=2026122600)
    mt = _make_mt([p_prop, p_ajena])
    ctrl, _, _, _ = _make_ctrl(tmp_path, mt=mt)

    txt, kb = ctrl.manejar_accion("posiciones")
    assert "#401" in txt and "#402" in txt
    # Solo la posición propia de MESA tiene botones inline
    assert len(kb["inline_keyboard"]) == 1
    close_cb = kb["inline_keyboard"][0][-1]["callback_data"]
    assert close_cb == "close_ask:401"

    ask_txt, ask_kb = ctrl.manejar_callback(close_cb)
    assert "Confirmas CERRAR" in ask_txt
    exec_cb = ask_kb["inline_keyboard"][0][0]["callback_data"]
    done_txt, _ = ctrl.manejar_callback(exec_cb)
    assert "cerrada @ 50,200.00" in done_txt
    mt.cerrar.assert_called_once_with(p_prop)


def test_comprar_flujo_2_pasos_y_bloqueo_anti_cobertura(tmp_path):
    # Caso 1: sin conflicto -> preview -> confirmar -> ejecuta abrir()
    now = [1000.0]
    mt = _make_mt([])
    ctrl, _, _, _ = _make_ctrl(tmp_path, mt=mt, clock=lambda: now[0])

    txt1, kb1 = ctrl.manejar_accion("comprar")
    assert "Selecciona el par" in txt1
    mt.abrir.assert_not_called()

    txt2, kb2 = ctrl.manejar_callback("ord_prev:BUY:BTCUSD")
    assert "Preview COMPRA — BTCUSD" in txt2
    assert "SL:" in txt2 and "TP:" in txt2 and "Lotes:" in txt2
    mt.abrir.assert_not_called()

    exec_cb = kb2["inline_keyboard"][0][0]["callback_data"]
    txt3, _ = ctrl.manejar_callback(exec_cb)
    assert "COMPRA ejecutada en BTCUSD" in txt3
    assert "#888001" in txt3
    mt.abrir.assert_called_once()

    # Token de un solo uso
    txt_dup, _ = ctrl.manejar_callback(exec_cb)
    assert "expirada" in txt_dup.lower()
    assert mt.abrir.call_count == 1

    # Caso 2: token expirado por TTL
    _, kb_exp = ctrl.manejar_callback("ord_prev:SELL:ETHUSD")
    now[0] += TTL_CONFIRMACION_S + 10.0
    txt_exp, _ = ctrl.manejar_callback(kb_exp["inline_keyboard"][0][0]["callback_data"])
    assert "expirada" in txt_exp.lower()

    # Caso 3: bloqueo anti-cobertura (ya hay BUY en BTCUSD, intentar SELL bloqueado)
    mt_hedge = _make_mt([_pos(ticket=501, symbol="BTCUSD", side=0)])
    ctrl_h, _, _, _ = _make_ctrl(tmp_path, mt=mt_hedge)
    txt_blk, _ = ctrl_h.manejar_callback("ord_prev:SELL:BTCUSD")
    assert "bloqueada" in txt_blk.lower()
    assert "anti-cobertura" in txt_blk.lower()
    mt_hedge.abrir.assert_not_called()


def test_mt5_desconectado_no_explota(tmp_path):
    ctrl, _, _, _ = _make_ctrl(tmp_path, mt=None)
    for acc in ("estado", "posiciones", "ganancias", "winner", "be_todo", "cerrar_todo"):
        txt, _ = ctrl.manejar_accion(acc)
        assert "MT5 no conectado" in txt


def test_poller_offset_y_backoff_409(tmp_path):
    ctrl, tg, est, _ = _make_ctrl(tmp_path, mt=None)
    updates_seq = [
        [{"update_id": 50, "message": {"chat": {"id": 123456}, "text": "⏯️ Robot ON/OFF"}}],
    ]

    def fake_call(metodo, **params):
        tg.calls.append((metodo, params))
        if metodo == "getUpdates":
            return updates_seq.pop(0)
        return {"message_id": 1}

    tg._call = fake_call
    poller = ControlTelegramPoller(ctrl, poll_timeout=1)
    poller._poll_una_vez()
    assert est["tg_offset"] == 51
    assert est["pausado"] is True

    # Simular error 409 en _bucle y verificar backoff sin colgar
    calls = [0]
    def fail_409(metodo, **params):
        if metodo == "deleteWebhook":
            return True
        calls[0] += 1
        if calls[0] >= 2:
            poller.detener()
        raise RuntimeError("Telegram getUpdates: 409 Conflict")

    tg._call = fail_409
    poller._stop.wait = lambda t: None  # no dormir en test
    poller._bucle()
    assert poller._backoff >= 5.0


def test_telegram_permite_comprar_junto_a_manual_y_bloquea_opuesta(tmp_path):
    """Con una compra manual (magic=0) abierta en ETHUSD, Telegram permite otra COMPRA en ETHUSD
    pero mantiene el bloqueo anti-cobertura ante una VENTA."""
    manual_eth = _pos(ticket=701, symbol="ETHUSD", side=0, magic=0)
    mt = _make_mt([manual_eth])
    ctrl, _, _, _ = _make_ctrl(tmp_path, mt=mt)

    # Misma dirección (BUY) -> preview + confirmar -> ejecuta abrir()
    txt_prev, kb_prev = ctrl.manejar_callback("ord_prev:BUY:ETHUSD")
    assert "Preview COMPRA — ETHUSD" in txt_prev
    exec_cb = kb_prev["inline_keyboard"][0][0]["callback_data"]
    txt_exec, _ = ctrl.manejar_callback(exec_cb)
    assert "COMPRA ejecutada en ETHUSD" in txt_exec
    mt.abrir.assert_called_once()

    # Dirección opuesta (SELL) -> bloqueada por anti-cobertura
    txt_blk, _ = ctrl.manejar_callback("ord_prev:SELL:ETHUSD")
    assert "bloqueada" in txt_blk.lower()
    assert "anti-cobertura" in txt_blk.lower()
    assert mt.abrir.call_count == 1
