"""Ciclo horario (6 roles) + servicio continuo con comandos de Telegram."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import news, sentiment
from .boss import Decision, decidir
from .journal import Estado, registrar
from .mt5_client import MT5, MT5Error
from .risk import Contexto, Limites, lotes, puede_operar
from .strategy import VENTANA, Params, analizar
from .telegram import Telegram, formatear_senal

log = logging.getLogger("mesa.runner")
PARAMS = Params()      # variante E (ver README: ventaja NO demostrada)


def limites(s) -> Limites:
    return Limites(s.min_confianza, s.max_spread_usd, s.max_posiciones, s.max_ops_dia, s.stop_diario_pct)


def en_horario(s, ahora: datetime) -> bool:
    loc = ahora.astimezone(ZoneInfo(s.tz_local))
    return s.hora_inicio <= loc.hour <= s.hora_fin


VENTANA_REINTENTO_MIN = 15    # si el ciclo falla, se reintenta hasta el minuto 15 de esa hora


def toca_ciclo(s, ahora: datetime, ultimo: str) -> tuple[bool, str]:
    """¿Corresponde ejecutar el ciclo de esta hora? Devuelve (sí/no, clave de la hora)."""
    loc = ahora.astimezone(ZoneInfo(s.tz_local))
    clave = loc.strftime("%Y-%m-%d %H")
    if ultimo == clave or not en_horario(s, ahora):
        return False, clave
    if loc.minute == 0 and loc.second < 20:       # dar tiempo a que cierre la vela H1
        return False, clave
    return loc.minute < VENTANA_REINTENTO_MIN, clave


def ciclo(s, mt: MT5, tg: Telegram, est: Estado, ahora: datetime | None = None) -> dict:
    ahora = ahora or datetime.now(timezone.utc)
    loc = ahora.astimezone(ZoneInfo(s.tz_local))
    fila = {"ts_utc": ahora.isoformat(timespec="seconds"), "ts_local": loc.isoformat(timespec="seconds"), "modo": s.modo}

    # Roles 1, 4, 5 (deterministas)
    h1, h4, d1 = mt.velas("H1", VENTANA["H1"]), mt.velas("H4", VENTANA["H4"]), mt.velas("D1", VENTANA["D1"])
    spread = mt.spread_usd()
    prop = analizar(h1, h4, d1, spread, PARAMS, s.max_spread_usd, s.min_rr)
    # Roles 2 y 3 (datos públicos + LLM opcional). Si fallan, el ciclo sigue.
    try:
        inf_n = news.analizar(s, ahora)
    except Exception as e:
        log.warning("Noticias falló: %s", e)
        inf_n = news.InformeNoticias(resumen="noticias no disponibles")
    try:
        inf_s = sentiment.analizar(s)
    except Exception as e:
        log.warning("Sentimiento falló: %s", e)
        inf_s = sentiment.InformeSentimiento(resumen="sentimiento no disponible")
    # Rol 6
    dec: Decision = decidir(prop, inf_n, inf_s, spread, s)

    r = prop.radar
    demo = mt.es_demo()
    fila.update({
        "cuenta_demo": demo, "precio": round(r.precio, 2), "spread_usd": round(spread, 2),
        "atr_h1": round(r.atr, 2), "atr_h4": round(r.atr_h4, 2), "tend_h1": r.tend_h1, "tend_h4": r.tend_h4,
        "tend_d1": r.tend_d1, "ema_h4": r.ema_h4, "cruce_h4": r.cruce_h4, "accion": dec.accion,
        "entrada": round(dec.entrada, 2), "sl": round(dec.sl, 2), "tp": round(dec.tp, 2), "rr": dec.rr,
        "confianza": dec.confianza, "confianza_det": dec.confianza_det, "llm": dec.llm,
        "vetos": " | ".join(dec.vetos), "noticias_alto_impacto": inf_n.alto_impacto,
        "fng": inf_s.fng, "funding": inf_s.funding, "motivo": dec.motivo, "ejecutada": False,
    })

    if dec.accion in ("COMPRA", "VENTA"):
        lado = 1 if dec.accion == "COMPRA" else -1
        info, cuenta = mt.info(), mt.cuenta()
        d_sl, d_tp = abs(dec.entrada - dec.sl), abs(dec.tp - dec.entrada)
        vol = lotes(cuenta.balance, s.riesgo_pct, d_sl, info.trade_tick_value, info.trade_tick_size,
                    info.volume_min, info.volume_step, info.volume_max)
        riesgo_usd = vol * d_sl / info.trade_tick_size * info.trade_tick_value
        dia = mt.resumen_dia(loc.date())
        ctx = Contexto(modo=s.modo, cuenta_demo=demo, pausado=bool(est["pausado"]), confianza=dec.confianza,
                       spread_usd=spread, posiciones_propias=len(mt.posiciones_propias()), ops_hoy=dia["ops_hoy"],
                       pnl_hoy=dia["pnl_hoy"], balance_inicio_dia=dia["balance_inicio_dia"],
                       tiene_sl_tp=d_sl > 0 and d_tp > 0)
        ok, motivo = puede_operar(ctx, limites(s))
        if ok and vol <= 0:
            ok, motivo = False, "el lote mínimo excede el riesgo permitido"
        ejecucion = f"NO ejecutada ({motivo})"
        if ok:
            try:
                res = mt.abrir(lado, vol, d_sl, d_tp)
                fila.update(ticket=res["ticket"], ejecutada=True)
                ejecucion = f"ORDEN ABIERTA ticket {res['ticket']} @ {res['precio']:,.2f} SL {res['sl']:,.2f} TP {res['tp']:,.2f}"
            except MT5Error as e:
                motivo, ejecucion = str(e), f"ERROR al abrir: {e}"
        fila.update(volumen=vol, riesgo_usd=round(riesgo_usd, 2), motivo_ejecucion=motivo)
        msg_id = tg.enviar(formatear_senal(dec, s.symbol, riesgo_usd, vol, s.modo, ejecucion, inf_n.resumen, inf_s.resumen))
        fila["motivo_ejecucion"] = f"{motivo}; telegram={'ok' if msg_id else 'fallo'}"
    else:
        fila["motivo_ejecucion"] = "ESPERAR"

    registrar(s.data_dir / "decisiones.csv", fila)
    log.info("Ciclo %s: %s conf=%s (det %s) spread=%.0f vetos=%s | %s", loc.strftime("%Y-%m-%d %H:%M"), dec.accion,
             dec.confianza, dec.confianza_det, spread, dec.vetos, fila["motivo_ejecucion"])
    return fila


# --------------------------------------------------------------- comandos
def procesar_comando(cmd: str, s, mt: MT5 | None, est: Estado) -> str:
    if cmd == "/pausa":
        est["pausado"] = True
        return "⏸️ Mesa BTC en pausa: sigue analizando y enviando señales, pero NO abre órdenes."
    if cmd == "/reanudar":
        est["pausado"] = False
        return "▶️ Mesa BTC reanudada."
    if cmd == "/cerrar_todo":
        if mt is None:
            return "MT5 no conectado."
        res = mt.cerrar_todo()
        if not res:
            return "No hay posiciones propias (magic %d) abiertas." % s.magic
        return "Cierre de posiciones propias:\n" + "\n".join(
            f"#{r['ticket']}: " + (f"cerrada @ {r['precio']:,.2f}" if "precio" in r else f"ERROR {r['error']}") for r in res)
    if cmd == "/estado":
        lineas = [f"🏦 Mesa BTC — MODO {s.modo}{' (PAUSADA)' if est['pausado'] else ''}"]
        if mt is not None:
            try:
                a = mt.cuenta()
                loc = datetime.now(ZoneInfo(s.tz_local))
                dia = mt.resumen_dia(loc.date())
                ps = mt.posiciones_propias()
                lineas += [
                    f"Cuenta {a.login} {'DEMO' if mt.es_demo() else 'REAL'} | balance {a.balance:,.2f} | equity {a.equity:,.2f}",
                    f"Spread {mt.spread_usd():.0f} USD | ops hoy {dia['ops_hoy']}/{s.max_ops_dia} | PnL hoy {dia['pnl_hoy']:+.2f}",
                    f"Posiciones propias: {len(ps)}",
                ] + [f"  #{p.ticket} {'BUY' if p.type == 0 else 'SELL'} {p.volume} @ {p.price_open:,.2f} SL {p.sl:,.2f} TP {p.tp:,.2f} PnL {p.profit:+.2f}" for p in ps]
            except Exception as e:
                lineas.append(f"MT5 error: {e}")
        lineas.append(f"Último ciclo: {est['ultimo_ciclo'] or '—'} (horario {s.hora_inicio}:00–{s.hora_fin}:00 El Salvador)")
        return "\n".join(lineas)
    return "Comandos: /estado /pausa /reanudar /cerrar_todo"


# --------------------------------------------------------------- servicio
class Alertas:
    """Evita alarmas por cortes breves: solo avisa si el error dura más de `gracia` s (y máx. 1 vez por `pausa` s).
    Si hubo aviso, al recuperarse manda un mensaje de recuperación."""

    def __init__(self, gracia: float = 600, pausa: float = 3600):
        self.gracia, self.pausa = gracia, pausa
        self.desde: float | None = None
        self.avisado = False
        self.ultimo_aviso = -1e18

    def error(self, msg: str, ahora: float) -> str | None:
        if self.desde is None:
            self.desde = ahora
        if ahora - self.desde >= self.gracia and ahora - self.ultimo_aviso >= self.pausa:
            self.ultimo_aviso, self.avisado = ahora, True
            return f"⚠️ Mesa BTC: error desde hace {int((ahora - self.desde) // 60)} min: {msg[:300]}"
        return None

    def ok(self, ahora: float) -> str | None:
        if self.desde is None:
            return None
        msg = f"✅ Mesa BTC recuperada tras {int((ahora - self.desde) // 60)} min." if self.avisado else None
        self.desde, self.avisado = None, False
        return msg


def servicio(s) -> None:
    est = Estado(s.data_dir / "state.json")
    tg = Telegram(s.tg_token, s.tg_chat_id)
    mt: MT5 | None = None
    alertas = Alertas()
    intentado = ""          # hora cuyo ciclo falló al menos una vez
    omitido_avisado = ""
    tg.enviar(f"🏦 Mesa BTC iniciada. MODO={s.modo}. Ciclos cada hora {s.hora_inicio}:00–{s.hora_fin}:00 (El Salvador)."
              + ("" if s.tg_comandos else " Comandos de Telegram desactivados (TELEGRAM_COMANDOS=0)."))
    while True:
        toca, clave = False, ""
        try:
            ahora = datetime.now(timezone.utc)
            toca, clave = toca_ciclo(s, ahora, est["ultimo_ciclo"])
            if not toca and intentado == clave and est["ultimo_ciclo"] != clave and omitido_avisado != clave:
                omitido_avisado = clave           # pasó la ventana de reintento sin éxito
                tg.enviar(f"⚠️ Mesa BTC: ciclo de las {clave[-2:]}:00 omitido (MT5 no respondió en 15 min).")
            if mt is None or (toca and not mt.viva()):
                log.info("Conectando con MT5...")
                mt = MT5(s)
                mt.conectar()
            if toca:
                ciclo(s, mt, tg, est, ahora)
                est["ultimo_ciclo"] = clave      # solo se marca si el ciclo terminó bien
            if s.tg_comandos and tg.activo:
                cmds, off = tg.leer_comandos(est["tg_offset"])
                if off != est["tg_offset"]:
                    est["tg_offset"] = off
                for c in cmds:
                    tg.enviar(procesar_comando(c, s, mt, est))
            aviso = alertas.ok(time.time())
            if aviso:
                tg.enviar(aviso)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            log.exception("Error en servicio: %s", e)
            if toca:
                intentado = clave
            if isinstance(e, MT5Error):
                mt = None          # reconectar en la próxima vuelta; el ciclo se reintenta hasta el minuto 15
                time.sleep(25)
            aviso = alertas.error(str(e), time.time())
            if aviso:
                tg.enviar(aviso)
        time.sleep(5)
