"""Pruebas de persistencia historica de /api/atribucion e integridad de vistas de grafico."""
from __future__ import annotations

import csv
import json
import urllib.request
from pathlib import Path
from threading import Thread

from mesa.atribucion import (
    ARCHIVO_OPERACIONES_CERRADAS,
    cargar_atribucion_desde_datos,
    registrar_operaciones_cerradas,
)
from mesa import miniapp


def test_registrar_y_deduplicar_operaciones_cerradas(tmp_path: Path):
    # Enriquecimiento desde decisiones.csv
    with (tmp_path / "decisiones.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ticket", "simbolo", "estrategia", "agil_patron", "riesgo_usd", "ts_utc"])
        w.writeheader()
        w.writerow({
            "ticket": "1001",
            "simbolo": "BTCUSD",
            "estrategia": "AGIL",
            "agil_patron": "PULLBACK_M15",
            "riesgo_usd": "80.0",
            "ts_utc": "2026-12-24T14:30:00+00:00",
        })
        w.writerow({
            "ticket": "1002",
            "simbolo": "ETHUSD",
            "estrategia": "DON",
            "agil_patron": "",
            "riesgo_usd": "82.0",
            "ts_utc": "2026-12-25T11:00:00+00:00",
        })

    lote1 = [
        {"ticket": 1001, "simbolo": "BTCUSD", "estado": "cerrada", "resultado": 240.0, "cerrada_por": "SL/TP", "prueba": False},
        {"ticket": 1003, "simbolo": "GOLD", "estado": "abierta", "resultado": 50.0, "prueba": False},
        {"ticket": 1004, "simbolo": "BTCUSD", "estado": "cerrada", "resultado": -1.0, "prueba": True},
    ]
    n1 = registrar_operaciones_cerradas(tmp_path, lote1)
    assert n1 == 1

    # Re-registro del mismo ticket + uno nuevo de otro dia -> solo debe escribir el nuevo
    lote2 = [
        {"ticket": 1001, "simbolo": "BTCUSD", "estado": "cerrada", "resultado": 240.0, "prueba": False},
        {"ticket": 1002, "simbolo": "ETHUSD", "estado": "cerrada", "resultado": -84.01, "ts_utc": "2026-12-25T13:01:00+00:00", "prueba": False},
    ]
    n2 = registrar_operaciones_cerradas(tmp_path, lote2)
    assert n2 == 1

    jsonl = tmp_path / ARCHIVO_OPERACIONES_CERRADAS
    lineas = [json.loads(x) for x in jsonl.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(lineas) == 2
    assert [x["ticket"] for x in lineas] == ["1002", "1001"]
    assert lineas[0]["estrategia"] == "DON"
    assert lineas[1]["estrategia"] == "AGIL_PULLBACK_M15"
    assert lineas[1]["riesgo_usd"] == 80.0


def test_atribucion_conserva_historial_tras_reinicio_diario_de_panel(tmp_path: Path):
    registrar_operaciones_cerradas(tmp_path, [
        {"ticket": "2001", "simbolo": "BTCUSD", "estrategia": "DON", "pnl_usd": 300.0, "riesgo_usd": 100.0, "ts_utc": "2026-12-24T15:00:00+00:00"},
        {"ticket": "2002", "simbolo": "ETHUSD", "estrategia": "DON", "pnl_usd": -100.0, "riesgo_usd": 100.0, "ts_utc": "2026-12-25T10:00:00+00:00"},
    ])
    # Simular cambio de dia: panel.json tiene operaciones_hoy vacio
    (tmp_path / "panel.json").write_text(json.dumps({"operaciones_hoy": []}), encoding="utf-8")
    atr = cargar_atribucion_desde_datos(tmp_path)
    assert atr["resumen_global"]["operaciones"] == 2
    assert atr["resumen_global"]["pnl_usd"] == 200.0
    assert atr["por_estrategia"]["DON"]["operaciones"] == 2
    assert atr["por_estrategia"]["DON"]["expectancy_r"] == 1.0

    # Si panel.json todavia trae el ticket 2002, no debe duplicarse
    (tmp_path / "panel.json").write_text(json.dumps({
        "operaciones_hoy": [
            {"ticket": "2002", "simbolo": "ETHUSD", "estrategia": "DON", "estado": "cerrada", "resultado": -100.0, "ts_utc": "2026-12-25T10:00:00+00:00"}
        ]
    }), encoding="utf-8")
    atr2 = cargar_atribucion_desde_datos(tmp_path)
    assert atr2["resumen_global"]["operaciones"] == 2
    assert atr2["resumen_global"]["pnl_usd"] == 200.0


def test_html_grafico_y_panel_sin_script_escapado():
    static_dir = Path(__file__).resolve().parent.parent / "mesa" / "static"
    for nombre in ("panel.html", "grafico.html", "miniapp.html"):
        raw = (static_dir / nombre).read_text(encoding="utf-8")
        assert "<\\/script>" not in raw, f"Etiqueta </script> mal escapada en {nombre}"
        assert raw.lower().count("<script") == raw.lower().count("</script>"), f"Tags <script> desbalanceados en {nombre}"


def test_miniapp_expone_grafico_y_api_grafico(tmp_path: Path):
    srv = miniapp.crear_servidor(tmp_path, token="", chat_id="", host="127.0.0.1", port=0)
    port = srv.server_address[1]
    t = Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/grafico", timeout=5) as r:
            html = r.read().decode("utf-8")
            assert r.status == 200
            assert "LightweightCharts" in html
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/grafico?simbolo=BTCUSD&tf=M15", timeout=5) as r:
            data = json.loads(r.read().decode("utf-8"))
            assert r.status == 200
            assert data["simbolo"] == "BTCUSD"
            assert "velas" in data and "hud" in data
    finally:
        srv.shutdown()
        srv.server_close()