"""Ciclo horario (6 roles) + servicio continuo con comandos de Telegram."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import news, sentiment
from .bitacora import Bitacora, escribir_json, recortar_eventos
from .boss import Decision, decidir
from .journal import Estado, registrar
from .mt5_client import MT5, MT5Error
from .risk import Contexto, Limites, lotes, puede_operar
from .strategy import VENTANA, Params, esceptico, graficos, proponer, radar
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


def _tend(t: int) -> str:
    return {1: "alcista ▲", -1: "bajista ▼", 0: "lateral ◆"}[t]


def ciclo(s, mt: MT5, tg: Telegram, est: Estado, ahora: datetime | None = None, simulacro: bool = False,
          pausa_visual: float = 0.0) -> dict:
    """Un ciclo de los 6 agentes. `simulacro=True`: analiza igual pero NUNCA abre órdenes ni envía Telegram."""
    ahora = ahora or datetime.now(timezone.utc)
    loc = ahora.astimezone(ZoneInfo(s.tz_local))
    fila = {"ts_utc": ahora.isoformat(timespec="seconds"), "ts_local": loc.isoformat(timespec="seconds"),
            "modo": s.modo + ("/simulacro" if simulacro else "")}
    bit = Bitacora(s.data_dir, simulacro=simulacro, pausa_visual=pausa_visual)
    try:
        # 1 Radar
        with bit.rol("radar") as b:
            h1, h4, d1 = mt.velas("H1", VENTANA["H1"]), mt.velas("H4", VENTANA["H4"]), mt.velas("D1", VENTANA["D1"])
            spread = mt.spread_usd()
            r = radar(h1, h4, d1, PARAMS)
            b["resumen"] = f"BTC {r.precio:,.0f} · H4 {_tend(r.tend_h4)}"
            b["lineas"] = [f"Precio {r.precio:,.2f} | spread {spread:.0f} USD",
                           f"ATR H1 {r.atr:,.0f} | ATR H4 {r.atr_h4:,.0f}",
                           f"Tendencia H1 {_tend(r.tend_h1)} · H4 {_tend(r.tend_h4)} · D1 {_tend(r.tend_d1)}",
                           f"EMA20/80 H4: {'rápida arriba' if r.ema_h4 > 0 else 'rápida abajo'}"
                           + (f" · ¡CRUCE {'alcista' if r.cruce_h4 > 0 else 'bajista'}!" if r.cruce_h4 else " · sin cruce")]
            b["datos"] = {"precio": round(r.precio, 2), "spread": round(spread, 2), "atr_h1": round(r.atr, 2),
                          "atr_h4": round(r.atr_h4, 2), "tend_h1": r.tend_h1, "tend_h4": r.tend_h4,
                          "tend_d1": r.tend_d1, "ema_h4": r.ema_h4, "cruce_h4": r.cruce_h4,
                          "ext_atr": round(r.ext_atr, 2)}
            if r.cruce_h4:
                b["estado_final"] = "alerta"
        # 2 Noticias
        with bit.rol("noticias") as b:
            try:
                inf_n = news.analizar(s, ahora)
            except Exception as e:
                log.warning("Noticias falló: %s", e)
                inf_n = news.InformeNoticias(resumen="noticias no disponibles")
            ult = inf_n.recientes[0] if inf_n.recientes else None
            hace = f"último hace {(ahora - ult.fecha).total_seconds() / 3600:.0f} h" if ult else "sin titulares"
            if inf_n.alto_impacto:
                b["resumen"] = "⚠ ALTO IMPACTO: " + inf_n.motivo_impacto[:90]
            elif inf_n.titulares:
                b["resumen"] = f"{len(inf_n.titulares)} titulares en 6h, nada de alto impacto"
            else:
                b["resumen"] = f"Mercado tranquilo: 0 titulares en 6h ({hace})"
            fuente = inf_n.titulares or inf_n.recientes
            b["lineas"] = [f"hace {(ahora - t.fecha).total_seconds() / 3600:.0f} h · [{t.fuente}] {t.titulo[:100]}"
                           for t in fuente[:6]] or ["sin titulares"]
            b["lineas"].append(f"Clasificación: {inf_n.fuente_clasificacion}")
            b["datos"] = {"titulares_6h": len(inf_n.titulares), "alto_impacto": inf_n.alto_impacto,
                          "motivo_impacto": inf_n.motivo_impacto, "sesgo": inf_n.sesgo,
                          "clasificacion": inf_n.fuente_clasificacion, "disponible": bool(inf_n.titulares or inf_n.recientes),
                          "ultimo": ({"titulo": ult.titulo, "fuente": ult.fuente, "fecha": ult.fecha.isoformat()}
                                     if ult else None)}
            if inf_n.alto_impacto:
                b["estado_final"] = "alerta"
        # 3 Sentimiento
        with bit.rol("sentimiento") as b:
            try:
                inf_s = sentiment.analizar(s)
            except Exception as e:
                log.warning("Sentimiento falló: %s", e)
                inf_s = sentiment.InformeSentimiento(resumen="sentimiento no disponible")
            b["resumen"] = inf_s.resumen
            b["lineas"] = [f"Fear & Greed: {inf_s.fng if inf_s.fng is not None else '—'} {inf_s.fng_texto}",
                           f"Funding BTCUSDT: {inf_s.funding*100:.4f}% ({inf_s.funding_fuente})" if inf_s.funding is not None
                           else "Funding: sin datos"]
            b["datos"] = {"fng": inf_s.fng, "fng_texto": inf_s.fng_texto, "funding": inf_s.funding,
                          "funding_fuente": inf_s.funding_fuente,
                          "extremo": inf_s.fng is not None and (inf_s.fng <= 20 or inf_s.fng >= 80)}
            if inf_s.fng is not None and (inf_s.fng <= 20 or inf_s.fng >= 80):
                b["estado_final"] = "alerta"
                b["lineas"].append("Sentimiento extremo: penaliza operar con la multitud")
        # 4 Gráficos
        with bit.rol("graficos") as b:
            g = graficos(h1, PARAMS)
            b["resumen"] = {1: "ruptura alcista", -1: "ruptura bajista", 0: "dentro del canal"}[g.ruptura] + \
                f" · estructura {_tend(g.estructura)}"
            b["lineas"] = [f"Donchian{PARAMS.donchian_n}: {g.dc_bajo:,.0f} – {g.dc_alto:,.0f}",
                           f"Bollinger: {g.bb_inf:,.0f} – {g.bb_sup:,.0f}" + (" (expansión)" if g.bb_expansion else ""),
                           f"Soporte {g.soporte:,.0f} | Resistencia {g.resistencia:,.0f}"]
            b["datos"] = {"donchian_n": PARAMS.donchian_n, "dc_alto": round(g.dc_alto, 2), "dc_bajo": round(g.dc_bajo, 2),
                          "ruptura": g.ruptura, "bb_sup": round(g.bb_sup, 2), "bb_inf": round(g.bb_inf, 2),
                          "bb_expansion": g.bb_expansion, "estructura": g.estructura,
                          "soporte": round(g.soporte, 2), "resistencia": round(g.resistencia, 2)}
        # 5 Escéptico
        with bit.rol("esceptico") as b:
            prop = proponer(r, g, PARAMS)
            hubo = prop.accion != "ESPERAR"
            prop = esceptico(prop, spread, s.max_spread_usd, s.min_rr, noticia_alto_impacto=inf_n.alto_impacto)
            chequeos = [f"{'✔' if spread <= s.max_spread_usd else '✘'} spread {spread:.0f} ≤ {s.max_spread_usd:.0f}",
                        f"{'✘' if inf_n.alto_impacto else '✔'} sin noticia de alto impacto"]
            if hubo:
                chequeos += [f"{'✘' if any('tendencia' in v for v in prop.vetos) else '✔'} a favor de tendencia H4/D1",
                             f"{'✘' if any('R:R' in v for v in prop.vetos) else '✔'} R:R efectivo {prop.rr} ≥ {s.min_rr}"]
                b["resumen"] = ("VETO: " + "; ".join(prop.vetos)) if prop.vetos else f"Propuesta aceptada (conf {prop.confianza})"
                b["estado_final"] = "veto" if prop.vetos else "listo"
            else:
                b["resumen"] = "Nada que objetar: no hay propuesta (sin gatillo)"
            b["lineas"] = chequeos + [m for m in prop.motivos[:4]]
            filtros = [{"nombre": "Gatillo (cruce EMA20/80 H4)", "ok": hubo},
                       {"nombre": f"Spread ≤ {s.max_spread_usd:.0f} USD", "ok": spread <= s.max_spread_usd},
                       {"nombre": "Sin noticia de alto impacto", "ok": not inf_n.alto_impacto}]
            if hubo:
                filtros += [{"nombre": "A favor de tendencia H4/D1", "ok": not any("tendencia" in v for v in prop.vetos)},
                            {"nombre": f"R:R efectivo ≥ {s.min_rr}", "ok": not any("R:R" in v for v in prop.vetos)}]
            b["datos"] = {"hubo_propuesta": hubo, "propuesta": prop.accion, "vetos": list(prop.vetos),
                          "motivos": list(prop.motivos), "filtros": filtros}
        # 6 Jefe (+ filtros duros y ejecución)
        with bit.rol("jefe") as b:
            dec: Decision = decidir(prop, inf_n, inf_s, spread, s)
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
            ejecucion = "—"
            if dec.accion in ("COMPRA", "VENTA"):
                lado = 1 if dec.accion == "COMPRA" else -1
                info, cuenta = mt.info(), mt.cuenta()
                d_sl, d_tp = abs(dec.entrada - dec.sl), abs(dec.tp - dec.entrada)
                vol = lotes(cuenta.balance, s.riesgo_pct, d_sl, info.trade_tick_value, info.trade_tick_size,
                            info.volume_min, info.volume_step, info.volume_max)
                riesgo_usd = vol * d_sl / info.trade_tick_size * info.trade_tick_value
                dia = mt.resumen_dia(loc.date())
                ctx = Contexto(modo=s.modo, cuenta_demo=demo, pausado=bool(est["pausado"]), confianza=dec.confianza,
                               spread_usd=spread, posiciones_propias=len(mt.posiciones_propias()),
                               ops_hoy=dia["ops_hoy"], pnl_hoy=dia["pnl_hoy"],
                               balance_inicio_dia=dia["balance_inicio_dia"], tiene_sl_tp=d_sl > 0 and d_tp > 0)
                ok, motivo = puede_operar(ctx, limites(s))
                if ok and vol <= 0:
                    ok, motivo = False, "el lote mínimo excede el riesgo permitido"
                if simulacro:
                    ok, motivo = False, "simulacro desde el panel (no opera)"
                ejecucion = f"NO ejecutada ({motivo})"
                if ok:
                    try:
                        res = mt.abrir(lado, vol, d_sl, d_tp)
                        fila.update(ticket=res["ticket"], ejecutada=True)
                        ejecucion = (f"ORDEN ABIERTA ticket {res['ticket']} @ {res['precio']:,.2f} "
                                     f"SL {res['sl']:,.2f} TP {res['tp']:,.2f}")
                    except MT5Error as e:
                        motivo, ejecucion = str(e), f"ERROR al abrir: {e}"
                fila.update(volumen=vol, riesgo_usd=round(riesgo_usd, 2), motivo_ejecucion=motivo)
                if not simulacro:
                    msg_id = tg.enviar(formatear_senal(dec, s.symbol, riesgo_usd, vol, s.modo, ejecucion,
                                                       inf_n.resumen, inf_s.resumen))
                    fila["motivo_ejecucion"] = f"{motivo}; telegram={'ok' if msg_id else 'fallo'}"
                b["estado_final"] = "alerta"
            else:
                fila["motivo_ejecucion"] = "ESPERAR"
            b["resumen"] = f"{dec.accion} · confianza {dec.confianza}" + (f" · {ejecucion}" if ejecucion != "—" else "")
            b["lineas"] = [f"Confianza reglas {dec.confianza_det} → final {dec.confianza} (mín. {s.min_confianza})",
                           f"LLM: {dec.llm}", f"Modo {s.modo}{' (PAUSADO)' if est['pausado'] else ''}"
                           + (" · SIMULACRO" if simulacro else "")]
            b["datos"] = {"accion": dec.accion, "confianza": dec.confianza, "confianza_det": dec.confianza_det,
                          "min_confianza": s.min_confianza, "llm": dec.llm, "motivo": dec.motivo,
                          "vetos": list(dec.vetos), "entrada": round(dec.entrada, 2), "sl": round(dec.sl, 2),
                          "tp": round(dec.tp, 2), "rr": dec.rr, "ejecucion": ejecucion, "simulacro": simulacro,
                          "pausado": bool(est["pausado"])}
            if dec.accion != "ESPERAR":
                b["lineas"].insert(0, f"Entrada {dec.entrada:,.2f} | SL {dec.sl:,.2f} | TP {dec.tp:,.2f} | R:R {dec.rr}")
                b["lineas"].append(ejecucion)
    except Exception as e:
        bit.terminar(error=str(e)[:300])
        raise

    bit.terminar(decision={k: fila.get(k) for k in ("accion", "confianza", "confianza_det", "entrada", "sl", "tp", "rr",
                                                     "precio", "ejecutada", "ticket", "motivo_ejecucion", "ts_local",
                                                     "motivo", "vetos")})
    registrar(s.data_dir / "decisiones.csv", fila)
    log.info("Ciclo %s%s: %s conf=%s (det %s) spread=%.0f vetos=%s | %s", loc.strftime("%Y-%m-%d %H:%M"),
             " [simulacro]" if simulacro else "", dec.accion, dec.confianza, dec.confianza_det, spread, dec.vetos,
             fila["motivo_ejecucion"])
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
def proximo_ciclo(s, ahora: datetime) -> datetime:
    """Próxima hora en punto (+20 s) dentro del horario, en hora local."""
    from datetime import timedelta
    loc = ahora.astimezone(ZoneInfo(s.tz_local)).replace(minute=0, second=20, microsecond=0)
    for _ in range(48):
        loc += timedelta(hours=1)
        if s.hora_inicio <= loc.hour <= s.hora_fin:
            return loc
    return loc


def foto_cuenta(s, mt: MT5 | None, est: Estado) -> dict:
    """Instantánea para el panel (la toma el hilo principal: MT5 nunca se usa desde el hilo del panel)."""
    ahora = datetime.now(timezone.utc)
    d = {"latido": ahora.isoformat(timespec="seconds"), "modo": s.modo, "pausado": bool(est["pausado"]),
         "ultimo_ciclo": est["ultimo_ciclo"], "proximo_ciclo": proximo_ciclo(s, ahora).isoformat(timespec="seconds"),
         "horario": f"{s.hora_inicio}:00–{s.hora_fin}:00", "mt5_ok": False, "max_ops_dia": s.max_ops_dia,
         "min_confianza": s.min_confianza, "magic": s.magic}
    if mt is None:
        return d
    try:
        a, t = mt.cuenta(), mt.tick()
        dia = mt.resumen_dia(ahora.astimezone(ZoneInfo(s.tz_local)).date())
        d.update(mt5_ok=True, demo=mt.es_demo(), balance=a.balance, equity=a.equity, moneda=a.currency,
                 bid=t.bid, ask=t.ask, spread=round(t.ask - t.bid, 2), ops_hoy=dia["ops_hoy"],
                 pnl_hoy=round(dia["pnl_hoy"], 2),
                 posiciones=[{"ticket": p.ticket, "lado": "COMPRA" if p.type == 0 else "VENTA", "volumen": p.volume,
                              "precio": p.price_open, "sl": p.sl, "tp": p.tp, "pnl": round(p.profit, 2)}
                             for p in mt.posiciones_propias()])
    except Exception as e:
        d["error"] = str(e)[:200]
    return d


def datos_grafico(mt: MT5, n: int = 120) -> dict:
    """Velas H1/H4 cerradas + vela en curso, EMA20/80 y cruces, para el gráfico del panel (tiempos en ms UTC)."""
    import pandas as pd
    from .indicators import ema as _ema
    from .mt5_client import TZ_SERVER

    out = {}
    for tf in ("H4", "H1"):
        df = mt.velas(tf, VENTANA[tf])
        e20, e80 = _ema(df["close"], 20), _ema(df["close"], 80)
        diff = (e20 - e80).to_numpy()
        utc = df.index.tz_localize(TZ_SERVER, ambiguous="NaT", nonexistent="shift_forward").tz_convert("UTC")
        ms = utc.as_unit("ms").asi8.tolist()
        velas, cruces = [], []
        ini = max(0, len(df) - n)
        for i in range(ini, len(df)):
            if ms[i] is None or pd.isna(utc[i]):
                continue
            velas.append([ms[i], round(float(df["open"].iloc[i]), 2), round(float(df["high"].iloc[i]), 2),
                          round(float(df["low"].iloc[i]), 2), round(float(df["close"].iloc[i]), 2),
                          None if pd.isna(e20.iloc[i]) else round(float(e20.iloc[i]), 2),
                          None if pd.isna(e80.iloc[i]) else round(float(e80.iloc[i]), 2)])
            if i > 0 and not (pd.isna(diff[i]) or pd.isna(diff[i - 1])) and (diff[i] > 0) != (diff[i - 1] > 0):
                cruces.append({"t": ms[i], "lado": "alcista" if diff[i] > 0 else "bajista",
                               "precio": round(float(df["close"].iloc[i]), 2)})
        out[tf] = {"velas": velas, "cruces": cruces}
    out["generado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return out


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
    ultima_foto = 0.0
    ultimo_grafico = 0.0
    recortar_eventos(s.data_dir / "eventos.jsonl")
    from .panel import iniciar_en_hilo, tomar_orden
    iniciar_en_hilo(s.data_dir, s.log_dir, s.panel_port)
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
                ciclo(s, mt, tg, est, ahora, pausa_visual=s.pausa_visual)
                est["ultimo_ciclo"] = clave      # solo se marca si el ciclo terminó bien
                ultima_foto = 0.0
            orden = tomar_orden(s.data_dir)
            if orden == "analizar":
                log.info("Panel: simulacro solicitado")
                ciclo(s, mt, tg, est, simulacro=True, pausa_visual=max(s.pausa_visual, 1.0))
                ultima_foto = 0.0
            elif orden in ("pausa", "reanudar"):
                tg.enviar(procesar_comando("/" + orden, s, mt, est) + " (desde el panel)")
                ultima_foto = 0.0
            if mt is not None and time.time() - ultimo_grafico >= 60:
                ultimo_grafico = time.time()
                try:
                    escribir_json(s.data_dir / "grafico.json", datos_grafico(mt))
                except Exception as e:
                    log.warning("Gráfico no actualizado: %s", e)
            if time.time() - ultima_foto >= 10:
                escribir_json(s.data_dir / "panel.json", foto_cuenta(s, mt, est))
                ultima_foto = time.time()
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
                try:
                    escribir_json(s.data_dir / "panel.json", foto_cuenta(s, None, est))
                except Exception:
                    pass
                time.sleep(25)
            aviso = alertas.error(str(e), time.time())
            if aviso:
                tg.enviar(aviso)
        time.sleep(1)
