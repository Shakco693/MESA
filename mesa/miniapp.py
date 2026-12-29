"""Mini App de Telegram de la Mesa: SOLO MIRAR. Nunca abre, cierra ni pausa nada.

Dos rutas y nada más:
  GET /app          -> la página (mesa/static/miniapp.html)
  GET /api/miniapp  -> lo que la página pinta, derivado de data/panel.json, data/vivo.json y decisiones.csv

Seguridad. La página se abre desde Telegram, que firma un `initData` con el token del bot. Aquí se valida
ese HMAC-SHA256 (docs de Telegram, «Validating data received via the Mini App») y solo se acepta al usuario
cuyo id es TELEGRAM_CHAT_ID. Sin token configurado no se exige firma, pero entonces el servidor solo escucha
en 127.0.0.1 y no se puede publicar.

Por qué va en su propio puerto y no en el panel de 8777: el panel tiene POST /api/pausa y /api/analizar, con
una cabecera que solo frena CSRF, no a quien tenga la URL. Publicando 8777 por el túnel, cualquiera con el
enlace podría pausar la Mesa. Este servidor sirve exactamente dos rutas de lectura, así que el túnel no
expone nada más. Es un hilo del mismo proceso, no otro programa que mantener.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import json
import logging
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .estructura_grafico import construir_analisis_grafico

log = logging.getLogger("mesa.miniapp")
STATIC = Path(__file__).resolve().parent / "static"
MAX_EDAD_INITDATA = 24 * 3600      # Telegram lo renueva cada vez que se abre la app


# ------------------------------------------------------------------ firma de Telegram
def validar_init(init_data: str, token: str, chat_id: str) -> bool:
    """True si `initData` viene de verdad de Telegram y es el usuario autorizado."""
    if not token or not chat_id:
        return False
    if not init_data:
        return False
    datos = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    firma = datos.pop("hash", "")
    if not firma:
        return False
    secreto = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    cadena = "\n".join(f"{k}={v}" for k, v in sorted(datos.items()))
    calculada = hmac.new(secreto, cadena.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculada, firma):
        return False
    try:
        if time.time() - int(datos.get("auth_date", "0")) > MAX_EDAD_INITDATA:
            return False
        uid = str(json.loads(datos.get("user", "{}")).get("id", ""))
    except (ValueError, TypeError):
        return False
    return uid == str(chat_id)


# ------------------------------------------------------------------ datos que pinta la app
def _marcador(votos: dict | None, consenso_activo: bool | None = None,
              consenso_estado: str | None = None) -> dict | None:
    """El lado que va ganando, NO los dos: puntos, cuánto falta para operar y las tendencias del Radar.
    Mismo cálculo que el panel (umbral de puntos Y margen sobre el lado contrario)."""
    if not votos:
        return None
    vv = votos.get("en_vivo") or votos
    if not vv.get("votos"):
        return None
    umbral, margen = votos.get("umbral", 70), votos.get("margen", 45)
    compra, venta = vv.get("compra", 0) or 0, vv.get("venta", 0) or 0
    lado = 1 if compra > venta else -1 if venta > compra else 0
    favor, contra = max(compra, venta), min(compra, venta)
    tend = {}
    for v in vv["votos"]:
        razon = v.get("razon") or ""
        for tf in ("H1", "H4", "D1"):
            if f"tendencia {tf}" in razon:
                tend[tf] = v.get("lado", 0)
    # Si el consenso no opera, el marcador es informativo y no puede anunciarse como listo:
    # el 15-dic el panel mostraba «▼ VENTA 70 ✓ listo» con la familia CORTADA desde el 12 (ADR-0017).
    return {"consenso_activo": consenso_activo, "consenso_estado": consenso_estado,
            "lado": lado, "accion": "COMPRA" if lado > 0 else "VENTA" if lado < 0 else "",
            "puntos": favor, "contra": contra, "umbral": umbral,
            "faltan": max(umbral - favor, margen - (favor - contra), 0), "tendencias": tend}


def senales(csv_path: Path, n: int = 40) -> list[dict]:
    """Últimas `n` decisiones de COMPRA o VENTA, de la más reciente a la más antigua.

    No sirve leer solo el final del archivo: la Mesa escribe una fila por ciclo y la inmensa mayoría son
    ESPERAR, así que las últimas 40 filas casi nunca traen una señal. Se recorre el archivo entero (unos
    cientos de KB) y se filtra."""
    if not csv_path.exists():
        return []
    cols = ("ts_local", "simbolo", "accion", "confianza", "entrada", "sl", "tp", "rr",
            "ejecutada", "ticket", "motivo_ejecucion", "motivo", "estrategia", "volumen", "riesgo_usd")
    try:
        with csv_path.open(encoding="utf-8", newline="") as f:
            filas = [{k: r.get(k, "") for k in cols} for r in csv.DictReader(f)
                     if r.get("accion") in ("COMPRA", "VENTA")]
    except Exception:
        return []
    return filas[-n:][::-1]


def _ultima_senal(decisiones: list[dict], sym: str) -> dict | None:
    """La última decisión COMPRA/VENTA del instrumento, con su entrada, SL y TP."""
    for d in decisiones:                       # ya vienen de la más reciente a la más antigua
        if d.get("simbolo") == sym:
            return d
    return None


def estado(data_dir: Path) -> dict:
    """Instantánea para la app. Solo lee archivos que el servicio ya escribe."""
    def leer(nombre, defecto=None):
        try:
            return json.loads((data_dir / nombre).read_text(encoding="utf-8"))
        except Exception:
            return defecto

    c = leer("panel.json") or {}
    vivo = leer("vivo.json") or {}
    decs = senales(data_dir / "decisiones.csv", 40)
    ahora = datetime.now(timezone.utc)
    try:
        latido = (ahora - datetime.fromisoformat(c["latido"])).total_seconds()
    except Exception:
        latido = None

    instrumentos = []
    for i in c.get("instrumentos") or []:
        sym = i.get("simbolo")
        u = i.get("ultimo") or {}
        sig = _ultima_senal(decs, sym)
        instrumentos.append({
            "simbolo": sym, "nombre": i.get("nombre"), "precio": i.get("bid"), "digitos": i.get("digitos", 2),
            "abierto": i.get("abierto"), "spread": i.get("spread"), "max_spread": i.get("max_spread"),
            "ops_hoy": i.get("ops_hoy"), "posiciones": i.get("posiciones"), "pnl": i.get("pnl"),
            "estrategia": i.get("estrategia"), "estado_estrategia": i.get("estado_estrategia"),
            "marcador": _marcador(i.get("votos"), i.get("consenso_activo"), i.get("consenso_estado")),
            "ultimo": {"accion": u.get("accion"), "confianza": u.get("confianza"), "t": u.get("t"),
                       "ejecutada": u.get("ejecutada"), "motivo": u.get("motivo_ejecucion")},
            # lo que pidió el usuario: la señal con entrada, stop loss y take profit
            "senal": None if not sig else {
                "accion": sig.get("accion"), "t": sig.get("ts_local"), "confianza": sig.get("confianza"),
                "entrada": sig.get("entrada"), "sl": sig.get("sl"), "tp": sig.get("tp"), "rr": sig.get("rr"),
                "ejecutada": str(sig.get("ejecutada", "")).lower() in ("true", "1"),
                "motivo": sig.get("motivo_ejecucion"),
            },
        })

    return {
        "ahora": ahora.isoformat(timespec="seconds"),
        "servicio": {"latido_seg": None if latido is None else int(latido),
                     "vivo": latido is not None and latido < 180,
                     "modo": c.get("modo"), "demo": c.get("demo"), "pausado": c.get("pausado"),
                     "mt5": c.get("mt5_ok"), "proximo_ciclo": c.get("proximo_ciclo"),
                     "ciclo": c.get("ciclo_texto"), "horario": c.get("horario"),
                     "analizando": vivo.get("simbolo") if vivo.get("estado") == "en_curso" else None},
        "cuenta": {"balance": c.get("balance"), "equity": c.get("equity"), "moneda": c.get("moneda"),
                   "pnl_hoy": c.get("pnl_hoy"), "realizado_hoy": c.get("realizado_hoy"),
                   "flotante_hoy": c.get("flotante_hoy"), "ops_hoy": c.get("ops_hoy"),
                   "max_ops_dia": c.get("max_ops_dia")},
        "posiciones": c.get("posiciones") or [],
        "instrumentos": instrumentos,
        "decisiones": decs[:12],
    }


# ------------------------------------------------------------------ servidor
def crear_servidor(data_dir: Path, token: str, chat_id: str, host: str = "127.0.0.1",
                   port: int = 8788) -> ThreadingHTTPServer:
    exigir_firma = bool(token and chat_id)
    if not exigir_firma:
        log.warning("Mini App sin TELEGRAM_TOKEN/TELEGRAM_CHAT_ID: no se puede publicar, solo 127.0.0.1")

    class H(BaseHTTPRequestHandler):
        server_version = "MesaMiniApp/1"

        def log_message(self, *a):
            pass

        def _enviar(self, code: int, cuerpo: bytes, tipo: str):
            self.send_response(code)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def _json(self, code: int, obj):
            self._enviar(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"),
                         "application/json; charset=utf-8")

        def _autorizado(self) -> bool:
            if not exigir_firma:
                return True
            return validar_init(self.headers.get("X-Tg-Init", ""), token, chat_id)

        def do_GET(self):
            ruta = urllib.parse.urlparse(self.path).path
            if ruta in ("/", "/app", "/app/", "/index.html"):
                # la página es pública: sin firma válida no pinta datos, solo el aviso de «abre desde Telegram»
                return self._enviar(200, (STATIC / "miniapp.html").read_bytes(), "text/html; charset=utf-8")
            if ruta in ("/grafico", "/grafico/"):
                return self._enviar(200, (STATIC / "grafico.html").read_bytes(), "text/html; charset=utf-8")
            if ruta == "/api/grafico":
                if not self._autorizado():
                    return self._json(403, {"error": "no autorizado: abre la Mesa desde el botón de tu chat"})
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                sim = (qs.get("simbolo") or qs.get("s") or ["BTCUSD"])[0]
                tf = (qs.get("tf") or ["M15"])[0]
                try:
                    n_velas = int((qs.get("velas") or ["250"])[0])
                except ValueError:
                    n_velas = 250
                return self._json(200, construir_analisis_grafico(data_dir, simbolo=sim, tf=tf, velas=n_velas))
            if ruta == "/api/miniapp":
                if not self._autorizado():
                    return self._json(403, {"error": "no autorizado: abre la Mesa desde el botón de tu chat"})
                return self._json(200, estado(data_dir))
            return self._json(404, {"error": "no existe"})

        def do_POST(self):          # la Mini App es de solo mirar: no hay nada que escribir
            self._json(405, {"error": "esta Mini App solo muestra información"})

    return ThreadingHTTPServer((host, port), H)


def iniciar_en_hilo(data_dir: Path, token: str, chat_id: str, port: int = 8788) -> ThreadingHTTPServer | None:
    try:
        srv = crear_servidor(data_dir, token, chat_id, port=port)
    except OSError as e:
        log.error("Mini App no pudo abrir el puerto %s: %s", port, e)
        return None
    threading.Thread(target=srv.serve_forever, name="miniapp", daemon=True).start()
    log.info("Mini App en http://127.0.0.1:%s/app", port)
    return srv
