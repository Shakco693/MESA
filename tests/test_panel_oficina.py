"""La sala 3D se sirve desde el propio panel, y solo ella.

Estas pruebas EJECUTAN el servidor: una prueba que solo mirara el texto de panel.py no habría visto
nunca un error de ruta. La parte importante es la última: que `../` no permita sacar archivos de
fuera de mesa/static/oficina.
"""
from __future__ import annotations

import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from mesa.panel import OFICINA, crear_servidor


@pytest.fixture
def panel(tmp_path):
    srv = crear_servidor(tmp_path, tmp_path, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def pedir(base: str, ruta: str):
    return urllib.request.urlopen(base + ruta, timeout=5)


def test_la_vista_esta_compilada():
    """Si falta el build, el enlace del panel lleva a un 404: mejor avisar aquí."""
    assert (OFICINA / "index.html").is_file(), "falta `npm run build` en oficina3d/"
    assert list((OFICINA / "assets").glob("*.js")), "el build no tiene el JS de la aplicación"


def test_sirve_el_index_y_sus_assets(panel):
    r = pedir(panel, "/oficina/")
    assert r.status == 200 and r.headers["Content-Type"].startswith("text/html")
    html = r.read().decode()
    assert "/oficina/assets/" in html

    import re
    rutas = re.findall(r'(?:src|href)="(/oficina/[^"]+)"', html)
    assert rutas, "el index no referencia ningún asset"
    for ruta in rutas:
        a = pedir(panel, ruta)
        assert a.status == 200
        # el tipo importa: un .js servido como octet-stream no lo ejecuta el navegador
        esperado = {".js": "text/javascript", ".css": "text/css"}.get(Path(ruta).suffix)
        if esperado:
            assert a.headers["Content-Type"].startswith(esperado)


def test_oficina_sin_barra_redirige(panel):
    """Sin la barra final los assets relativos colgarían de la raíz."""
    r = urllib.request.urlopen(panel + "/oficina", timeout=5)
    assert r.url.endswith("/oficina/")


@pytest.mark.parametrize("ruta", [
    "/oficina/../panel.html",
    "/oficina/../../runner.py",
    "/oficina/assets/../../panel.html",
    "/oficina/no-existe.js",
    "/oficina/assets/",
])
def test_no_se_sale_de_la_carpeta(panel, ruta):
    with pytest.raises(urllib.error.HTTPError) as e:
        pedir(panel, ruta)
    assert e.value.code == 404


def test_el_panel_enlaza_la_sala():
    html = (Path("mesa/static/panel.html")).read_text(encoding="utf-8")
    assert 'href="/oficina/"' in html


# --- La vista 3D traduce los estados de la bitácora; si se añade uno nuevo y nadie lo traduce,
# --- el robot se queda gris sin que falle nada. Estas dos pruebas lo impiden.

def _mapa_de_la_vista() -> dict[str, str]:
    """Lee ESTADO_MESA de oficina3d/src/data/office.ts."""
    import re
    ts = Path("oficina3d/src/data/office.ts").read_text(encoding="utf-8")
    bloque = re.search(r"ESTADO_MESA: Record<string, AgentStatus> = \{(.*?)\n\}", ts, re.S)
    assert bloque, "no se encontró ESTADO_MESA en office.ts"
    return dict(re.findall(r"^\s*(\w+):\s*'(\w+)'", bloque.group(1), re.M))


def test_la_vista_traduce_todos_los_estados_de_la_bitacora():
    from mesa.bitacora import ESTADOS_FINALES
    mapa = _mapa_de_la_vista()
    # los que escribe mesa/bitacora.py en vivo.json → roles[*].estado
    for estado in (*ESTADOS_FINALES, "en_espera", "trabajando", "omitido"):
        assert estado in mapa, f"la sala 3D no sabe pintar el estado «{estado}»"


def test_los_estados_visuales_existen():
    import re
    ts = Path("oficina3d/src/data/office.ts").read_text(encoding="utf-8")
    validos = set(re.findall(r"'(\w+)'", re.search(r"type AgentStatus = ([^\n]+)", ts).group(1)))
    assert set(_mapa_de_la_vista().values()) <= validos
