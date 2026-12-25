"""Panel web local (http://127.0.0.1:8777): la sala de los 6 agentes.

- Solo escucha en 127.0.0.1 y solo LEE archivos de data/ y logs/.
- Las acciones (analizar en simulacro, pausar, reanudar) se dejan en data/orden_panel.json y las ejecuta
  el bucle principal del servicio. No hay ninguna acción que abra o cierre operaciones.
- Las peticiones POST exigen la cabecera X-Mesa (bloquea que otra web dispare acciones vía CSRF).
"""
from __future__ import annotations

import csv
import json
import logging
import re
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .atribucion import cargar_atribucion_desde_datos
from .bitacora import ROLES, escribir_json
from .estructura_grafico import construir_analisis_grafico

log = logging.getLogger("mesa.panel")
STATIC = Path(__file__).resolve().parent / "static"
OFICINA = STATIC / "oficina"          # vista 3D compilada (oficina3d/, `npm run build`)
ACCIONES = ("analizar", "pausa", "reanudar")
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
         ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp",
         ".woff2": "font/woff2", ".ico": "image/x-icon", ".map": "application/json"}


def _archivo_oficina(ruta: str) -> Path | None:
    """Resuelve una ruta de /oficina/ a un archivo REAL dentro de mesa/static/oficina.

    Devuelve None si el archivo no existe o si la ruta se sale de la carpeta (../), que es la única
    forma en que este servidor podría acabar sirviendo algo que no le corresponde.
    """
    rel = ruta[len("/oficina/"):].split("?", 1)[0] or "index.html"
    try:
        destino = (OFICINA / rel).resolve()
        destino.relative_to(OFICINA.resolve())
    except (ValueError, OSError):
        return None
    return destino if destino.is_file() else None


def _leer_json(p: Path, defecto):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return defecto


def _cola(p: Path, n: int) -> list[str]:
    if not p.exists():
        return []
    with p.open("rb") as f:
        f.seek(0, 2)
        tam = f.tell()
        f.seek(max(0, tam - 64_000))
        lineas = f.read().decode("utf-8", errors="replace").splitlines()
    return lineas[-n:]


def _decisiones(p: Path, n: int = 25) -> list[dict]:
    """Últimas `n` decisiones. Lee solo la cabecera y el final del archivo (crece cada pocos minutos)."""
    if not p.exists():
        return []
    try:
        with p.open(encoding="utf-8", newline="") as f:
            cab = f.readline()
        filas = list(csv.DictReader([cab] + _cola(p, n + 1)))
        filas = [r for r in filas if r.get("ts_utc") != "ts_utc"]
    except Exception:
        return []
    cols = ("ts_local", "simbolo", "modo", "accion", "confianza", "precio", "spread_usd", "vetos", "ejecutada",
            "motivo_ejecucion", "motivo")
    return [{k: r.get(k, "") for k in cols} for r in filas[-n:]][::-1]


def _eventos(p: Path, n: int = 160) -> list[dict]:
    """Últimos eventos reales de los agentes (data/eventos.jsonl), del más antiguo al más reciente."""
    out = []
    for linea in _cola(p, n):
        try:
            e = json.loads(linea)
        except ValueError:
            continue
        if isinstance(e, dict):
            out.append(e)
    return out


def estado_panel(data_dir: Path, log_dir: Path) -> dict:
    return {
        "ahora": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "roles_def": [{"clave": k, "nombre": n, "funcion": f} for k, n, f in ROLES],
        "vivo": _leer_json(data_dir / "vivo.json", None),
        "cuenta": _leer_json(data_dir / "panel.json", None),
        "orden_pendiente": _leer_json(data_dir / "orden_panel.json", None),
        "decisiones": _decisiones(data_dir / "decisiones.csv"),
        "eventos": _eventos(data_dir / "eventos.jsonl"),
        "log": _cola(log_dir / "mesa.log", 40),
    }


def crear_servidor(data_dir: Path, log_dir: Path, host: str = "127.0.0.1", port: int = 8777) -> ThreadingHTTPServer:
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):          # silencio en consola
            pass

        def _enviar(self, code: int, cuerpo: bytes, tipo: str):
            self.send_response(code)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(cuerpo)

        def _json(self, code: int, obj):
            self._enviar(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"),
                         "application/json; charset=utf-8")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._enviar(200, (STATIC / "panel.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/oficina":
                self.send_response(301)                       # con barra final, para que los assets resuelvan
                self.send_header("Location", "/oficina/")
                self.end_headers()
            elif self.path.startswith("/oficina/"):
                f = _archivo_oficina(self.path)
                if f is None:
                    self._json(404, {"error": "no encontrado"})
                else:
                    self._enviar(200, f.read_bytes(), TIPOS.get(f.suffix, "application/octet-stream"))
            elif self.path in ("/centro", "/centro/"):
                self._enviar(200, (STATIC / "centro.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path.split("?", 1)[0] in ("/grafico", "/grafico/"):
                self._enviar(200, (STATIC / "grafico.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path.startswith("/api/grafico"):
                qs = parse_qs(urlparse(self.path).query)
                if any(k in qs for k in ("simbolo", "tf", "velas", "analisis")):
                    sim = qs.get("simbolo", qs.get("s", ["BTCUSD"]))[0]
                    tf = qs.get("tf", ["M15"])[0]
                    try:
                        n_velas = int(qs.get("velas", ["250"])[0])
                    except ValueError:
                        n_velas = 250
                    self._json(200, construir_analisis_grafico(data_dir, simbolo=sim, tf=tf, velas=n_velas))
                else:
                    q = qs.get("s", [""])[0]
                    if q and re.fullmatch(r"[A-Za-z0-9]{2,20}", q):          # solo nombres de símbolo simples
                        self._json(200, _leer_json(data_dir / f"grafico_{q}.json", None))
                    else:
                        self._json(200, _leer_json(data_dir / "grafico.json", None))
            elif self.path.startswith("/api/estado"):
                self._json(200, estado_panel(data_dir, log_dir))
            elif self.path.startswith("/api/atribucion"):
                self._json(200, cargar_atribucion_desde_datos(data_dir))
            else:
                self._json(404, {"error": "no encontrado"})

        def do_POST(self):
            if self.headers.get("X-Mesa") != "1":
                return self._json(403, {"error": "falta cabecera X-Mesa"})
            accion = self.path.rsplit("/", 1)[-1]
            if not self.path.startswith("/api/") or accion not in ACCIONES:
                return self._json(404, {"error": "acción desconocida"})
            escribir_json(data_dir / "orden_panel.json",
                          {"accion": accion, "t": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            self._json(202, {"ok": True, "accion": accion})

    return ThreadingHTTPServer((host, port), H)


def iniciar_en_hilo(data_dir: Path, log_dir: Path, port: int = 8777) -> ThreadingHTTPServer | None:
    try:
        srv = crear_servidor(data_dir, log_dir, port=port)
    except OSError as e:
        log.error("Panel no pudo abrir el puerto %s: %s", port, e)
        return None
    threading.Thread(target=srv.serve_forever, name="panel", daemon=True).start()
    log.info("Panel en http://127.0.0.1:%s", port)
    return srv


def tomar_orden(data_dir: Path) -> str | None:
    """Lo llama el bucle principal: devuelve la acción pendiente (y la consume)."""
    p = data_dir / "orden_panel.json"
    if not p.exists():
        return None
    o = _leer_json(p, {})
    try:
        p.unlink()
    except OSError:
        pass
    a = o.get("accion") if isinstance(o, dict) else None
    return a if a in ACCIONES else None
