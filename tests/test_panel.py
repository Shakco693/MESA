import json
import threading
import urllib.request

import pytest

from mesa.bitacora import Bitacora
from mesa.panel import crear_servidor, tomar_orden


def test_bitacora_estados(tmp_path):
    b = Bitacora(tmp_path)
    vivo = lambda: json.loads((tmp_path / "vivo.json").read_text(encoding="utf-8"))
    assert vivo()["roles"]["radar"]["estado"] == "en_espera"
    with b.rol("radar") as r:
        assert vivo()["roles"]["radar"]["estado"] == "trabajando"
        r["resumen"] = "BTC 44k"
    assert vivo()["roles"]["radar"]["estado"] == "listo" and vivo()["roles"]["radar"]["resumen"] == "BTC 44k"
    with b.rol("esceptico") as r:
        r["estado_final"] = "veto"
    assert vivo()["roles"]["esceptico"]["estado"] == "veto"
    with pytest.raises(ValueError):
        with b.rol("jefe"):
            raise ValueError("boom")
    assert vivo()["roles"]["jefe"]["estado"] == "error"
    b.terminar(error="boom")
    v = vivo()
    assert v["estado"] == "error" and v["roles"]["noticias"]["estado"] == "omitido"
    eventos = (tmp_path / "eventos.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(eventos) >= 7


@pytest.fixture
def servidor(tmp_path):
    (tmp_path / "logs").mkdir()
    srv = crear_servidor(tmp_path, tmp_path / "logs", port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield tmp_path, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _post(url, headers=None):
    req = urllib.request.Request(url, data=b"", method="POST", headers=headers or {})
    try:
        return urllib.request.urlopen(req).status
    except urllib.error.HTTPError as e:
        return e.code


def test_panel_sirve_html_y_estado(servidor):
    d, base = servidor
    oficina = urllib.request.urlopen(base + "/").read()
    assert b"Mesa de Trading" in oficina and b'href="/centro"' in oficina
    assert b"AI Trading Command Center" in urllib.request.urlopen(base + "/centro").read()
    est = json.loads(urllib.request.urlopen(base + "/api/estado").read())
    assert [r["clave"] for r in est["roles_def"]] == ["radar", "noticias", "sentimiento", "graficos", "esceptico", "jefe"]
    assert est["vivo"] is None and est["decisiones"] == [] and est["eventos"] == []


def test_panel_expone_eventos_reales_y_datos(servidor):
    d, base = servidor
    b = Bitacora(d)
    with b.rol("radar") as r:
        r["resumen"] = "BTC 44k"
        r["datos"] = {"precio": 44000.0, "tend_h4": -1}
    b.terminar(decision={"accion": "ESPERAR"})
    with (d / "eventos.jsonl").open("a", encoding="utf-8") as f:
        f.write("linea rota" + chr(10))                                  # se ignora sin romper
    est = json.loads(urllib.request.urlopen(base + "/api/estado").read())
    assert est["vivo"]["roles"]["radar"]["datos"] == {"precio": 44000.0, "tend_h4": -1}
    assert est["vivo"]["roles"]["noticias"]["datos"] == {}
    ev = est["eventos"]
    assert [e.get("estado") for e in ev] == ["trabajando", "listo", "terminado"]
    assert ev[1]["rol"] == "radar" and ev[1]["resumen"] == "BTC 44k" and ev[-1]["fin"] is True


def test_panel_post_exige_cabecera_y_accion_valida(servidor):
    d, base = servidor
    assert _post(base + "/api/analizar") == 403                         # sin cabecera (CSRF)
    assert _post(base + "/api/cerrar_todo", {"X-Mesa": "1"}) == 404     # no existe acción de trading
    assert _post(base + "/api/analizar", {"X-Mesa": "1"}) == 202
    assert tomar_orden(d) == "analizar" and tomar_orden(d) is None      # se consume una sola vez


def test_panel_solo_localhost(servidor):
    d, base = servidor
    assert base.startswith("http://127.0.0.1:")


# ---------------------------------------------------------------- el marcador del consenso
#
# Hallazgo del 15-dic-2026, traído por el usuario con una captura: el panel mostraba
# «▼ VENTA 70 ✓ listo» en Nasdaq y la Mesa no abría nada. Tenía razón en extrañarse y el panel
# estaba equivocado: ese marcador es del CONSENSO, que está CORTADA desde el 12-dic
# (ADR-0017: PF 0,56 · t −18,68 sobre 5.723 operaciones). La familia no puede abrir, pero el
# marcador decía «listo» porque solo comparaba los puntos contra el umbral.
#
# Es exactamente lo que la Fase 7 del encargo prohíbe: «el panel debe mostrar información real y no
# inferida» y «no mostrar señales antiguas como señales vigentes».

def test_el_marcador_no_dice_listo_con_el_consenso_apagado():
    """EJECUTADO, no leído: con la familia apagada el marcador no puede anunciarse como listo.

    Se reproduce el caso real de la captura: Nasdaq con 70 puntos de VENTA y umbral 35, que es
    exactamente lo que hacía al panel decir «✓ listo»."""
    from mesa.miniapp import _marcador
    votos = {"umbral": 35, "margen": 15, "compra": 5, "venta": 70,
             "votos": [{"agente": "Radar", "lado": -1, "puntos": 20, "razon": "tendencia H1"}]}

    apagado = _marcador(votos, consenso_activo=False, consenso_estado="CORTADA")
    assert apagado["consenso_activo"] is False
    assert apagado["consenso_estado"] == "CORTADA"
    assert apagado["faltan"] == 0, "el cálculo de puntos no cambia: lo que cambia es cómo se anuncia"

    # y con el consenso operando, el marcador se comporta igual que siempre
    vivo = _marcador(votos, consenso_activo=True, consenso_estado="EXPERIMENTAL")
    assert vivo["consenso_activo"] is True

    # sin informar (compatibilidad): no se afirma nada
    mudo = _marcador(votos)
    assert mudo["consenso_activo"] is None


def test_la_ficha_del_instrumento_dice_si_el_consenso_opera():
    """El front no puede adivinarlo: tiene que venir del backend, de la función que DECIDE."""
    import inspect
    from mesa import runner
    src = inspect.getsource(runner)
    assert '"consenso_activo": consenso_activo(s, sym)' in src, (
        "la ficha del instrumento no expone si el consenso opera; el panel no puede saberlo")


def test_consenso_activo_es_falso_con_la_familia_cortada(monkeypatch):
    """La fuente de verdad: con el despliegue en CORTADA, no opera en ningún instrumento."""
    from types import SimpleNamespace
    from mesa import runner
    monkeypatch.setattr(runner, "consenso_despliegue", lambda: {"estado": "CORTADA"})
    s = SimpleNamespace(consenso=True, modo="demo", consenso_opera=lambda sym: True)
    assert runner.consenso_activo(s, "US100Cash") is False


def test_el_marcador_del_panel_contempla_el_consenso_apagado():
    """El JS tiene que mirar el dato, no solo comparar puntos contra el umbral."""
    from pathlib import Path
    for archivo in ("panel.html", "miniapp.html"):
        p = Path(__file__).resolve().parent.parent / "mesa" / "static" / archivo
        src = p.read_text(encoding="utf-8")
        assert "consenso_activo" in src, (
            f"{archivo}: el marcador no contempla que el consenso esté apagado, "
            "así que seguirá diciendo «listo» para una familia que no puede abrir")
