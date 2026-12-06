"""Telegram: envío de señales y comandos /estado /pausa /reanudar /cerrar_todo (solo desde TELEGRAM_CHAT_ID)."""
from __future__ import annotations

import logging

import requests

log = logging.getLogger("mesa.telegram")
API = "https://api.telegram.org/bot{token}/{metodo}"
COMANDOS = ("/estado", "/pausa", "/reanudar", "/cerrar_todo", "/ayuda")


class Telegram:
    def __init__(self, token: str, chat_id: str):
        self.token, self.chat_id = token, str(chat_id)

    @property
    def activo(self) -> bool:
        return bool(self.token and self.chat_id)

    def _call(self, metodo: str, **params):
        r = requests.post(API.format(token=self.token, metodo=metodo), json=params, timeout=35)
        j = r.json()
        if not j.get("ok"):
            raise RuntimeError(f"Telegram {metodo}: {j.get('error_code')} {j.get('description')}")
        return j["result"]

    def enviar(self, texto: str) -> int | None:
        if not self.activo:
            log.info("Telegram sin configurar; mensaje no enviado")
            return None
        try:
            res = self._call("sendMessage", chat_id=self.chat_id, text=texto[:4000], disable_web_page_preview=True)
            return int(res["message_id"])
        except Exception as e:
            log.error("Telegram envío falló: %s", str(e)[:200])
            return None

    def leer_comandos(self, offset: int, timeout: int = 0) -> tuple[list[str], int]:
        """Devuelve (comandos del chat autorizado, nuevo offset). Ignora cualquier otro chat."""
        res = self._call("getUpdates", offset=offset, timeout=timeout, allowed_updates=["message"])
        cmds, nuevo = [], offset
        for u in res:
            nuevo = max(nuevo, int(u["update_id"]) + 1)
            m = u.get("message") or {}
            if str((m.get("chat") or {}).get("id")) != self.chat_id:
                continue
            txt = (m.get("text") or "").strip().split("@")[0].split(" ")[0].lower()
            if txt in COMANDOS:
                cmds.append(txt)
        return cmds, nuevo


def formatear_senal(d, simbolo: str, riesgo_usd: float, volumen: float, modo: str, ejecucion: str,
                    noticias: str, sentimiento: str, digitos: int = 2) -> str:
    flecha = "🟢 COMPRA" if d.accion == "COMPRA" else "🔴 VENTA"
    n = lambda x: f"{x:,.{digitos}f}"      # noqa: E731
    return (
        f"🏦 Mesa — {flecha} {simbolo}\n"
        f"Entrada ≈ {n(d.entrada)}\nSL {n(d.sl)} | TP {n(d.tp)} | R:R {d.rr}\n"
        f"Confianza {d.confianza}/100 (reglas {d.confianza_det}, LLM {d.llm})\n"
        f"Riesgo: {riesgo_usd:,.2f} USD ({volumen} lotes)\n"
        f"Motivo: {d.motivo[:350]}\n"
        f"Noticias: {noticias[:200]}\nSentimiento: {sentimiento[:120]}\n"
        f"Modo: {modo} → {ejecucion}"
    )
