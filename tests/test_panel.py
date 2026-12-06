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
    assert b"Mesa de Trading BTC" in oficina and b'href="/centro"' in oficina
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
