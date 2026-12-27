"""Telegram: envío de señales y comandos /estado /pausa /reanudar /cerrar_todo (solo desde TELEGRAM_CHAT_ID)."""
from __future__ import annotations

import logging
from typing import Any, Sequence

import requests

log = logging.getLogger("mesa.telegram")
API = "https://api.telegram.org/bot{token}/{metodo}"
COMANDOS = ("/estado", "/pausa", "/reanudar", "/cerrar_todo", "/ayuda")

PAR_ALIAS = {
    "GOLD": "XAUUSD",
    "XAUUSD": "XAUUSD",
}

PLAN_ACCIONES_ACCIONABLES = (
    "ENTRAR COMPRA",
    "ENTRAR VENTA",
    "ESPERAR COMPRA",
    "ESPERAR VENTA",
)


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


def normalizar_par_telegram(simbolo: str) -> str:
    s = str(simbolo or "").strip()
    return PAR_ALIAS.get(s.upper(), s)


def tamano_pip(simbolo: str) -> float:
    """Tamaño de 1 pip por instrumento.
    - GOLD / XAUUSD: 0.10 USD (ej. 4274 -> 4284 = +10 USD = 100pips)
    - Forex JPY: 0.01
    - Forex estándar 6 letras (EURUSD, GBPUSD, ...): 0.0001
    - Cripto e índices (BTCUSD, ETHUSD, US100Cash): 1.0 USD/pt
    """
    u = str(simbolo or "").strip().upper()
    if u in ("GOLD", "XAUUSD"):
        return 0.10
    if u in ("BTCUSD", "ETHUSD", "US100CASH"):
        return 1.0
    if len(u) == 6 and u.isalpha():
        if u.endswith("JPY"):
            return 0.01
        if not u.startswith(("BTC", "ETH", "XAU", "XAG")):
            return 0.0001
    return 1.0


def calcular_pips(simbolo: str, entrada: float, tp: float) -> int:
    pip = tamano_pip(simbolo)
    return int(round(abs(float(tp) - float(entrada)) / pip))


def _fmt_precio_alerta(valor: float, digitos: int = 2) -> str:
    dg = max(0, int(digitos))
    txt = f"{float(valor):.{dg}f}"
    if "." in txt:
        txt = txt.rstrip("0").rstrip(".")
    return txt


def _normalizar_operacion(operacion: str | int) -> str:
    if isinstance(operacion, (int, float)):
        return "Compra" if operacion >= 0 else "Venta"
    u = str(operacion or "").strip().upper()
    if "VENTA" in u or "SELL" in u or "SHORT" in u:
        return "Venta"
    return "Compra"


def formatear_alerta_telegram_operacion(
    simbolo: str,
    operacion: str | int,
    entrada: float | Sequence[float],
    sl: float | None,
    *,
    tp1: float | None = None,
    tp2: float | None = None,
    tp: float | None = None,
    digitos: int = 2,
    fuente: str | None = None,
) -> str:
    """Formatea una señal u operación en el formato compacto solicitado por el usuario:
    Par: XAUUSD 📊
    operación: Compra
    Entry: 4274 4267
    SL: 4255
    TP2 4284 100pips ✅
    """
    par = normalizar_par_telegram(simbolo)
    op_txt = _normalizar_operacion(operacion)

    if isinstance(entrada, Sequence) and not isinstance(entrada, (str, bytes)):
        vals = [float(x) for x in entrada if x is not None]
        if not vals:
            raise ValueError("entrada vacía")
        entry_ref = vals[0]
        if len(vals) >= 2 and _fmt_precio_alerta(vals[0], digitos) != _fmt_precio_alerta(vals[1], digitos):
            entry_txt = f"{_fmt_precio_alerta(vals[0], digitos)} {_fmt_precio_alerta(vals[1], digitos)}"
        else:
            entry_txt = _fmt_precio_alerta(vals[0], digitos)
    else:
        entry_ref = float(entrada)
        entry_txt = _fmt_precio_alerta(entry_ref, digitos)

    lineas = [
        f"Par: {par} 📊",
        f"operación: {op_txt}",
        f"Entry: {entry_txt}",
    ]

    if sl is not None and float(sl) > 0:
        lineas.append(f"SL: {_fmt_precio_alerta(float(sl), digitos)}")

    tiene_tp1 = tp1 is not None and float(tp1) > 0
    if tiene_tp1:
        p1 = calcular_pips(simbolo, entry_ref, float(tp1))
        lineas.append(f"TP1 {_fmt_precio_alerta(float(tp1), digitos)} {p1}pips ✅")

    tp_final = None
    etiqueta_final = "TP"
    if tp2 is not None and float(tp2) > 0:
        tp_final = float(tp2)
        etiqueta_final = "TP2"
    elif tp is not None and float(tp) > 0:
        tp_final = float(tp)
        etiqueta_final = "TP2" if tiene_tp1 else "TP"

    if tp_final is not None:
        p_fin = calcular_pips(simbolo, entry_ref, tp_final)
        lineas.append(f"{etiqueta_final} {_fmt_precio_alerta(tp_final, digitos)} {p_fin}pips ✅")

    if fuente:
        lineas.append(str(fuente).strip())

    return "\n".join(lineas)


def es_plan_entrada_accionable(plan: dict[str, Any] | None) -> bool:
    if not isinstance(plan, dict):
        return False
    if str(plan.get("accion") or "").upper() not in PLAN_ACCIONES_ACCIONABLES:
        return False
    if str(plan.get("lado") or "").upper() not in ("COMPRA", "VENTA"):
        return False
    if plan.get("entrada") is None or plan.get("sl") is None:
        return False
    if plan.get("tp") is None and plan.get("tp1") is None:
        return False
    return True


def formatear_plan_entrada_telegram(
    plan: dict[str, Any] | None,
    simbolo: str,
    tf: str = "M15",
    digitos: int = 2,
) -> str | None:
    """Formatea un Plan de Entrada SMC del gráfico si es accionable; devuelve None si es ESPERAR o posición abierta."""
    if not es_plan_entrada_accionable(plan):
        return None
    assert plan is not None
    zona = plan.get("entrada_zona")
    if isinstance(zona, (list, tuple)) and len(zona) >= 2 and zona[0] is not None and zona[1] is not None:
        entrada_val: float | Sequence[float] = (float(zona[0]), float(zona[1]))
    else:
        entrada_val = float(plan["entrada"])
    accion = str(plan.get("accion") or "").strip()
    return formatear_alerta_telegram_operacion(
        simbolo=simbolo,
        operacion=str(plan["lado"]),
        entrada=entrada_val,
        sl=float(plan["sl"]),
        tp1=float(plan["tp1"]) if plan.get("tp1") is not None else None,
        tp2=float(plan["tp"]) if plan.get("tp") is not None else None,
        digitos=digitos,
        fuente=f"Plan de Entrada SMC ({tf}) · {accion}",
    )


def formatear_senal(d, simbolo: str, riesgo_usd: float, volumen: float, modo: str, ejecucion: str,
                    noticias: str, sentimiento: str, digitos: int = 2) -> str:
    fuente = f"MESA ({modo}) · {ejecucion} · Riesgo {riesgo_usd:,.2f} USD ({volumen} lotes)"
    return formatear_alerta_telegram_operacion(
        simbolo=simbolo,
        operacion=d.accion,
        entrada=float(d.entrada),
        sl=float(d.sl) if getattr(d, "sl", None) else None,
        tp=float(d.tp) if getattr(d, "tp", None) else None,
        digitos=digitos,
        fuente=fuente,
    )
