"""Tests unitarios y de integración para el gráfico TradingView / SMC de MESA."""
from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

from mesa.estructura_grafico import (
    calcular_atr,
    calcular_lineas_tendencia,
    construir_analisis_grafico,
    detectar_bos_choch,
    detectar_swings,
    detectar_zonas_y_liquidez,
)
from mesa.panel import crear_servidor


def _velas_sinteticas() -> list[dict]:
    """Serie OHLC con tendencia alcista (BOS ▲), techo igual (EQH) y reversión bajista (CHoCH ▼ + BOS ▼)."""
    # Precios de cierre que forman pivotes claros: subida -> pullback -> nuevo máximo -> caída fuerte
    puntos = [
        100, 102, 105, 109, 112, 110, 107, 106, 108, 111,
        115, 119, 122, 120, 116, 114, 117, 121, 126, 130,
        128, 125, 123, 126, 130, 129, 124, 118, 112, 108,
        111, 114, 113, 107, 101, 97, 99, 103, 100, 94,
        90, 92, 95, 91, 86,
    ]
    base_t = 1_700_000_000
    velas = []
    for i, c in enumerate(puntos):
        o = puntos[i - 1] if i > 0 else c - 1
        hi = max(o, c) + 1.2
        lo = min(o, c) - 1.2
        # Inyectar un gap FVG alcista en vela 11 y un doble techo cercano en 19 y 24
        if i == 11:
            lo = puntos[i - 2] + 3.0
            hi = lo + 4.0
            o = lo + 0.5
            c = hi - 0.5
        velas.append({
            "time": base_t + i * 900,
            "open": float(o),
            "high": float(hi),
            "low": float(lo),
            "close": float(c),
        })
    return velas


def test_detectar_swings_y_etiquetas_estructura():
    velas = _velas_sinteticas()
    atrs = calcular_atr(velas)
    swings = detectar_swings(velas, atrs, pivot_len=2, min_atr_mult=0.2, digitos=2)
    assert len(swings) >= 6
    kinds = {s["kind"] for s in swings}
    tags = {s["tag"] for s in swings}
    assert kinds == {"SH", "SL"}
    assert "HH" in tags and "HL" in tags
    assert "LL" in tags or "LH" in tags


def test_detectar_bos_y_choch_por_cierre():
    velas = _velas_sinteticas()
    atrs = calcular_atr(velas)
    swings = detectar_swings(velas, atrs, pivot_len=2, min_atr_mult=0.2, digitos=2)
    eventos, trend = detectar_bos_choch(velas, swings, pivot_len=2, digitos=2)

    tipos = [e["tipo"] for e in eventos]
    assert "BOS" in tipos, f"Se esperaba BOS, obtenido: {eventos}"
    assert "CHoCH" in tipos, f"Se esperaba CHoCH al girar tendencia, obtenido: {eventos}"
    assert trend == -1, "La serie termina en tendencia bajista"
    for e in eventos:
        assert e["t2"] > e["t1"]
        assert e["dir"] in (1, -1)


def test_lineas_tendencia_proyectadas():
    velas = _velas_sinteticas()
    atrs = calcular_atr(velas)
    swings = detectar_swings(velas, atrs, pivot_len=2, min_atr_mult=0.2, digitos=2)
    lineas = calcular_lineas_tendencia(velas, swings, tf="M15", digitos=2)
    assert len(lineas) >= 1
    for tl in lineas:
        assert tl["t_proj"] > tl["t2"] > tl["t1"]
        assert tl["dir"] in (1, -1)


def test_zonas_ob_fvg_y_liquidez():
    velas = _velas_sinteticas()
    atrs = calcular_atr(velas)
    swings = detectar_swings(velas, atrs, pivot_len=2, min_atr_mult=0.2, digitos=2)
    eventos, _ = detectar_bos_choch(velas, swings, pivot_len=2, digitos=2)
    zonas, liquidez = detectar_zonas_y_liquidez(velas, swings, eventos, atrs, digitos=2)
    assert any(z["tipo"] == "OB" for z in zonas), "Debe detectar al menos un Order Block"
    for z in zonas:
        assert z["hi"] > z["lo"]
        assert 0 <= z["mitigado_pct"] <= 100
    assert isinstance(liquidez, list)


def test_construir_analisis_y_http_panel(tmp_path: Path):
    data_dir = tmp_path / "data"
    log_dir = tmp_path / "logs"
    data_dir.mkdir()
    log_dir.mkdir()

    velas = _velas_sinteticas()
    raw_velas = [
        [v["time"] * 1000, v["open"], v["high"], v["low"], v["close"], None, None]
        for v in velas
    ]
    (data_dir / "grafico_BTCUSD.json").write_text(
        json.dumps({
            "simbolo": "BTCUSD",
            "digitos": 2,
            "generado": "2026-12-25T18:00:00+00:00",
            "M15": {"velas": raw_velas, "cruces": []},
            "H1": {"velas": raw_velas, "cruces": []},
            "H4": {"velas": raw_velas, "cruces": []},
        }),
        encoding="utf-8",
    )
    (data_dir / "panel.json").write_text(
        json.dumps({
            "simbolo": "BTCUSD",
            "mt5_ok": True,
            "bid": 86.0,
            "ask": 86.5,
            "spread": 0.5,
            "posiciones": [
                {
                    "ticket": 123456,
                    "simbolo": "BTCUSD",
                    "lado": "VENTA",
                    "volumen": 0.25,
                    "precio": 95.0,
                    "sl": 93.0,
                    "tp": 80.0,
                    "pnl": 42.5,
                }
            ],
            "instrumentos": [
                {
                    "simbolo": "BTCUSD",
                    "estrategia": "AGIL",
                    "estado_estrategia": "ACTIVA",
                    "ultimo": {"accion": "ESPERAR", "confianza": 55, "motivo_ejecucion": "test"},
                }
            ],
        }),
        encoding="utf-8",
    )

    analisis = construir_analisis_grafico(data_dir, simbolo="BTCUSD", tf="M15", velas=200)
    assert analisis["simbolo"] == "BTCUSD"
    assert analisis["tf_real"] == "M15"
    assert len(analisis["velas"]) == len(velas)
    assert len(analisis["operaciones"]) == 1
    assert analisis["operaciones"][0]["be_activo"] is True
    assert analisis["hud"]["pnl_flotante"] == 42.5

    # Servidor HTTP real en puerto efímero
    srv = crear_servidor(data_dir, log_dir, host="127.0.0.1", port=0)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"

        with urllib.request.urlopen(f"{base}/api/grafico?simbolo=BTCUSD&tf=M15&velas=200", timeout=5) as r:
            assert r.status == 200
            body = json.loads(r.read().decode("utf-8"))
            assert body["simbolo"] == "BTCUSD"
            assert "eventos" in body and "tendencias" in body and "zonas" in body and "hud" in body

        # Compatibilidad con el endpoint legado ?s=BTCUSD
        with urllib.request.urlopen(f"{base}/api/grafico?s=BTCUSD", timeout=5) as r:
            assert r.status == 200
            legacy = json.loads(r.read().decode("utf-8"))
            assert "M15" in legacy and "H1" in legacy

        # HTML del gráfico TradingView
        with urllib.request.urlopen(f"{base}/grafico", timeout=5) as r:
            assert r.status == 200
            html = r.read().decode("utf-8")
            assert "lightweight-charts" in html
            assert "BOS / CHoCH" in html

        # HTML del panel principal con botón y sección embebida
        with urllib.request.urlopen(f"{base}/", timeout=5) as r:
            assert r.status == 200
            panel_html = r.read().decode("utf-8")
            assert 'id="b-grafico-tv"' in panel_html
            assert 'id="tv-panel-sec"' in panel_html
    finally:
        srv.shutdown()
        srv.server_close()


def test_zonas_frescas_filtradas_y_plan_entrada(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    velas = _velas_sinteticas()
    raw_velas = [
        [v["time"] * 1000, v["open"], v["high"], v["low"], v["close"], None, None]
        for v in velas
    ]
    (data_dir / "grafico_BTCUSD.json").write_text(
        json.dumps({
            "simbolo": "BTCUSD",
            "digitos": 2,
            "generado": "2026-12-26T04:55:00+00:00",
            "M15": {"velas": raw_velas, "cruces": []},
            "H1": {"velas": raw_velas, "cruces": []},
            "H4": {"velas": raw_velas, "cruces": []},
        }),
        encoding="utf-8",
    )
    (data_dir / "panel.json").write_text(
        json.dumps({"simbolo": "BTCUSD", "mt5_ok": True, "posiciones": [], "instrumentos": []}),
        encoding="utf-8",
    )

    analisis = construir_analisis_grafico(data_dir, simbolo="BTCUSD", tf="M15", velas=200)
    zonas = analisis["zonas"]
    # Ninguna zona activa por defecto debe estar mitigada >= 85%
    assert all(z["mitigado_pct"] < 85 for z in zonas)
    # Maximo 2 zonas de OFERTA arriba y maximo 2 de DEMANDA abajo
    assert sum(1 for z in zonas if z.get("rol") == "OFERTA") <= 2
    assert sum(1 for z in zonas if z.get("rol") == "DEMANDA") <= 2
    # Liquidez acotada: max 1 EQH + 1 EQL
    liq = analisis["liquidez"]
    assert sum(1 for l in liq if l["tipo"] == "EQH") <= 1
    assert sum(1 for l in liq if l["tipo"] == "EQL") <= 1

    # Plan de entrada completo y coherente
    plan = analisis["plan_entrada"]
    assert plan["accion"] in ("ENTRAR COMPRA", "ENTRAR VENTA", "ESPERAR COMPRA", "ESPERAR VENTA", "POSICIÓN ABIERTA", "ESPERAR")
    assert plan["semaforo"] in ("verde", "rojo", "amarillo", "gris")
    assert isinstance(plan["cuando_entrar"], str) and len(plan["cuando_entrar"]) > 10
    assert isinstance(plan["motivo"], str) and len(plan["motivo"]) > 5
    # La serie sintetica termina en tendencia bajista clara -> debe proponer venta con SL > entrada > TP
    assert plan["lado"] == "VENTA"
    assert plan["sl"] > plan["entrada"] > plan["tp"]
    assert plan["rr"] >= 2.0
