"""Túnel https para la Mini App y botón en el chat de Telegram.

La Mini App escucha en 127.0.0.1 (no se puede abrir desde el celular tal cual). `cloudflared` crea una URL
https pública que apunta a ese puerto, y `setChatMenuButton` pone el botón «Mesa» en el chat del bot.

Lo que se publica es SOLO el puerto de la Mini App (dos rutas de lectura, con la firma de Telegram), nunca el
panel de 8777, que tiene acciones (pausar, analizar) protegidas únicamente contra CSRF.

Uso:  python -m mesa miniapp          (con el servicio ya encendido)
El cloudflared.exe se busca en el proyecto, junto al .env, o en NEXUS_MINIAPP si ya lo tienes ahí.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

log = logging.getLogger("mesa.tunel")
RE_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
CANDIDATOS = ("cloudflared.exe", "cloudflared")


def buscar_cloudflared(raiz: Path) -> Path | None:
    """El ejecutable: en el proyecto, o en la carpeta de la Mini App de NEXUS si ya está descargado."""
    sitios = [raiz, raiz / "bin", Path.home() / "Documents" / "NEXUS_MINIAPP"]
    for d in sitios:
        for nombre in CANDIDATOS:
            p = d / nombre
            if p.exists():
                return p
    return None


def _api(token: str, metodo: str, carga: dict) -> dict:
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{metodo}",
                                 data=json.dumps(carga).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def poner_boton(token: str, chat_id: str, url: str, texto: str = "Mesa") -> bool:
    try:
        r = _api(token, "setChatMenuButton",
                 {"chat_id": int(chat_id),
                  "menu_button": {"type": "web_app", "text": texto, "web_app": {"url": url.rstrip("/") + "/app"}}})
        return bool(r.get("ok"))
    except Exception as e:
        log.error("No pude poner el botón del chat: %s", str(e)[:160])
        return False


def abrir(raiz: Path, port: int, token: str, chat_id: str, al_tener_url=None) -> subprocess.Popen | None:
    """Lanza cloudflared contra `port` y, cuando aparece la URL, pone el botón en el chat."""
    exe = buscar_cloudflared(raiz)
    if exe is None:
        log.error("No encuentro cloudflared(.exe). Déjalo en %s y vuelve a intentarlo.", raiz)
        return None
    p = subprocess.Popen([str(exe), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="ignore")

    def vigilar():
        url = None
        for linea in p.stdout:
            m = RE_URL.search(linea)
            if m and not url:
                url = m.group(0)
                log.info("Túnel listo: %s/app", url)
                print(f"\nMini App publicada en: {url}/app\n")
                time.sleep(4)          # el DNS de un túnel recién creado tarda unos segundos
                if token and chat_id:
                    ok = poner_boton(token, chat_id, url)
                    print("Botón «Mesa» en tu chat de Telegram:", "listo" if ok else "no se pudo poner")
                else:
                    print("Sin TELEGRAM_TOKEN/TELEGRAM_CHAT_ID: no pongo el botón y la app no mostrará datos.")
                if al_tener_url:
                    al_tener_url(url)

    threading.Thread(target=vigilar, name="tunel", daemon=True).start()
    return p
