"""Control interactivo de la Mesa desde Telegram (teclado, comandos y botones inline).

Seguridad:
- Solo responde al TELEGRAM_CHAT_ID autorizado (ignora cualquier otro chat/usuario).
- Toda operación de riesgo (Comprar, Vender, BE todo, Cerrar posición, Proteger ganadoras)
  exige confirmación explícita en 2 pasos mediante botones inline con TTL de 5 minutos y uso único.
- Respeta siempre el bloqueo anti-cobertura (nunca abre compra y venta simultáneas en el mismo símbolo)
  y el aislamiento por magic de MT5 (solo modifica/cierra posiciones con el magic propio de la Mesa).
- Todas las llamadas a MT5 pasan bajo _MT5_LOCK para seguridad entre hilos.
"""
from __future__ import annotations

import json
import logging
import math
import re
import secrets
import threading
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from . import estrategia_f2 as f2
from . import risk
from .estructura_grafico import construir_analisis_grafico
from .mt5_client import _MT5_LOCK
from .telegram import (
    Telegram,
    formatear_plan_entrada_telegram,
    normalizar_par_telegram,
)

log = logging.getLogger("mesa.telegram_control")

TTL_CONFIRMACION_S = 300.0
RIESGO_MANUAL_PCT_MAX = 0.10
BACKOFF_BASE_S = 5.0
BACKOFF_MAX_S = 60.0

ALIAS_SIMBOLO_MT5 = {
    "XAUUSD": "GOLD",
    "GOLD": "GOLD",
    "BTCUSD": "BTCUSD",
    "ETHUSD": "ETHUSD",
    "US100": "US100Cash",
    "US100CASH": "US100Cash",
}


def teclado_principal() -> dict[str, Any]:
    """ReplyKeyboard exacto de 5 filas solicitado por el usuario."""
    return {
        "keyboard": [
            [{"text": "🟢 Comprar"}, {"text": "🔴 Vender"}],
            [{"text": "📊 Estado"}, {"text": "💼 Posiciones"}, {"text": "💰 Ganancias"}],
            [{"text": "🎯 Plan"}, {"text": "⏯️ Robot ON/OFF"}],
        ],
        "resize_keyboard": True,
        "is_persistent": True,
    }


def _limpiar_texto_boton(texto: str) -> str:
    """Quita emojis, acentos y espacios redundantes para normalizar botones y comandos."""
    raw = (texto or "").strip()
    if not raw:
        return ""
    if raw.startswith("/"):
        return raw.split()[0].split("@")[0].lower()
    norm = unicodedata.normalize("NFKD", raw)
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    norm = re.sub(r"[^a-zA-Z0-9/_ ]+", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip().lower()
    return norm


_MAPA_COMANDOS: dict[str, str] = {
    "/start": "menu",
    "/menu": "menu",
    "/ayuda": "menu",
    "/help": "menu",
    "menu": "menu",
    "ayuda": "menu",
    "/estado": "estado",
    "estado": "estado",
    "/posiciones": "posiciones",
    "posiciones": "posiciones",
    "/ganancias": "ganancias",
    "ganancias": "ganancias",
    "/plan": "plan",
    "plan": "plan",
    "/grafico": "grafico",
    "grafico": "grafico",
    "/winner": "winner",
    "winner": "winner",
    "/be": "be_todo",
    "/be_todo": "be_todo",
    "be todo": "be_todo",
    "be_todo": "be_todo",
    "be": "be_todo",
    "/robot": "robot_toggle",
    "robot on/off": "robot_toggle",
    "robot on off": "robot_toggle",
    "robot": "robot_toggle",
    "/pausa": "pausa",
    "pausa": "pausa",
    "/reanudar": "reanudar",
    "reanudar": "reanudar",
    "/comprar": "comprar",
    "comprar": "comprar",
    "/vender": "vender",
    "vender": "vender",
    "/cerrar_todo": "cerrar_todo",
    "cerrar todo": "cerrar_todo",
    "cerrar_todo": "cerrar_todo",
}


def normalizar_comando(texto: str) -> str | None:
    """Convierte texto de botón (con o sin emoji) o comando slash en acción canónica."""
    clave = _limpiar_texto_boton(texto)
    if not clave:
        return None
    return _MAPA_COMANDOS.get(clave)


def _resolver_simbolo(sym_raw: str, simbolos_activos: tuple[str, ...] | list[str]) -> str:
    """Resuelve un alias (ej. XAUUSD) al símbolo configurado en s.simbolos (ej. GOLD)."""
    u = (sym_raw or "").strip().upper()
    mapa_activos = {s.upper(): s for s in simbolos_activos}
    if u in mapa_activos:
        return mapa_activos[u]
    canon = ALIAS_SIMBOLO_MT5.get(u, sym_raw)
    if canon.upper() in mapa_activos:
        return mapa_activos[canon.upper()]
    return canon


def _atr_simple(df, periodo: int = 14) -> float:
    """Calcula ATR(periodo) simple sobre un DataFrame OHLC de velas."""
    if df is None or len(df) < 2:
        return 0.0
    try:
        highs = df["high"].astype(float).tolist()
        lows = df["low"].astype(float).tolist()
        closes = df["close"].astype(float).tolist()
    except Exception:
        return 0.0
    trs: list[float] = []
    for i in range(1, len(closes)):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
        trs.append(tr)
    if not trs:
        return 0.0
    ventana = trs[-periodo:]
    return sum(ventana) / len(ventana)


def _es_posicion_elegible_be(pos) -> bool:
    """True si la posición va en ganancia y su SL aún NO está en break-even o mejor."""
    try:
        profit = float(getattr(pos, "profit", 0.0) or 0.0)
        if profit <= 0:
            return False
        entry = float(getattr(pos, "price_open", 0.0) or 0.0)
        sl = float(getattr(pos, "sl", 0.0) or 0.0)
        es_buy = int(getattr(pos, "type", 0)) == 0
        if entry <= 0:
            return False
        if sl <= 0:
            return True
        return (sl < entry - 1e-9) if es_buy else (sl > entry + 1e-9)
    except Exception:
        return False


def _calcular_sl_proteccion(pos, precio_actual: float | None = None, digitos: int = 2) -> float:
    """Calcula un SL protector: BE si aún está en riesgo, o bloquea ~35% de la ganancia flotante si ya está en BE."""
    entry = float(getattr(pos, "price_open", 0.0))
    sl = float(getattr(pos, "sl", 0.0) or 0.0)
    es_buy = int(getattr(pos, "type", 0)) == 0
    if _es_posicion_elegible_be(pos) or precio_actual is None:
        return round(entry, digitos)
    if es_buy:
        objetivo = entry + 0.35 * max(0.0, precio_actual - entry)
        return round(max(entry, sl, objetivo), digitos)
    objetivo = entry - 0.35 * max(0.0, entry - precio_actual)
    return round(min(entry, sl if sl > 0 else entry, objetivo), digitos)


TZ_GANANCIAS = "America/Guatemala"


def _gan_dt(valor: Any) -> datetime | None:
    """Convierte una fecha del registro (UTC si no trae zona) a hora de Guatemala."""
    if valor is None or valor == "":
        return None
    try:
        from .atribucion import _a_utc

        dt = _a_utc(valor)
        return dt.astimezone(ZoneInfo(TZ_GANANCIAS)) if dt is not None else None
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _gan_servidor(valor: Any) -> datetime | None:
    """Convierte los timestamps de MT5 (hora del servidor XM) a hora de Guatemala."""
    try:
        if not valor:
            return None
        from .mt5_client import TZ_SERVER

        naive = datetime(1970, 1, 1) + timedelta(seconds=int(valor))
        return naive.replace(tzinfo=TZ_SERVER).astimezone(ZoneInfo(TZ_GANANCIAS))
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _gan_num(valor: Any) -> float | None:
    try:
        if valor is None or valor == "":
            return None
        n = float(valor)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None


def _gan_pnl(op: dict) -> float | None:
    for clave in ("pnl_usd", "resultado", "pnl", "profit"):
        if clave in op:
            n = _gan_num(op.get(clave))
            if n is not None:
                return n
    return None


def _gan_usd(n: float) -> str:
    return f"{(round(n, 2) or 0.0):+.2f}"


def _gan_hora(dt: datetime, hoy: Any) -> str:
    return dt.strftime("%H:%M" if dt.date() == hoy else "%d/%m %H:%M")


def _gan_operacion(lado: Any, volumen: Any) -> str:
    s = str(lado if lado is not None else "").upper()
    s = {"BUY": "COMPRA", "SELL": "VENTA", "0": "COMPRA", "1": "VENTA"}.get(s, s) or "OPERACIÓN"
    v = _gan_num(volumen)
    return f"{s} {v:.2f}" if v is not None else s


def _gan_conteo(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _gan_magic(valor: Any) -> int:
    try:
        return int(valor or 0)
    except (TypeError, ValueError):
        return 0


def _gan_seccion(magic: Any, magic_mesa: Any = 7700000) -> str:
    n = _gan_magic(magic)
    if n == 7700000 or n == _gan_magic(magic_mesa):
        return "MESA"
    if n == 20261124:
        return "GOLD_NEXUS"
    if 2026112800 <= n <= 2026112899:
        return "NEXUS_BTC_V858"
    if 2026122600 <= n <= 2026122699:
        return "NEXUS_ETH"
    if 2026122800 <= n <= 2026122899:
        return "NEXUS_US100"
    if n == 0:
        return "Manual"
    return f"Otros (magic {n})"


def _gan_clave_deal(d: Any) -> tuple:
    return (int(getattr(d, "time", 0) or 0), int(getattr(d, "time_msc", 0) or 0), int(getattr(d, "ticket", 0) or 0))


def _dividir_mensaje(texto: str, limite: int = 3500) -> list[str]:
    """Divide por líneas para no cortar el detalle de operaciones en Telegram."""
    partes: list[str] = []
    actual = ""
    for linea in texto.split("\n"):
        while len(linea) > limite:
            if actual:
                partes.append(actual)
                actual = ""
            partes.append(linea[:limite])
            linea = linea[limite:]
        candidato = f"{actual}\n{linea}" if actual else linea
        if len(candidato) > limite:
            partes.append(actual)
            actual = linea
        else:
            actual = candidato
    if actual or not partes:
        partes.append(actual)
    return partes


class ControlTelegram:
    """Motor de comandos y botones inline para controlar mesa_trading_btc desde Telegram."""

    def __init__(
        self,
        settings,
        tg: Telegram,
        est,
        get_mt: Callable[[], Any],
        *,
        clock: Callable[[], float] = time.time,
    ):
        self.s = settings
        self.tg = tg
        self.est = est
        self.get_mt = get_mt
        self._clock = clock
        self._pendientes: dict[str, dict[str, Any]] = {}
        self._pend_lock = threading.Lock()

    # ------------------------------------------------------------ envío HTTP
    def _enviar(
        self,
        texto: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> int | None:
        if not self.tg.activo:
            return None
        if texto.startswith("💰 Ganancias de hoy") and len(texto.encode("utf-16-le")) // 2 > 4000:
            partes = _dividir_mensaje(texto, limite=1900)
            respuesta = None
            for i, parte in enumerate(partes):
                respuesta = self._enviar(parte, reply_markup=reply_markup if i == len(partes) - 1 else None)
            return respuesta
        params: dict[str, Any] = {
            "chat_id": self.tg.chat_id,
            "text": texto[:4000],
            "disable_web_page_preview": True,
        }
        if reply_markup is not None:
            params["reply_markup"] = reply_markup
        try:
            res = self.tg._call("sendMessage", **params)
            return int(res["message_id"])
        except Exception as e:
            log.error("Telegram control sendMessage falló: %s", str(e)[:200])
            return None

    def _responder_callback(self, callback_id: str, texto: str = "") -> None:
        if not self.tg.activo or not callback_id:
            return
        try:
            self.tg._call("answerCallbackQuery", callback_query_id=callback_id, text=texto[:180])
        except Exception as e:
            log.debug("answerCallbackQuery falló: %s", str(e)[:120])

    # ------------------------------------------------------------ confirmaciones TTL
    def _limpiar_pendientes(self) -> None:
        ahora = self._clock()
        expirados = [k for k, v in self._pendientes.items() if ahora > v.get("expira", 0)]
        for k in expirados:
            self._pendientes.pop(k, None)

    def _crear_pendiente(self, payload: dict[str, Any]) -> str:
        token = secrets.token_hex(6)
        with self._pend_lock:
            self._limpiar_pendientes()
            self._pendientes[token] = {
                **payload,
                "expira": self._clock() + TTL_CONFIRMACION_S,
            }
        return token

    def _consumir_pendiente(self, token: str) -> dict[str, Any] | None:
        with self._pend_lock:
            self._limpiar_pendientes()
            return self._pendientes.pop(token, None)

    # ------------------------------------------------------------ autorización
    def es_autorizado(self, chat_id: Any) -> bool:
        return bool(self.tg.chat_id) and str(chat_id) == str(self.tg.chat_id)

    # ------------------------------------------------------------ router de updates
    def procesar_update(self, update: dict[str, Any]) -> dict[str, Any] | None:
        """Procesa un update de Telegram (message o callback_query).
        Devuelve un dict resumen {texto, reply_markup} o None si fue ignorado/no autorizado.
        """
        if "callback_query" in update:
            cb = update.get("callback_query") or {}
            msg = cb.get("message") or {}
            chat_id = (msg.get("chat") or {}).get("id")
            if chat_id is None:
                chat_id = (cb.get("from") or {}).get("id")
            if not self.es_autorizado(chat_id):
                log.warning("Telegram callback ignorado de chat no autorizado: %s", chat_id)
                return None
            cb_id = str(cb.get("id") or "")
            data = str(cb.get("data") or "").strip()
            texto, markup = self.manejar_callback(data)
            self._responder_callback(cb_id)
            if texto:
                self._enviar(texto, reply_markup=markup)
            return {"texto": texto, "reply_markup": markup}

        if "message" in update:
            m = update.get("message") or {}
            chat_id = (m.get("chat") or {}).get("id")
            if not self.es_autorizado(chat_id):
                log.warning("Telegram mensaje ignorado de chat no autorizado: %s", chat_id)
                return None
            raw_text = str(m.get("text") or "").strip()
            if not raw_text:
                return None
            accion = normalizar_comando(raw_text)
            if accion is None:
                return None
            texto, markup = self.manejar_accion(accion)
            if texto:
                self._enviar(texto, reply_markup=markup)
            return {"texto": texto, "reply_markup": markup}

        return None

    # ------------------------------------------------------------ handlers de botones/comandos
    def manejar_accion(self, accion: str) -> tuple[str, dict[str, Any] | None]:
        if accion == "menu":
            return self._cmd_menu()
        if accion == "estado":
            return self._cmd_estado(), teclado_principal()
        if accion == "posiciones":
            return self._cmd_posiciones()
        if accion == "ganancias":
            return self._cmd_ganancias(), teclado_principal()
        if accion == "plan":
            return self._cmd_plan(), teclado_principal()
        if accion == "grafico":
            return self._cmd_grafico(), teclado_principal()
        if accion == "winner":
            return self._cmd_winner()
        if accion == "be_todo":
            return self._cmd_be_todo()
        if accion == "robot_toggle":
            return self._cmd_robot_toggle(), teclado_principal()
        if accion == "pausa":
            self.est["pausado"] = True
            return "⏸️ Robot PAUSADO — sigue vigilando y enviando señales, pero NO abre nuevas órdenes automáticas.", teclado_principal()
        if accion == "reanudar":
            self.est["pausado"] = False
            return "▶️ Robot ACTIVO — la Mesa volverá a abrir operaciones automáticas.", teclado_principal()
        if accion == "comprar":
            return self._cmd_elegir_simbolo(lado=1)
        if accion == "vender":
            return self._cmd_elegir_simbolo(lado=-1)
        if accion == "cerrar_todo":
            return self._cmd_cerrar_todo_pedir()
        return "Comando no reconocido. Usa 🏠 Menu para ver las opciones.", teclado_principal()

    def _cmd_menu(self) -> tuple[str, dict[str, Any]]:
        pausado = bool(self.est.get("pausado", False))
        estado_txt = "⏸️ PAUSADO" if pausado else "▶️ ACTIVO"
        mt = self.get_mt()
        pos_txt = "MT5 desconectado"
        if mt is not None:
            try:
                with _MT5_LOCK:
                    ps = mt.posiciones_cuenta()
                    propias = [p for p in ps if getattr(p, "magic", None) == self.s.magic]
                pos_txt = f"{len(propias)} MESA / {len(ps)} total cuenta"
            except Exception as e:
                pos_txt = f"MT5 error ({str(e)[:60]})"
        pares = ", ".join(normalizar_par_telegram(sym) for sym in self.s.simbolos)
        txt = (
            f"🏠 Control MESA — {estado_txt}\n"
            f"Modo: {self.s.modo} · Pares: {pares}\n"
            f"Posiciones: {pos_txt}\n"
            f"Usa los botones del teclado para operar, revisar planes o proteger ganancias."
        )
        return txt, teclado_principal()

    def _cmd_estado(self) -> str:
        pausado = bool(self.est.get("pausado", False))
        estado_txt = "⏸️ PAUSADO" if pausado else "▶️ ACTIVO"
        lineas = [
            f"📊 Estado MESA — {estado_txt}",
            f"Modo: {self.s.modo} · Último ciclo: {self.est.get('ultimo_ciclo') or '—'}",
        ]
        estr_parts = []
        for sym in self.s.simbolos:
            try:
                dep = f2.despliegue(sym)
                fam = dep.get("familia") or "MESA"
                st = dep.get("estado") or "activo"
                estr_parts.append(f"{normalizar_par_telegram(sym)} ({fam}: {st})")
            except Exception:
                estr_parts.append(normalizar_par_telegram(sym))
        lineas.append("Estrategias: " + ", ".join(estr_parts))

        mt = self.get_mt()
        if mt is None:
            lineas.append("⚠️ MT5 no conectado en este momento.")
            return "\n".join(lineas)

        try:
            with _MT5_LOCK:
                a = mt.cuenta()
                ps_all = mt.posiciones_cuenta()
                ps_propias = [p for p in ps_all if getattr(p, "magic", None) == self.s.magic]
                loc = datetime.now(ZoneInfo(self.s.tz_local))
                dia = mt.resumen_dia_cuenta(loc.date())
            margin = float(getattr(a, "margin", 0.0) or 0.0)
            margin_free = float(getattr(a, "margin_free", 0.0) or 0.0)
            tipo = "DEMO" if mt.es_demo() else "REAL"
            lineas.append(f"Cuenta {a.login} ({tipo})")
            lineas.append(
                f"Balance: USD {a.balance:,.2f} | Equity: USD {a.equity:,.2f}\n"
                f"Margen usado: USD {margin:,.2f} | Libre: USD {margin_free:,.2f}"
            )
            pnl_hoy = float(dia.get("pnl_hoy", 0.0) or 0.0)
            flot = sum(float(getattr(p, "profit", 0.0) or 0.0) for p in ps_all)
            lineas.append(f"PnL hoy cuenta: {pnl_hoy:+.2f} USD | Flotante: {flot:+.2f} USD")
            lineas.append(f"Posiciones abiertas: {len(ps_propias)} MESA / {len(ps_all)} total cuenta")
        except Exception as e:
            lineas.append(f"⚠️ Error leyendo MT5: {str(e)[:180]}")
        return "\n".join(lineas)

    def _cmd_posiciones(self) -> tuple[str, dict[str, Any] | None]:
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado.", teclado_principal()
        try:
            with _MT5_LOCK:
                ps = mt.posiciones_cuenta()
        except Exception as e:
            return f"⚠️ Error leyendo posiciones: {str(e)[:180]}", teclado_principal()

        if not ps:
            return "💼 Posiciones abiertas: ninguna en la cuenta.", teclado_principal()

        lineas = [f"💼 Posiciones abiertas ({len(ps)}):"]
        botones: list[list[dict[str, str]]] = []
        total_pnl = 0.0
        for p in ps:
            es_buy = int(getattr(p, "type", 0)) == 0
            lado_txt = "COMPRA" if es_buy else "VENTA"
            par = normalizar_par_telegram(getattr(p, "symbol", ""))
            pnl = float(getattr(p, "profit", 0.0) or 0.0)
            total_pnl += pnl
            es_propia = getattr(p, "magic", None) == self.s.magic
            tag = "MESA" if es_propia else f"magic {getattr(p, 'magic', 0)}"
            icon = "🟢" if pnl >= 0 else "🔴"
            lineas.append(
                f"{icon} #{p.ticket} {par} {lado_txt} {p.volume:g}L [{tag}]\n"
                f"   Entry {p.price_open:,.2f} · SL {p.sl:,.2f} · TP {p.tp:,.2f} · PnL {pnl:+.2f} USD"
            )
            if es_propia:
                fila = []
                if _es_posicion_elegible_be(p):
                    fila.append({"text": f"🛡️ BE #{p.ticket}", "callback_data": f"be_ask:{p.ticket}"})
                fila.append({"text": f"❌ Cerrar #{p.ticket}", "callback_data": f"close_ask:{p.ticket}"})
                botones.append(fila)
        lineas.append(f"Total flotante: {total_pnl:+.2f} USD")
        if not botones:
            return "\n".join(lineas), teclado_principal()
        return "\n".join(lineas), {"inline_keyboard": botones}

    def _cmd_ganancias(self) -> str:
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado."
        try:
            with _MT5_LOCK:
                loc = datetime.now(ZoneInfo(TZ_GANANCIAS))
                hoy = loc.date()
                res_cta = mt.resumen_dia_cuenta(hoy)
                res_mesa = mt.resumen_dia(hoy)
                ops_hoy = mt.operaciones_dia(hoy)
                ps = list(mt.posiciones_cuenta() or [])

                def _opcional(nombre: str) -> list | None:
                    fn = getattr(mt, nombre, None)
                    if not callable(fn):
                        return None
                    try:
                        datos = fn()
                    except Exception as e:
                        log.debug("No se pudo leer %s para Ganancias: %s", nombre, e)
                        return None
                    return datos if isinstance(datos, (list, tuple)) else None

                recientes = _opcional("operaciones_cerradas_recientes") or []
                deals = _opcional("_deals_cuenta")
                # Recuperar la apertura si la posición se abrió antes de la ventana reciente.
                if deals is not None:
                    deals = list(deals)
                    con_apertura = {
                        str(getattr(d, "position_id", "") or "")
                        for d in deals
                        if getattr(d, "type", 0) in (0, 1) and getattr(d, "entry", None) == 0
                    }
                    faltantes: dict[str, int] = {}
                    for d in deals:
                        pid_d = getattr(d, "position_id", None)
                        if not pid_d or getattr(d, "type", 0) not in (0, 1):
                            continue
                        if getattr(d, "entry", None) not in (1, 2, 3) or str(pid_d) in con_apertura:
                            continue
                        dt_d = _gan_servidor(getattr(d, "time", None))
                        if dt_d is not None and dt_d.date() == hoy:
                            faltantes[str(pid_d)] = int(pid_d)
                    buscar_posicion = getattr(mt, "_deals_posicion", None)
                    if callable(buscar_posicion):
                        for pid_d, numero in faltantes.items():
                            try:
                                anteriores = buscar_posicion(numero)
                            except Exception as e:
                                log.debug("No se pudo leer la apertura de la posición %s: %s", pid_d, e)
                                continue
                            if isinstance(anteriores, (list, tuple)):
                                tickets = {getattr(d, "ticket", None) for d in deals if getattr(d, "ticket", None)}
                                for d in anteriores:
                                    if str(getattr(d, "position_id", "") or "") != pid_d:
                                        continue
                                    # Solo incorporar aperturas; los cierres de hoy ya están en deals.
                                    if getattr(d, "type", 0) in (0, 1) and getattr(d, "entry", None) == 0:
                                        tk_d = getattr(d, "ticket", None)
                                        if not tk_d or tk_d not in tickets:
                                            deals.append(d)
                                            if tk_d:
                                                tickets.add(tk_d)
        except Exception as e:
            return f"⚠️ Error consultando ganancias: {str(e)[:180]}"

        ops_hoy = [o for o in (ops_hoy or []) if isinstance(o, dict)]
        flot_cuenta = sum(float(getattr(p, "profit", 0.0) or 0.0) for p in ps)
        flot_mesa = sum(float(getattr(p, "profit", 0.0) or 0.0) for p in ps if getattr(p, "magic", None) == self.s.magic)
        cerrado_cta = float(res_cta.get("realizado", 0.0) or 0.0)
        cerrado_mesa = float(res_mesa.get("realizado", 0.0) or 0.0)
        total_cta = cerrado_cta + flot_cuenta
        total_mesa = cerrado_mesa + flot_mesa

        lineas = [
            f"💰 Ganancias de hoy ({hoy.isoformat()}):",
            f"Cuenta total: {total_cta:+.2f} USD (cerrado {cerrado_cta:+.2f} · flotante {flot_cuenta:+.2f})",
            "",
            f"🤖 MESA: {total_mesa:+.2f} USD (cerrado {cerrado_mesa:+.2f} · flotante {flot_mesa:+.2f})",
        ]

        configurados = [str(s) for s in (getattr(self.s, "simbolos", ()) or ())]

        def _simbolo(raw: Any) -> str:
            s = str(raw or "").strip() or "?"
            u = s.upper()
            if u in ("GOLD", "XAUUSD"):
                return next((c for c in configurados if c.upper() in ("GOLD", "XAUUSD")), "GOLD")
            if u in ("US100", "US100CASH"):
                return next((c for c in configurados if c.upper() in ("US100", "US100CASH")), "US100Cash")
            return ALIAS_SIMBOLO_MT5.get(u, s)

        avisos: list[str] = []
        registros: list[dict] = []
        data_dir = getattr(self.s, "data_dir", None)
        if data_dir is not None:
            ruta = Path(data_dir) / "operaciones_cerradas.jsonl"
            try:
                if ruta.exists():
                    for linea in ruta.read_text(encoding="utf-8-sig", errors="replace").splitlines():
                        if not linea.strip():
                            continue
                        try:
                            obj = json.loads(linea)
                        except ValueError:
                            obj = None
                        if isinstance(obj, dict):
                            registros.append(obj)
                        elif "⚠️ Hay registros ilegibles en el historial de cierres." not in avisos:
                            avisos.append("⚠️ Hay registros ilegibles en el historial de cierres.")
            except OSError as e:
                log.warning("No se pudo leer operaciones_cerradas.jsonl: %s", e)
                avisos.append("⚠️ No se pudo leer el historial local; se usan los datos de MT5.")

        abiertas_ids = {str(getattr(p, "ticket", "")) for p in ps}
        abiertas_ids |= {str(getattr(p, "identifier")) for p in ps if getattr(p, "identifier", None)}

        entradas: dict[str, datetime] = {}
        por_posicion: dict[str, list] = {}
        for i, d in enumerate(deals or []):
            if getattr(d, "type", 0) not in (0, 1):
                continue
            pid = str(getattr(d, "position_id", "") or "") or f"sin_posicion_{i}"
            por_posicion.setdefault(pid, []).append(d)
            if getattr(d, "entry", None) == 0:
                dt = _gan_servidor(getattr(d, "time", None))
                if dt is not None and (pid not in entradas or dt < entradas[pid]):
                    entradas[pid] = dt

        def _pid_abierta(p: Any) -> str:
            return str(getattr(p, "identifier", None) or getattr(p, "ticket", "") or "")

        aperturas: dict[str, Any] = {}
        for pid, ds in por_posicion.items():
            ds.sort(key=_gan_clave_deal)
            for d in ds:
                if getattr(d, "entry", None) == 0:
                    aperturas[pid] = d
                    break

        magics: dict[str, int] = {pid: _gan_magic(getattr(d, "magic", 0)) for pid, d in aperturas.items()}
        for p in ps:
            magic_p = getattr(p, "magic", 0)
            for pid in (_pid_abierta(p), str(getattr(p, "ticket", "") or "")):
                if pid and pid not in magics:
                    magics[pid] = _gan_magic(magic_p)
        for o in registros + list(recientes):
            if isinstance(o, dict) and o.get("ticket") and o.get("magic") is not None:
                magics.setdefault(str(o["ticket"]), _gan_magic(o.get("magic")))

        def _es_hoy(dt: datetime | None) -> bool:
            return dt is not None and dt.date() == hoy

        cierres_mt5: dict[str, dict] = {}
        for pid, ds in por_posicion.items():
            salidas = [
                d for d in ds
                if getattr(d, "entry", None) in (1, 2, 3) and _es_hoy(_gan_servidor(getattr(d, "time", None)))
            ]
            if not salidas:
                continue
            ultima = salidas[-1]
            apertura_d = aperturas.get(pid)
            magic = magics.get(pid, _gan_magic(getattr(salidas[0], "magic", 0)))
            seccion = _gan_seccion(magic, self.s.magic)
            if apertura_d is not None:
                lado = int(getattr(apertura_d, "type", 0) or 0)
            else:
                tipo_salida = int(getattr(salidas[0], "type", 0) or 0)
                lado = 1 - tipo_salida
            volumenes = [_gan_num(getattr(d, "volume", None)) for d in salidas]
            volumen = sum(v for v in volumenes if v is not None) if all(v is not None for v in volumenes) else None
            if volumen is None and apertura_d is not None:
                volumen = getattr(apertura_d, "volume", None)
            neto = sum(
                float(getattr(d, k, 0.0) or 0.0)
                for d in salidas
                for k in ("profit", "swap", "commission", "fee")
            )
            motivo = getattr(ultima, "reason", None)
            a_mano = seccion != "Manual" and (
                motivo in (0, 1, 2)
                or (motivo is None and _gan_magic(getattr(ultima, "magic", 0)) == 0)
            )
            parcial = pid in abiertas_ids
            marca = (" (parcial)" if parcial else "") + (" (cerrada a mano)" if a_mano else "")
            cierres_mt5[pid] = {
                "seccion": seccion,
                "sym": _simbolo(getattr(ultima, "symbol", "")),
                "lado": lado,
                "volumen": volumen,
                "pnl": neto,
                "apertura": entradas.get(pid),
                "cierre": _gan_servidor(getattr(ultima, "time", None)),
                "marca": marca,
            }

        for o in ops_hoy:
            tk = str(o.get("ticket") or "")
            hora = str(o.get("hora") or "")
            if tk and tk not in entradas and re.fullmatch(r"\d{2}:\d{2}", hora):
                try:
                    h, mi = (int(x) for x in hora.split(":"))
                    tz_op = ZoneInfo(getattr(self.s, "tz_local", TZ_GANANCIAS) or TZ_GANANCIAS)
                    base = datetime.now(tz_op)
                    entradas[tk] = base.replace(hour=h, minute=mi, second=0, microsecond=0).astimezone(ZoneInfo(TZ_GANANCIAS))
                except ValueError:
                    pass

        cerradas: list[dict] = []
        vistos: set[str] = set()

        def _agregar_cerrada(o: dict, desde_mt5: bool = False) -> None:
            if not isinstance(o, dict) or o.get("prueba"):
                return
            tk = str(o.get("ticket") or "")
            estado = str(o.get("estado") or "").strip().lower()
            if estado and estado != "cerrada":
                return
            if desde_mt5 and not estado:
                # Compatibilidad con adaptadores antiguos que solo devuelven cierres.
                if not any(k in o for k in ("pnl_usd", "pnl", "profit")):
                    return
            if tk and (tk in vistos or tk in abiertas_ids):
                return
            if tk in aperturas:
                if _gan_seccion(magics[tk], self.s.magic) != "MESA":
                    return
            elif o.get("magic") is not None and str(o.get("magic")) != str(self.s.magic):
                return
            cierre = _gan_dt(o.get("ts_utc"))
            if cierre is None:
                if not desde_mt5 or o.get("ts_utc"):
                    return
            elif cierre.date() != hoy:
                return
            pnl = _gan_pnl(o)
            if pnl is None:
                return
            apertura = _gan_dt(o.get("ts_apertura_utc") or o.get("ts_entrada")) or entradas.get(tk)
            if tk:
                vistos.add(tk)
            cerradas.append({
                "sym": _simbolo(o.get("simbolo") or o.get("symbol")),
                "lado": o.get("lado"),
                "volumen": o.get("volumen"),
                "pnl": pnl,
                "apertura": apertura,
                "cierre": cierre,
                "marca": cierres_mt5.get(tk, {}).get("marca", ""),
            })

        # Fuente principal: historial local de cierres de MESA (más recientes primero).
        for o in registros:
            _agregar_cerrada(o)
        # Cubrir cierres recién ocurridos que el siguiente ciclo todavía no guardó.
        for o in recientes:
            if isinstance(o, dict) and o.get("ticket"):
                _agregar_cerrada(o, desde_mt5=True)
        for o in ops_hoy:
            if o.get("ticket") or not registros:
                _agregar_cerrada(o, desde_mt5=True)
        # Completar con cierres de MESA presentes en MT5, incluidos los cierres parciales.
        for pid, c in cierres_mt5.items():
            if c["seccion"] != "MESA" or pid in vistos:
                continue
            apertura_d = aperturas.get(pid)
            if apertura_d is not None and "PRUEBA" in str(getattr(apertura_d, "comment", "") or "").upper():
                continue
            vistos.add(pid)
            cerradas.append(dict(c))

        por_sym: dict[str, dict[str, Any]] = {}

        def _grupo(grupos: dict, sym: str) -> dict:
            return grupos.setdefault(sym, {"cerrado": 0.0, "flotante": 0.0, "nc": 0, "na": 0, "detalles": [], "cierres": [], "abiertas": []})

        def _orden(o: dict):
            dt = o.get("cierre")
            return dt.timestamp() if dt is not None else float("inf")

        for o in sorted(cerradas, key=_orden):
            b = _grupo(por_sym, o["sym"])
            b["cerrado"] += o["pnl"]
            b["nc"] += 1
            ap, ci = o.get("apertura"), o.get("cierre")
            if ap is not None and ci is not None:
                tiempo = f"{_gan_hora(ap, hoy)}→{_gan_hora(ci, hoy)}"
            elif ci is not None:
                tiempo = f"cierre {_gan_hora(ci, hoy)}"
            else:
                tiempo = "cerrada"
            b["detalles"].append(
                f"    {tiempo} {_gan_operacion(o['lado'], o['volumen'])} · {_gan_usd(o['pnl'])}{o.get('marca', '')}"
            )

        def _tiempo(o: dict) -> str:
            ap, ci = o.get("apertura"), o.get("cierre")
            if ap is not None and ci is not None:
                return f"{_gan_hora(ap, hoy)}→{_gan_hora(ci, hoy)}"
            if ci is not None:
                return f"cierre {_gan_hora(ci, hoy)}"
            return "cerrada"

        def _cabecera(titulo: str, cerrado: float, flotante: float) -> str:
            total = cerrado + flotante
            return f"{titulo}: {_gan_usd(total)} USD (cerrado {_gan_usd(cerrado)} · flotante {_gan_usd(flotante)})"

        otros: dict[str, dict[str, dict[str, Any]]] = {}

        def _grupo_otro(seccion: str, sym: str) -> dict:
            return _grupo(otros.setdefault(seccion, {}), sym)

        for c in sorted(cierres_mt5.values(), key=_orden):
            if c["seccion"] == "MESA":
                continue
            b = _grupo_otro(c["seccion"], c["sym"])
            b["cerrado"] += c["pnl"]
            b["nc"] += 1
            b["cierres"].append(
                (c["cierre"].timestamp(), f"    {_tiempo(c)} {_gan_operacion(c['lado'], c['volumen'])} · {_gan_usd(c['pnl'])}{c['marca']}")
            )

        for p in ps:
            sym = _simbolo(getattr(p, "symbol", "?"))
            pnl = float(getattr(p, "profit", 0.0) or 0.0)
            pid = _pid_abierta(p)
            magic = magics.get(pid, _gan_magic(getattr(p, "magic", 0)))
            seccion = _gan_seccion(magic, self.s.magic)
            propia = seccion == "MESA"
            b = _grupo(por_sym, sym) if propia else _grupo_otro(seccion, sym)
            b["flotante"] += pnl
            b["na"] += 1
            ap = entradas.get(pid) or _gan_servidor(getattr(p, "time", None)) or entradas.get(str(getattr(p, "ticket", "")))
            tiempo = f"{_gan_hora(ap, hoy)} " if ap is not None else ""
            operacion = _gan_operacion(int(getattr(p, "type", 0) or 0), getattr(p, "volume", None))
            detalle = f"    {tiempo}{operacion} · abierta {_gan_usd(pnl)}"
            if propia:
                b["detalles"].append(detalle)
            else:
                b["abiertas"].append(detalle)

        if por_sym:
            for sym, b in sorted(por_sym.items()):
                total = b["cerrado"] + b["flotante"]
                lineas.append(f"  • {sym} {_gan_usd(total)}")
                lineas.extend(b["detalles"])
        else:
            lineas.append("    sin operaciones")

        suma_cerradas = sum(o["pnl"] for o in cerradas)
        diferencia = cerrado_mesa - suma_cerradas
        if abs(diferencia) >= 0.01 and registros:
            avisos.append(f"⚠️ Diferencia entre el detalle de cierres MESA y el total MT5: {_gan_usd(diferencia)} USD.")

        titulos = {
            "GOLD_NEXUS": "🥇 GOLD_NEXUS",
            "NEXUS_BTC_V858": "₿ NEXUS_BTC_V858",
            "NEXUS_ETH": "Ξ NEXUS_ETH",
            "NEXUS_US100": "📈 NEXUS_US100",
            "Manual": "✋ Manual",
        }
        for seccion in sorted(k for k in otros if k not in titulos):
            titulos[seccion] = f"🔹 {seccion}"

        lineas.append("")
        for seccion, titulo in titulos.items():
            grupos = otros.get(seccion, {})
            if not grupos:
                if deals is None:
                    lineas.append(f"{titulo}: historial no disponible")
                else:
                    lineas.append(f"{titulo}: sin operaciones")
                continue
            cerrado = sum(b["cerrado"] for b in grupos.values())
            flotante = sum(b["flotante"] for b in grupos.values())
            lineas.append(_cabecera(titulo, cerrado, flotante))
            agrupar = seccion == "Manual" or seccion.startswith("Otros (") or len(grupos) > 1
            # Cierres de todos los pares en orden cronológico, seguidos de las posiciones abiertas.
            if agrupar:
                for sym, b in sorted(grupos.items(), key=lambda kv: kv[0]):
                    lineas.append(f"  • {sym} {_gan_usd(b['cerrado'] + b['flotante'])}")
                    lineas.extend(t for _, t in sorted(b["cierres"], key=lambda x: x[0]))
                    lineas.extend(b["abiertas"])
            else:
                for b in grupos.values():
                    lineas.extend(t for _, t in sorted(b["cierres"], key=lambda x: x[0]))
                    lineas.extend(b["abiertas"])
            if deals is None:
                lineas.append("    ⚠️ Cierres de MT5 no disponibles en este momento.")

        lineas.extend(avisos)
        return "\n".join(lineas)

    def _cmd_plan(self) -> str:
        bloques: list[str] = []
        esperando: list[str] = []
        for sym in self.s.simbolos:
            par = normalizar_par_telegram(sym)
            try:
                analisis = construir_analisis_grafico(self.s.data_dir, simbolo=sym, tf="M15")
                plan = analisis.get("plan_entrada") or {}
                dg = int(analisis.get("digitos", 2) or 2)
                tf_real = str(analisis.get("tf_real") or "M15")
                alerta = formatear_plan_entrada_telegram(plan, sym, tf=tf_real, digitos=dg)
                if alerta:
                    bloques.append(alerta)
                else:
                    accion = str(plan.get("accion") or "ESPERAR")
                    motivo = str(plan.get("motivo") or plan.get("cuando_entrar") or "Sin setup claro")
                    esperando.append(f"• {par}: {accion} — {motivo[:90]}")
            except Exception as e:
                esperando.append(f"• {par}: error al calcular plan ({str(e)[:60]})")

        partes = ["🎯 Planes de Entrada SMC (M15):"]
        if bloques:
            partes.append("\n\n".join(bloques))
        if esperando:
            partes.append("En espera:\n" + "\n".join(esperando))
        if not bloques and not esperando:
            partes.append("Sin símbolos activos configurados.")
        return "\n\n".join(partes)

    def _cmd_grafico(self) -> str:
        mt = self.get_mt()
        lineas = [
            "📈 Gráfico y Mini App MESA",
            f"• Gráfico local: http://127.0.0.1:{self.s.panel_port}/grafico",
            f"• Panel agentes: http://127.0.0.1:{self.s.panel_port}/",
            f"• Mini App local: http://127.0.0.1:{self.s.miniapp_port}/app",
        ]
        if mt is not None:
            lineas.append("Precios actuales:")
            for sym in self.s.simbolos:
                par = normalizar_par_telegram(sym)
                try:
                    with _MT5_LOCK:
                        m = mt.para(sym)
                        t = m.tick()
                        sp = m.spread_usd()
                    lineas.append(f"  • {par}: Bid {t.bid:,.2f} / Ask {t.ask:,.2f} (spread {sp:g})")
                except Exception:
                    lineas.append(f"  • {par}: sin tick en vivo")
        return "\n".join(lineas)

    def _cmd_winner(self) -> tuple[str, dict[str, Any] | None]:
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado.", teclado_principal()
        try:
            with _MT5_LOCK:
                ps = mt.posiciones_cuenta()
        except Exception as e:
            return f"⚠️ Error leyendo posiciones: {str(e)[:180]}", teclado_principal()

        ganadoras = [p for p in ps if float(getattr(p, "profit", 0.0) or 0.0) > 0]
        if not ganadoras:
            return "🏆 Winner: no hay posiciones en positivo en este momento.", teclado_principal()

        propias = [p for p in ganadoras if getattr(p, "magic", None) == self.s.magic]
        lineas = [f"🏆 Posiciones en positivo ({len(ganadoras)}):"]
        for p in ganadoras:
            par = normalizar_par_telegram(getattr(p, "symbol", ""))
            lado = "COMPRA" if int(getattr(p, "type", 0)) == 0 else "VENTA"
            tag = "MESA" if getattr(p, "magic", None) == self.s.magic else f"magic {getattr(p, 'magic', 0)}"
            lineas.append(
                f"  🟢 #{p.ticket} {par} {lado} [{tag}] · PnL {float(p.profit):+.2f} USD · SL {float(p.sl):,.2f}"
            )

        if not propias:
            lineas.append("Ninguna ganadora pertenece al magic de MESA (no se modifican otros EAs).")
            return "\n".join(lineas), teclado_principal()

        token = self._crear_pendiente({"tipo": "winner_protect", "tickets": [int(p.ticket) for p in propias]})
        kb = {
            "inline_keyboard": [[
                {"text": f"🏆 Proteger {len(propias)} ganadora(s)", "callback_data": f"win_confirm:{token}"},
                {"text": "❌ Cancelar", "callback_data": f"cancel:{token}"},
            ]]
        }
        return "\n".join(lineas), kb

    def _cmd_be_todo(self) -> tuple[str, dict[str, Any] | None]:
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado.", teclado_principal()
        try:
            with _MT5_LOCK:
                propias = mt.posiciones_propias_todas()
        except Exception as e:
            return f"⚠️ Error leyendo posiciones propias: {str(e)[:180]}", teclado_principal()

        elegibles = [p for p in propias if _es_posicion_elegible_be(p)]
        if not elegibles:
            return "🛡️ BE todo: no hay posiciones propias en ganancia pendientes de mover a Break-Even.", teclado_principal()

        lineas = [f"🛡️ Posiciones elegibles para Break-Even ({len(elegibles)}):"]
        for p in elegibles:
            par = normalizar_par_telegram(getattr(p, "symbol", ""))
            lineas.append(
                f"  • #{p.ticket} {par} · Entry {p.price_open:,.2f} (SL actual {p.sl:,.2f}) · PnL {float(p.profit):+.2f} USD"
            )
        token = self._crear_pendiente({"tipo": "be_todo", "tickets": [int(p.ticket) for p in elegibles]})
        kb = {
            "inline_keyboard": [[
                {"text": "✅ Confirmar BE todo", "callback_data": f"be_all_confirm:{token}"},
                {"text": "❌ Cancelar", "callback_data": f"cancel:{token}"},
            ]]
        }
        return "\n".join(lineas), kb

    def _cmd_robot_toggle(self) -> str:
        nuevo_pausado = not bool(self.est.get("pausado", False))
        self.est["pausado"] = nuevo_pausado
        if nuevo_pausado:
            return "⏸️ Robot PAUSADO — la Mesa NO abrirá nuevas operaciones automáticas (sigue vigilando y enviando señales)."
        return "▶️ Robot ACTIVO — la Mesa operará automáticamente según sus reglas y filtros."

    def _cmd_cerrar_todo_pedir(self) -> tuple[str, dict[str, Any] | None]:
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado.", teclado_principal()
        try:
            with _MT5_LOCK:
                propias = mt.posiciones_propias_todas()
        except Exception as e:
            return f"⚠️ Error leyendo posiciones propias: {str(e)[:180]}", teclado_principal()
        if not propias:
            return f"No hay posiciones propias (magic {self.s.magic}) abiertas.", teclado_principal()
        token = self._crear_pendiente({"tipo": "cerrar_todo"})
        kb = {
            "inline_keyboard": [[
                {"text": f"✅ Confirmar cerrar {len(propias)} posición(es)", "callback_data": f"close_all_confirm:{token}"},
                {"text": "❌ Cancelar", "callback_data": f"cancel:{token}"},
            ]]
        }
        return f"⚠️ ¿Confirmas cerrar TODAS las posiciones propias de MESA ({len(propias)})?", kb

    def _cmd_elegir_simbolo(self, lado: int) -> tuple[str, dict[str, Any]]:
        dir_txt = "COMPRA 🟢" if lado > 0 else "VENTA 🔴"
        dir_code = "BUY" if lado > 0 else "SELL"
        simbolos = list(self.s.simbolos) if getattr(self.s, "simbolos", None) else ["BTCUSD", "ETHUSD", "GOLD", "US100Cash"]
        botones: list[list[dict[str, str]]] = []
        fila: list[dict[str, str]] = []
        for sym in simbolos:
            etiqueta = normalizar_par_telegram(sym)
            fila.append({"text": etiqueta, "callback_data": f"ord_prev:{dir_code}:{sym}"})
            if len(fila) == 2:
                botones.append(fila)
                fila = []
        if fila:
            botones.append(fila)
        botones.append([{"text": "❌ Cancelar", "callback_data": "cancel:none"}])
        return f"Selecciona el par para {dir_txt} (verás el preview con SL/TP/lotes antes de confirmar):", {"inline_keyboard": botones}

    # ------------------------------------------------------------ callbacks inline
    def manejar_callback(self, data: str) -> tuple[str, dict[str, Any] | None]:
        if not data:
            return "", None
        partes = data.split(":")
        accion = partes[0]

        if accion == "cancel":
            if len(partes) > 1 and partes[1] != "none":
                self._consumir_pendiente(partes[1])
            return "❌ Acción cancelada.", teclado_principal()

        if accion == "ord_prev" and len(partes) >= 3:
            dir_code = partes[1].upper()
            sym = _resolver_simbolo(partes[2], self.s.simbolos)
            lado = 1 if dir_code == "BUY" else -1
            return self._preview_orden(sym, lado)

        if accion == "ord_exec" and len(partes) >= 2:
            return self._ejecutar_orden(partes[1]), teclado_principal()

        if accion == "be_all_confirm" and len(partes) >= 2:
            return self._ejecutar_be_todo(partes[1]), teclado_principal()

        if accion == "win_confirm" and len(partes) >= 2:
            return self._ejecutar_winner_protect(partes[1]), teclado_principal()

        if accion == "be_ask" and len(partes) >= 2:
            return self._pedir_be_ticket(partes[1])

        if accion == "be_exec" and len(partes) >= 2:
            return self._ejecutar_be_ticket(partes[1]), teclado_principal()

        if accion == "close_ask" and len(partes) >= 2:
            return self._pedir_cierre_ticket(partes[1])

        if accion == "close_exec" and len(partes) >= 2:
            return self._ejecutar_cierre_ticket(partes[1]), teclado_principal()

        if accion == "close_all_confirm" and len(partes) >= 2:
            return self._ejecutar_cerrar_todo(partes[1]), teclado_principal()

        return "⚠️ Botón no reconocido o expirado.", teclado_principal()

    def _preview_orden(self, sym: str, lado: int) -> tuple[str, dict[str, Any] | None]:
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado.", teclado_principal()

        par = normalizar_par_telegram(sym)
        dir_txt = "COMPRA" if lado > 0 else "VENTA"

        try:
            with _MT5_LOCK:
                pos_cuenta = mt.posiciones_cuenta()
                ok_conf, motivo_conf = risk.verificar_conflicto_cuenta(
                    sym,
                    lado,
                    pos_cuenta,
                    max_posiciones_por_grupo=getattr(self.s, "max_posiciones_por_grupo", 2),
                    bloquear_apilamiento_cuenta=getattr(self.s, "bloquear_apilamiento_cuenta", True),
                    magic_propio=self.s.magic,
                )
                if not ok_conf:
                    return f"🚫 Orden bloqueada en {par} ({dir_txt}): {motivo_conf}", teclado_principal()

                m = mt.para(sym)
                cuenta = m.cuenta()
                info = m.info()
                tick = m.tick()
                spread = m.spread_usd()
                atr = 0.0
                for tf in ("H1", "M15"):
                    try:
                        df = m.velas(tf, 30)
                        atr = _atr_simple(df, 14)
                        if atr > 0:
                            break
                    except Exception:
                        continue
        except Exception as e:
            return f"⚠️ No se pudo preparar preview para {par}: {str(e)[:180]}", teclado_principal()

        precio = float(tick.ask if lado > 0 else tick.bid)
        dig = int(getattr(info, "digits", 2) or 2)
        if atr <= 0:
            atr = precio * 0.005
        d_sl = max(2.0 * atr, 4.0 * max(spread, 0.0))
        d_tp = 2.5 * d_sl

        riesgo_pct = min(float(getattr(self.s, "riesgo_pct", 0.10) or 0.10), RIESGO_MANUAL_PCT_MAX)
        if riesgo_pct <= 0:
            riesgo_pct = RIESGO_MANUAL_PCT_MAX

        vol = risk.lotes(
            balance=float(cuenta.balance),
            riesgo_pct=riesgo_pct,
            dist_sl=d_sl,
            tick_value=float(info.trade_tick_value),
            tick_size=float(info.trade_tick_size),
            vol_min=float(info.volume_min),
            vol_step=float(info.volume_step),
            vol_max=float(info.volume_max),
        )
        if vol <= 0:
            return (
                f"🚫 {par} {dir_txt}: el lote mínimo ({info.volume_min}) excede el riesgo de {riesgo_pct:.2f}% "
                f"con SL a {d_sl:,.{dig}f}.",
                teclado_principal(),
            )

        sl = round(precio - lado * d_sl, dig)
        tp = round(precio + lado * d_tp, dig)
        riesgo_usd = float(cuenta.balance) * riesgo_pct / 100.0

        token = self._crear_pendiente({
            "tipo": "orden",
            "simbolo": sym,
            "lado": lado,
            "volumen": vol,
            "d_sl": d_sl,
            "d_tp": d_tp,
            "digitos": dig,
        })
        txt = (
            f"📋 Preview {dir_txt} — {par}\n"
            f"Entrada estimada: {precio:,.{dig}f}\n"
            f"SL: {sl:,.{dig}f} (dist {d_sl:,.{dig}f})\n"
            f"TP: {tp:,.{dig}f} (R:R 2.5)\n"
            f"Lotes: {vol:g} · Riesgo ~USD {riesgo_usd:,.2f} ({riesgo_pct:.2f}%)\n"
            f"Spread: {spread:g}\n"
            f"¿Confirmas ejecutar esta orden a mercado?"
        )
        kb = {
            "inline_keyboard": [[
                {"text": f"✅ Confirmar {dir_txt} {par}", "callback_data": f"ord_exec:{token}"},
                {"text": "❌ Cancelar", "callback_data": f"cancel:{token}"},
            ]]
        }
        return txt, kb

    def _ejecutar_orden(self, token: str) -> str:
        pend = self._consumir_pendiente(token)
        if not pend or pend.get("tipo") != "orden":
            return "⏳ Confirmación expirada o ya usada. Vuelve a pulsar Comprar/Vender."
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado."

        sym = str(pend["simbolo"])
        lado = int(pend["lado"])
        vol = float(pend["volumen"])
        d_sl = float(pend["d_sl"])
        d_tp = float(pend["d_tp"])
        dig = int(pend.get("digitos", 2))
        par = normalizar_par_telegram(sym)
        dir_txt = "COMPRA" if lado > 0 else "VENTA"

        try:
            with _MT5_LOCK:
                ok_conf, motivo_conf = risk.verificar_conflicto_cuenta(
                    sym,
                    lado,
                    mt.posiciones_cuenta(),
                    max_posiciones_por_grupo=getattr(self.s, "max_posiciones_por_grupo", 2),
                    bloquear_apilamiento_cuenta=getattr(self.s, "bloquear_apilamiento_cuenta", True),
                    magic_propio=self.s.magic,
                )
                if not ok_conf:
                    return f"🚫 Orden bloqueada al confirmar ({par} {dir_txt}): {motivo_conf}"
                r = mt.para(sym).abrir(lado, vol, d_sl, d_tp, comentario="mesa_tg_manual")
        except Exception as e:
            return f"❌ Error ejecutando {dir_txt} {par}: {str(e)[:200]}"

        return (
            f"✅ {dir_txt} ejecutada en {par}\n"
            f"Ticket: #{r['ticket']} · Lotes: {r['volumen']:g}\n"
            f"Precio: {r['precio']:,.{dig}f} · SL: {r['sl']:,.{dig}f} · TP: {r['tp']:,.{dig}f}"
        )

    def _ejecutar_be_todo(self, token: str) -> str:
        pend = self._consumir_pendiente(token)
        if not pend or pend.get("tipo") != "be_todo":
            return "⏳ Confirmación de BE todo expirada o ya usada."
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado."

        lineas = ["🛡️ Resultado BE todo:"]
        hechas = 0
        try:
            with _MT5_LOCK:
                propias = mt.posiciones_propias_todas()
                for p in propias:
                    if not _es_posicion_elegible_be(p):
                        continue
                    par = normalizar_par_telegram(getattr(p, "symbol", ""))
                    try:
                        ok = mt.modificar_sl(p, float(p.price_open))
                        if ok:
                            hechas += 1
                            lineas.append(f"  ✅ #{p.ticket} {par} → SL en BE ({p.price_open:,.2f})")
                        else:
                            lineas.append(f"  ℹ️ #{p.ticket} {par}: SL sin cambios")
                    except Exception as e:
                        lineas.append(f"  ❌ #{p.ticket} {par}: {str(e)[:120]}")
        except Exception as e:
            return f"❌ Error en BE todo: {str(e)[:180]}"

        if hechas == 0 and len(lineas) == 1:
            return "ℹ️ Ya no había posiciones elegibles para Break-Even."
        return "\n".join(lineas)

    def _ejecutar_winner_protect(self, token: str) -> str:
        pend = self._consumir_pendiente(token)
        if not pend or pend.get("tipo") != "winner_protect":
            return "⏳ Confirmación de Winner expirada o ya usada."
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado."

        lineas = ["🏆 Protección de ganadoras:"]
        hechas = 0
        try:
            with _MT5_LOCK:
                propias = [p for p in mt.posiciones_propias_todas() if float(getattr(p, "profit", 0.0) or 0.0) > 0]
                for p in propias:
                    par = normalizar_par_telegram(getattr(p, "symbol", ""))
                    try:
                        m = mt.para(p.symbol)
                        t = m.tick()
                        info = m.info()
                        dg = int(getattr(info, "digits", 2) or 2)
                        px = float(t.bid if int(getattr(p, "type", 0)) == 0 else t.ask)
                        nuevo_sl = _calcular_sl_proteccion(p, precio_actual=px, digitos=dg)
                        ok = mt.modificar_sl(p, nuevo_sl)
                        if ok:
                            hechas += 1
                            lineas.append(f"  ✅ #{p.ticket} {par} → SL protegido en {nuevo_sl:,.{dg}f}")
                        else:
                            lineas.append(f"  ℹ️ #{p.ticket} {par}: SL ya protegido")
                    except Exception as e:
                        lineas.append(f"  ❌ #{p.ticket} {par}: {str(e)[:120]}")
        except Exception as e:
            return f"❌ Error protegiendo ganadoras: {str(e)[:180]}"

        if hechas == 0 and len(lineas) == 1:
            return "ℹ️ Ya no había posiciones propias en ganancia para proteger."
        return "\n".join(lineas)

    def _pedir_be_ticket(self, ticket_str: str) -> tuple[str, dict[str, Any] | None]:
        token = self._crear_pendiente({"tipo": "be_ticket", "ticket": int(ticket_str)})
        kb = {
            "inline_keyboard": [[
                {"text": f"✅ Confirmar BE #{ticket_str}", "callback_data": f"be_exec:{token}"},
                {"text": "❌ Cancelar", "callback_data": f"cancel:{token}"},
            ]]
        }
        return f"🛡️ ¿Confirmas mover el SL de #{ticket_str} a Break-Even?", kb

    def _ejecutar_be_ticket(self, token: str) -> str:
        pend = self._consumir_pendiente(token)
        if not pend or pend.get("tipo") != "be_ticket":
            return "⏳ Confirmación expirada o ya usada."
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado."
        ticket = int(pend["ticket"])
        try:
            with _MT5_LOCK:
                p = next((x for x in mt.posiciones_propias_todas() if int(x.ticket) == ticket), None)
                if p is None:
                    return f"ℹ️ La posición propia #{ticket} ya no está abierta."
                ok = mt.modificar_sl(p, float(p.price_open))
                par = normalizar_par_telegram(p.symbol)
                return f"✅ #{ticket} {par} movida a BE ({p.price_open:,.2f})." if ok else f"ℹ️ #{ticket} {par} ya estaba en BE."
        except Exception as e:
            return f"❌ Error moviendo #{ticket} a BE: {str(e)[:180]}"

    def _pedir_cierre_ticket(self, ticket_str: str) -> tuple[str, dict[str, Any] | None]:
        token = self._crear_pendiente({"tipo": "close_ticket", "ticket": int(ticket_str)})
        kb = {
            "inline_keyboard": [[
                {"text": f"✅ Confirmar cierre #{ticket_str}", "callback_data": f"close_exec:{token}"},
                {"text": "❌ Cancelar", "callback_data": f"cancel:{token}"},
            ]]
        }
        return f"⚠️ ¿Confirmas CERRAR la posición #{ticket_str} a mercado?", kb

    def _ejecutar_cierre_ticket(self, token: str) -> str:
        pend = self._consumir_pendiente(token)
        if not pend or pend.get("tipo") != "close_ticket":
            return "⏳ Confirmación expirada o ya usada."
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado."
        ticket = int(pend["ticket"])
        try:
            with _MT5_LOCK:
                p = next((x for x in mt.posiciones_propias_todas() if int(x.ticket) == ticket), None)
                if p is None:
                    return f"ℹ️ La posición propia #{ticket} ya no está abierta."
                r = mt.cerrar(p)
                par = normalizar_par_telegram(r.get("symbol", p.symbol))
                return f"✅ Posición #{ticket} {par} cerrada @ {r['precio']:,.2f}."
        except Exception as e:
            return f"❌ Error cerrando #{ticket}: {str(e)[:180]}"

    def _ejecutar_cerrar_todo(self, token: str) -> str:
        pend = self._consumir_pendiente(token)
        if not pend or pend.get("tipo") != "cerrar_todo":
            return "⏳ Confirmación de cierre total expirada o ya usada."
        mt = self.get_mt()
        if mt is None:
            return "⚠️ MT5 no conectado."
        try:
            with _MT5_LOCK:
                res = mt.cerrar_todo()
        except Exception as e:
            return f"❌ Error cerrando posiciones: {str(e)[:180]}"
        if not res:
            return f"No hay posiciones propias (magic {self.s.magic}) abiertas."
        return "Cierre de posiciones propias:\n" + "\n".join(
            f"  #{r['ticket']} {normalizar_par_telegram(r.get('symbol', ''))}: "
            + (f"cerrada @ {r['precio']:,.2f}" if "precio" in r else f"ERROR {r['error']}")
            for r in res
        )


class ControlTelegramPoller:
    """Poller resiliente en hilo daemon para comandos y botones de Telegram.

    Nunca bloquea ni derriba el ciclo principal de la Mesa. Maneja HTTP 409 (conflicto de token)
    y caídas de red con backoff exponencial.
    """

    def __init__(
        self,
        control: ControlTelegram,
        *,
        poll_timeout: int = 20,
        sleep_fn: Callable[[float], None] = time.sleep,
    ):
        self.control = control
        self.poll_timeout = poll_timeout
        self._sleep = sleep_fn
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._backoff = 0.0

    def iniciar(self) -> threading.Thread | None:
        if not self.control.tg.activo:
            log.info("Poller de control Telegram no iniciado: Telegram sin configurar.")
            return None
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._stop.clear()
        self._thread = threading.Thread(target=self._bucle, name="telegram-control", daemon=True)
        self._thread.start()
        log.info("Poller interactivo de control Telegram iniciado.")
        return self._thread

    def detener(self) -> None:
        self._stop.set()

    def _preparar_webhook(self) -> None:
        try:
            self.control.tg._call("deleteWebhook", drop_pending_updates=False)
        except Exception as e:
            log.debug("deleteWebhook omitido/falló: %s", str(e)[:120])

    def _poll_una_vez(self) -> None:
        offset = int(self.control.est.get("tg_offset", 0) or 0)
        res = self.control.tg._call(
            "getUpdates",
            offset=offset,
            timeout=self.poll_timeout,
            allowed_updates=["message", "callback_query"],
        )
        self._backoff = 0.0
        nuevo = offset
        for u in res or []:
            uid = int(u.get("update_id", 0))
            if uid + 1 > nuevo:
                nuevo = uid + 1
            try:
                self.control.procesar_update(u)
            except Exception as e:
                log.exception("Error procesando update Telegram %s: %s", uid, e)
        if nuevo != offset:
            self.control.est["tg_offset"] = nuevo

    def _bucle(self) -> None:
        self._preparar_webhook()
        while not self._stop.is_set():
            try:
                self._poll_una_vez()
            except Exception as e:
                msg = str(e)
                self._backoff = BACKOFF_BASE_S if self._backoff <= 0 else min(self._backoff * 2.0, BACKOFF_MAX_S)
                if "409" in msg:
                    log.warning("Telegram getUpdates HTTP 409 (otro listener activo); reintento en %.0fs", self._backoff)
                else:
                    log.warning("Telegram poll error (%s); reintento en %.0fs", msg[:160], self._backoff)
                self._stop.wait(self._backoff)
