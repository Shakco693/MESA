"""Pruebas del formato de alertas de Telegram y del envío deduplicado de Planes de Entrada SMC."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from mesa.runner import (
    PLAN_TELEGRAM_AUTO,
    notificar_plan_entrada_desde_plan,
    notificar_plan_entrada_grafico,
    notificar_senal_ejecutada,
)
from mesa.telegram import (
    calcular_pips,
    es_plan_entrada_accionable,
    formatear_alerta_telegram_operacion,
    formatear_plan_entrada_telegram,
    formatear_senal,
    normalizar_par_telegram,
)


class _FakeTg:
    def __init__(self, activo: bool = True):
        self._activo = activo
        self.mensajes: list[str] = []

    @property
    def activo(self) -> bool:
        return self._activo

    def enviar(self, texto: str) -> int | None:
        if not self._activo:
            return None
        self.mensajes.append(texto)
        return len(self.mensajes)


class _FakeEstado:
    def __init__(self):
        self.d: dict = {}

    def __getitem__(self, k):
        return self.d[k]

    def __setitem__(self, k, v):
        self.d[k] = v


def test_formato_exacto_ejemplo_usuario_xauusd():
    esperado = (
        "Par: XAUUSD 📊\n"
        "operación: Compra\n"
        "Entry: 4274 4267\n"
        "SL: 4255\n"
        "TP2 4284 100pips ✅"
    )
    txt_gold = formatear_alerta_telegram_operacion(
        "GOLD",
        "COMPRA",
        (4274, 4267),
        4255,
        tp2=4284,
        digitos=2,
    )
    txt_xau = formatear_alerta_telegram_operacion(
        "XAUUSD",
        "Compra",
        [4274.0, 4267.0],
        4255.0,
        tp2=4284.0,
        digitos=2,
    )
    assert txt_gold == esperado
    assert txt_xau == esperado
    assert calcular_pips("GOLD", 4274, 4284) == 100
    assert calcular_pips("XAUUSD", 4274, 4284) == 100


def test_normalizar_par_y_pips_cripto_e_indices():
    assert normalizar_par_telegram("GOLD") == "XAUUSD"
    assert normalizar_par_telegram("BTCUSD") == "BTCUSD"
    assert normalizar_par_telegram("ETHUSD") == "ETHUSD"
    assert normalizar_par_telegram("US100Cash") == "US100Cash"

    assert calcular_pips("BTCUSD", 50000, 50500) == 500
    assert calcular_pips("ETHUSD", 2500, 2545) == 45
    assert calcular_pips("US100Cash", 21000, 21120) == 120


def test_formato_venta_con_tp1_y_tp2():
    txt = formatear_alerta_telegram_operacion(
        "BTCUSD",
        "VENTA",
        50200.5,
        50800.5,
        tp1=49000.5,
        tp2=46600.5,
        digitos=2,
        fuente="Motor: MOM_H1 · Ticket #12345",
    )
    lineas = txt.splitlines()
    assert lineas == [
        "Par: BTCUSD 📊",
        "operación: Venta",
        "Entry: 50200.5",
        "SL: 50800.5",
        "TP1 49000.5 1200pips ✅",
        "TP2 46600.5 3600pips ✅",
        "Motor: MOM_H1 · Ticket #12345",
    ]


def test_formatear_senal_estrategia_usa_formato_compacto():
    dec = SimpleNamespace(
        accion="COMPRA",
        entrada=50015.45,
        sl=49426.47,
        tp=57083.20,
        rr=12.0,
        confianza=82,
        confianza_det=80,
        llm="ok",
        motivo="ruptura H1",
    )
    txt = formatear_senal(
        dec,
        "BTCUSD",
        riesgo_usd=75.0,
        volumen=0.13,
        modo="DEMO",
        ejecucion="NO ejecutada (cupo lleno)",
        noticias="sin eventos",
        sentimiento="neutro",
        digitos=2,
    )
    lineas = txt.splitlines()
    assert lineas[0] == "Par: BTCUSD 📊"
    assert lineas[1] == "operación: Compra"
    assert lineas[2] == "Entry: 50015.45"
    assert lineas[3] == "SL: 49426.47"
    assert lineas[4] == "TP 57083.2 7068pips ✅"
    assert "MESA (DEMO)" in lineas[5]


def test_formatear_plan_entrada_telegram_y_filtro_accionable():
    plan_compra = {
        "accion": "ENTRAR COMPRA",
        "lado": "COMPRA",
        "entrada": 4274.0,
        "entrada_zona": [4274.0, 4267.0],
        "sl": 4255.0,
        "tp1": 4279.0,
        "tp": 4284.0,
    }
    assert es_plan_entrada_accionable(plan_compra)
    txt = formatear_plan_entrada_telegram(plan_compra, "GOLD", tf="M15", digitos=2)
    assert txt is not None
    assert txt.splitlines() == [
        "Par: XAUUSD 📊",
        "operación: Compra",
        "Entry: 4274 4267",
        "SL: 4255",
        "TP1 4279 50pips ✅",
        "TP2 4284 100pips ✅",
        "Plan de Entrada SMC (M15) · ENTRAR COMPRA",
    ]

    # ESPERAR y POSICIÓN ABIERTA no deben enviar alerta de plan nuevo
    assert not es_plan_entrada_accionable({"accion": "ESPERAR", "lado": None, "entrada": None, "sl": None, "tp": None})
    assert formatear_plan_entrada_telegram({"accion": "ESPERAR", "lado": None}, "GOLD") is None
    assert not es_plan_entrada_accionable({
        "accion": "POSICIÓN ABIERTA", "lado": "COMPRA", "entrada": 4274.0, "sl": 4255.0, "tp": 4284.0,
    })


def test_deduplicacion_plan_entrada_mismo_plan_vs_plan_nuevo():
    tg = _FakeTg()
    est = _FakeEstado()

    plan_esperar = {
        "accion": "ESPERAR COMPRA",
        "lado": "COMPRA",
        "entrada": 4274.0,
        "entrada_zona": [4274.0, 4267.0],
        "sl": 4255.0,
        "tp1": 4279.0,
        "tp": 4284.0,
    }
    # 0. ESPERAR COMPRA y ESPERAR VENTA NO deben enviarse a Telegram
    assert notificar_plan_entrada_desde_plan(plan_esperar, "GOLD", tg, est, ahora_ts=950.0) is None
    assert notificar_plan_entrada_desde_plan({**plan_esperar, "accion": "ESPERAR VENTA", "lado": "VENTA"}, "GOLD", tg, est, ahora_ts=960.0) is None
    assert len(tg.mensajes) == 0

    plan1 = {**plan_esperar, "accion": "ENTRAR COMPRA"}

    # 0b. Envío automático desactivado por defecto: NO envía aunque sea ENTRAR COMPRA
    assert PLAN_TELEGRAM_AUTO is False
    assert notificar_plan_entrada_desde_plan(plan1, "GOLD", tg, est, ahora_ts=990.0) is None
    assert len(tg.mensajes) == 0

    # 1. Con permitir_auto=True explícito, primer envío ENTRAR COMPRA: debe enviarse
    m1 = notificar_plan_entrada_desde_plan(plan1, "GOLD", tg, est, ahora_ts=1000.0, permitir_auto=True)
    assert m1 == 1
    assert len(tg.mensajes) == 1

    # 2. Mismo plan 30 segundos después: NO debe reenviar
    m2 = notificar_plan_entrada_desde_plan(plan1, "GOLD", tg, est, ahora_ts=1030.0, permitir_auto=True)
    assert m2 is None
    assert len(tg.mensajes) == 1

    # 3. Micro-ruido de precio (+0.40 USD en GOLD) dentro del cooldown: NO debe reenviar
    plan1_ruido = {**plan1, "entrada": 4274.4, "entrada_zona": None, "sl": 4255.3}
    m3 = notificar_plan_entrada_desde_plan(plan1_ruido, "GOLD", tg, est, ahora_ts=1060.0, permitir_auto=True)
    assert m3 is None
    assert len(tg.mensajes) == 1

    # 4. Plan nuevo con distinto entry/SL (desplazamiento real): SÍ debe enviar
    plan_entrar = plan1
    plan_nuevo_nivel = {**plan_entrar, "entrada": 4295.0, "entrada_zona": [4295.0, 4288.0], "sl": 4272.0, "tp": 4330.0}
    m5 = notificar_plan_entrada_desde_plan(plan_nuevo_nivel, "GOLD", tg, est, ahora_ts=1180.0, permitir_auto=True)
    assert m5 == 2
    assert len(tg.mensajes) == 2

    # 5. Cambio de dirección COMPRA -> VENTA: SÍ debe enviar
    plan_venta = {
        "accion": "ENTRAR VENTA",
        "lado": "VENTA",
        "entrada": 4290.0,
        "entrada_zona": [4290.0, 4296.0],
        "sl": 4310.0,
        "tp1": 4260.0,
        "tp": 4230.0,
    }
    m6 = notificar_plan_entrada_desde_plan(plan_venta, "GOLD", tg, est, ahora_ts=1240.0, permitir_auto=True)
    assert m6 == 3
    assert len(tg.mensajes) == 3
    assert "operación: Venta" in tg.mensajes[-1]


def test_notificar_plan_entrada_grafico_e2e_con_velas(tmp_path: Path):
    # Generar serie alcista clara en M15 y H1 para que construir_analisis_grafico produzca plan accionable
    velas_m15 = []
    velas_h1 = []
    t0 = 1_760_000_000_000
    px = 4200.0
    for i in range(180):
        # Tendencia alcista con retrocesos ordenados para swings/OBs
        pullback = -3.0 if (i % 15 in (10, 11)) else 0.9
        o = px
        c = px + pullback
        h = max(o, c) + 1.8
        l = min(o, c) - 1.5
        velas_m15.append([t0 + i * 900_000, round(o, 2), round(h, 2), round(l, 2), round(c, 2)])
        px = c
    px_h1 = 4150.0
    for i in range(120):
        o = px_h1
        c = px_h1 + 1.4
        velas_h1.append([t0 + i * 3_600_000, round(o, 2), round(c + 2.5, 2), round(o - 1.5, 2), round(c, 2)])
        px_h1 = c

    (tmp_path / "grafico_GOLD.json").write_text(
        json.dumps({"simbolo": "GOLD", "digitos": 2, "M15": {"velas": velas_m15}, "H1": {"velas": velas_h1}}),
        encoding="utf-8",
    )

    tg = _FakeTg()
    est = _FakeEstado()

    # Por defecto el envío automático del Plan de Entrada SMC está apagado (solo gráfico + botón 🎯 Plan)
    assert notificar_plan_entrada_grafico(tmp_path, "GOLD", tg, est, tf="M15", ahora_ts=4950.0) is None
    assert len(tg.mensajes) == 0

    first = notificar_plan_entrada_grafico(tmp_path, "GOLD", tg, est, tf="M15", ahora_ts=5000.0, permitir_auto=True)
    assert first == 1
    assert len(tg.mensajes) == 1
    assert "Par: XAUUSD 📊" in tg.mensajes[0]
    assert "operación: Compra" in tg.mensajes[0]
    assert "Plan de Entrada SMC (M15)" in tg.mensajes[0]

    # Llamada repetida sobre el mismo gráfico: deduplicada
    second = notificar_plan_entrada_grafico(tmp_path, "GOLD", tg, est, tf="M15", ahora_ts=5060.0, permitir_auto=True)
    assert second is None
    assert len(tg.mensajes) == 1


def test_notificar_senal_solo_envia_cuando_operacion_se_ejecuta():
    tg = _FakeTg()
    est = _FakeEstado()
    dec = SimpleNamespace(
        accion="VENTA",
        entrada=27600.0,
        sl=27660.0,
        tp=27420.0,
        rr=3.0,
        confianza=85,
        confianza_det=85,
        llm="ok",
        motivo="pullback M15",
    )

    # 1. Señales bloqueadas o descartadas (NO ejecutadas): NO envían Telegram
    for mot in (
        "BLOQUEADO_APILAMIENTO_SIMBOLO",
        "DESCARTADA_TARDE",
        "DESVIACION_PRECIO (0.31R > 0.25R)",
        "ERROR al abrir: Market closed",
    ):
        mid, det = notificar_senal_ejecutada(
            ejecutada=False,
            alerta_estrategia_enviada=False,
            msg_id_est=None,
            tg=tg,
            est=est,
            sym="US100Cash",
            clave_av="VENTA|2026-12-28T18:00:00",
            motivo=mot,
            dec=dec,
            riesgo_usd=200.0,
            vol=0.33,
            modo="REAL",
            ejecucion=f"NO ejecutada ({mot})",
            noticias="sin eventos",
            sentimiento="neutro",
            digitos=2,
        )
        assert mid is None
        assert "telegram=omitida (no ejecutada)" in det
    assert len(tg.mensajes) == 0
    assert est.d.get("avisos") is None

    # 2. Operación realmente ejecutada (sin alerta específica previa): SÍ envía formato compacto
    mid_ok, det_ok = notificar_senal_ejecutada(
        ejecutada=True,
        alerta_estrategia_enviada=False,
        msg_id_est=None,
        tg=tg,
        est=est,
        sym="US100Cash",
        clave_av="VENTA|2026-12-28T18:00:00",
        motivo="ok",
        dec=dec,
        riesgo_usd=200.0,
        vol=0.33,
        modo="REAL",
        ejecucion="ORDEN ABIERTA US100Cash ticket 999111 @ 27600.00 SL 27660.00 TP 27420.00",
        noticias="sin eventos",
        sentimiento="neutro",
        digitos=2,
    )
    assert mid_ok == 1
    assert det_ok == "ok; telegram=ok"
    assert len(tg.mensajes) == 1
    assert "Par: US100Cash 📊" in tg.mensajes[0]
    assert "operación: Venta" in tg.mensajes[0]
    assert "Entry: 27600" in tg.mensajes[0]
    assert "SL: 27660" in tg.mensajes[0]
    assert "TP 27420 180pips ✅" in tg.mensajes[0]
    assert est.d["avisos"]["US100Cash"] == "VENTA|2026-12-28T18:00:00"

    # 3. Operación ya avisada por su motor específico (AGIL/MOM/ORB/SQZ/PA/DON/DIA): no duplica
    mid_est, det_est = notificar_senal_ejecutada(
        ejecutada=True,
        alerta_estrategia_enviada=True,
        msg_id_est=42,
        tg=tg,
        est=est,
        sym="GOLD",
        clave_av="COMPRA|2026-12-28T18:00:00",
        motivo="ok",
        dec=dec,
        riesgo_usd=200.0,
        vol=0.20,
        modo="REAL",
        ejecucion="ORDEN ABIERTA GOLD ticket 999222 @ 3590.00 SL 3580.00 TP 3620.00",
        noticias="sin eventos",
        sentimiento="neutro",
        digitos=2,
    )
    assert mid_est == 42
    assert det_est == "ok; telegram=ok"
    assert len(tg.mensajes) == 1

