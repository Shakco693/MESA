"""Ciclo horario (6 roles) + servicio continuo con comandos de Telegram."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import news, sentiment
from . import instancia
from .bitacora import Bitacora, escribir_json, recortar_eventos
from .boss import Decision, decidir
from .config import NOMBRE
from .journal import Estado, registrar
from .mt5_client import MT5, MT5Error, TZ_SERVER
from .risk import (GRUPOS_CORRELACION_DEFAULT, Contexto, Limites, lotes, puede_operar, sin_tope, texto_tope, verificar_conflicto_cuenta, verificar_riesgo_abierto_cuenta)
from . import estrategia_f2 as f2
from . import consenso
from . import estrategia_pa as pa
from . import estrategia_lh as lh
from . import estrategia_don as don
from . import estrategia_dia as diaria
from . import estrategia_agil as agil
from . import estrategia_sweep as sweep
from . import estrategia_mom as mom
from . import estrategia_orb_gold as orb_gold
from . import estrategia_squeeze as sqz
from . import senal as sn
from . import volatilidad
from dataclasses import replace as _replace
from .strategy import VENTANA, Params, Propuesta, esceptico, graficos, proponer, radar

F2_OPERA = ("ACTIVA", "VALIDADA", "INCUBACION", "EXPERIMENTAL")   # estados en los que F2 puede abrir
from .telegram import (
    Telegram,
    es_plan_entrada_accionable,
    formatear_alerta_telegram_operacion,
    formatear_plan_entrada_telegram,
    formatear_senal,
)

log = logging.getLogger("mesa.runner")
PARAMS = Params()      # variante E (ver README: ventaja NO demostrada)


def umbral_consenso(s, sym: str) -> int:
    """Puntos a favor que necesita el consenso en `sym` (config.Settings.umbral_consenso; 70 si no aplica)."""
    f = getattr(s, "umbral_consenso", None)
    return int(f(sym)) if callable(f) else consenso.UMBRAL


def margen_consenso(s, sym: str) -> int:
    """Margen (a favor − en contra) que necesita el consenso en `sym` (45 si no aplica)."""
    f = getattr(s, "margen_consenso", None)
    return int(f(sym)) if callable(f) else consenso.MARGEN


def min_confianza_de(s, sym: str | None) -> int:
    """Confianza mínima del filtro de riesgo para `sym`: su umbral de consenso si lo tiene propio, si no la
    MIN_CONFIANZA global. BTCUSD nunca tiene umbral propio, así que siempre va con la global."""
    f = getattr(s, "min_confianza_de", None)
    return int(f(sym)) if (sym is not None and callable(f)) else int(s.min_confianza)


def limites(s, max_spread: float | None = None, simbolo: str | None = None) -> Limites:
    """Límites duros. max_posiciones y max_ops_dia son POR instrumento; el stop diario y los *_global, de cartera.

    `simbolo`: si el instrumento tiene umbral de consenso propio (demo, nunca BTCUSD), ese umbral es su
    confianza mínima; sin `simbolo` manda la MIN_CONFIANZA global, como siempre.
    En MODO=demo un 0 en cualquiera de los topes de CANTIDAD significa «sin límite» (ver risk.sin_tope)."""
    return Limites(min_confianza_de(s, simbolo),
                   s.max_spread_usd if max_spread is None else max_spread, s.max_posiciones,
                   s.max_ops_dia, s.stop_diario_pct,
                   max_posiciones_global=getattr(s, "max_posiciones_global", 6),
                   max_ops_dia_global=getattr(s, "max_ops_dia_global", 12),
                   max_perdidas_seguidas=getattr(s, "max_perdidas_seguidas", 3),
                   # BTCUSD: validado en XM 2024-2026; conserva los demás límites y configuraciones personalizadas.
                   max_perdidas_simbolo_dia=(3 if str(simbolo or "").upper() == "BTCUSD"
                                             and getattr(s, "max_perdidas_simbolo_dia", 2) == 2
                                             else getattr(s, "max_perdidas_simbolo_dia", 2)),
                   max_riesgo_abierto_pct=getattr(s, "max_riesgo_abierto_pct", 1.50),
                   min_sl_spreads=getattr(s, "min_sl_spreads", 4.0),
                   max_cierres_ajenos=getattr(s, "max_cierres_ajenos", 2))


def texto_umbrales_consenso(s) -> str:
    """«BTCUSD 70/45, GOLD 60/40, ...»: umbral/margen del consenso de cada instrumento, para el log y el panel."""
    f = getattr(s, "texto_umbrales_consenso", None)
    if callable(f):
        return f()
    return ", ".join(f"{x} {umbral_consenso(s, x)}/{margen_consenso(s, x)}" for x in getattr(s, "simbolos", []))


def limites_pa(lim: Limites, modo: str) -> Limites:
    """PA (solo BTCUSD): 2 posiciones y 6 operaciones/día en vez de las del resto.
    Si el tope ya está desactivado (demo, 0 = sin límite) NO se le pone uno aquí."""
    return _replace(lim,
                    max_posiciones=lim.max_posiciones if sin_tope(lim.max_posiciones, modo) else 2,
                    max_ops_dia=lim.max_ops_dia if sin_tope(lim.max_ops_dia, modo) else 6)


def texto_limites(s) -> str:
    """Los topes de CANTIDAD tal y como se escriben en el log, en Telegram y en el panel («sin límite» si están a 0)."""
    t = lambda v, suf="": texto_tope(v, s.modo, suf)      # noqa: E731
    return (f"posiciones/instrumento {t(s.max_posiciones)} · ops día/instrumento {t(s.max_ops_dia)} · "
            f"posiciones cartera {t(getattr(s, 'max_posiciones_global', 6))} · "
            f"ops día cartera {t(getattr(s, 'max_ops_dia_global', 12))} · "
            f"pérdidas seguidas {t(getattr(s, 'max_perdidas_seguidas', 3))} · "
            f"stop diario {t(s.stop_diario_pct, '%')} · riesgo abierto {t(getattr(s, 'max_riesgo_abierto_pct', 1.5), '%')} · "
            + "espera consenso " + ("sin espera" if sin_tope(getattr(s, "espera_consenso_horas", consenso.ESPERA_H), s.modo)
                                    else f"{getattr(s, 'espera_consenso_horas', consenso.ESPERA_H):g} h")
            + " · SL mínimo " + (("sin límite") if not getattr(s, "min_sl_spreads", 4.0)
                                 else f"{getattr(s, 'min_sl_spreads', 4.0):g} spreads"))


def tope_spread(s, sym: str) -> float:
    return getattr(s, "max_spread", {}).get(sym, s.max_spread_usd)


CRIPTO = ("BTCUSD", "ETHUSD")   # funding y F&G cripto; cada uno con el funding de SU perpetuo


def en_horario(s, ahora: datetime) -> bool:
    loc = ahora.astimezone(ZoneInfo(s.tz_local))
    return s.hora_inicio <= loc.hour <= s.hora_fin


VENTANA_REINTENTO_MIN = 15    # ciclo horario: si falla, se reintenta hasta el minuto 15 de esa hora


def minutos_ciclo(s) -> int:
    m = int(getattr(s, "ciclo_min", 60) or 60)
    return m if m in (5, 10, 15, 20, 30, 60) else 60


def segundos_ciclo(s) -> int:
    """Duración del turno en segundos: CICLO_SEG (10/15/20/30) si está puesto; si no, CICLO_MIN * 60."""
    seg = int(getattr(s, "ciclo_seg", 0) or 0)
    return seg if seg in (10, 15, 20, 30) else minutos_ciclo(s) * 60


def texto_ciclo(s) -> str:
    seg = segundos_ciclo(s)
    return "cada hora" if seg >= 3600 else (f"cada {seg} s" if seg < 60 else f"cada {seg // 60} min")


def pausa_efectiva(s) -> float:
    """Con turnos de segundos el relevo visual se acorta para que el ciclo de 4 instrumentos quepa en el turno."""
    return min(s.pausa_visual, 0.15) if segundos_ciclo(s) < 60 else s.pausa_visual


def toca_ciclo(s, ahora: datetime, ultimo: str) -> tuple[bool, str]:
    """¿Corresponde ejecutar el ciclo ahora? Devuelve (sí/no, clave del turno).
    Ciclo horario: clave 'YYYY-mm-dd HH', reintento hasta el minuto 15.
    Ciclo de N min: clave 'YYYY-mm-dd HH:MM' (inicio del turno), reintento durante todo el turno."""
    loc = ahora.astimezone(ZoneInfo(s.tz_local))
    m = minutos_ciclo(s)
    seg = segundos_ciclo(s)
    if seg < 60:
        clave = loc.strftime("%Y-%m-%d %H:%M:") + f"{loc.second - loc.second % seg:02d}"
    else:
        clave = loc.strftime("%Y-%m-%d %H") if m >= 60 else loc.strftime("%Y-%m-%d %H:") + f"{loc.minute - loc.minute % m:02d}"
    if ultimo == clave or not en_horario(s, ahora):
        return False, clave
    if loc.minute == 0 and loc.second < 20:       # dar tiempo a que cierre la vela H1
        return False, clave
    # Se mira el turno real: con CICLO_SEG=30 y CICLO_MIN=60 (su valor por defecto) la Mesa no analizaba de :15 a :59.
    return (loc.minute < VENTANA_REINTENTO_MIN) if seg >= 3600 else True, clave


CACHE_EXTERNO_SEG = 300     # noticias y sentimiento: como mucho 1 consulta a internet cada 5 min
_CACHE: dict[str, tuple[datetime, object]] = {}
_CACHE_LOCK = threading.Lock()
_EXEC_LOCK = threading.Lock()


def _cacheado(nombre: str, ahora: datetime, fn):
    """Reutiliza el último resultado real de una fuente externa durante CACHE_EXTERNO_SEG (los fallos no se guardan)."""
    with _CACHE_LOCK:
        hit = _CACHE.get(nombre)
        if hit and 0 <= (ahora - hit[0]).total_seconds() < CACHE_EXTERNO_SEG:
            return hit[1]
    val = fn()
    with _CACHE_LOCK:
        _CACHE[nombre] = (ahora, val)
    return val


def _lado_posicion(pos) -> int:
    t = getattr(pos, "type", None)
    if t == 0:
        return 1
    if t == 1:
        return -1
    return 0


# Familias medidas juntas (ADR-0032): solo entre ellas caben dos posiciones en el mismo activo. {familia: registro de tickets}
FAMILIAS_COMPATIBLES = {"DON": "don_abiertas", diaria.FAMILIA: "dia_abiertas", agil.FAMILIA: "agil_abiertas",
                        mom.FAMILIA: "mom_abiertas", orb_gold.FAMILIA: "orb_abiertas"}


def _con_cobertura(mt) -> bool:
    """¿La cuenta guarda cada orden como posición aparte (hedging)? Si no, dos órdenes se funden en una y los stops se pisan."""
    fn = getattr(mt, "cuenta", None)
    return callable(fn) and getattr(fn(), "margin_mode", None) == 2     # ACCOUNT_MARGIN_MODE_RETAIL_HEDGING


def _familia_de_posicion(est, pos) -> str | None:
    """De qué familia es una posición según NUESTRO registro de tickets, no según el comment, que lo puede reescribir el bróker."""
    tk = str(getattr(pos, "ticket", ""))
    return next((f for f, clave in FAMILIAS_COMPATIBLES.items() if tk in (est.d.get(clave) or {})), None) if est is not None else None


def _conflicto_posicion_abierta(mt, lado: int, s=None, simbolo: str | None = None, est=None, familia: str | None = None) -> str | None:
    """Bloquea apertura por anti-cobertura, anti-apilamiento en cuenta y correlación por grupo (p. ej. CRYPTO)."""
    vistas: list = []
    tickets: set = set()
    for fn_name in ("posiciones_cuenta", "posiciones_simbolo", "posiciones_propias_todas", "posiciones_propias"):
        fn = getattr(mt, fn_name, None)
        if callable(fn):
            for p in (fn() or []):
                tk = getattr(p, "ticket", id(p))
                if tk not in tickets:
                    tickets.add(tk)
                    vistas.append(p)
    if not vistas:
        return None
    sym = simbolo or getattr(mt, "symbol", None) or (getattr(s, "symbol", None) if s is not None else None) or ""
    if not sym:
        sym = str(getattr(vistas[0], "symbol", "") or "")
    grupos = getattr(s, "grupos_correlacion", GRUPOS_CORRELACION_DEFAULT) if s is not None else GRUPOS_CORRELACION_DEFAULT
    max_grupo = int(getattr(s, "max_posiciones_por_grupo", 1)) if s is not None else 1
    bloq_apil = bool(getattr(s, "bloquear_apilamiento_cuenta", True)) if s is not None else True
    magic_propio = getattr(s, "magic", None) if s is not None else getattr(getattr(mt, "s", None), "magic", None)
    ok, mot = verificar_conflicto_cuenta(
        sym,
        lado,
        vistas,
        grupos_correlacion=grupos,
        max_posiciones_por_grupo=max_grupo,
        bloquear_apilamiento_cuenta=bloq_apil,
        magic_propio=magic_propio,
        max_por_simbolo=int(getattr(s, "max_posiciones_por_simbolo", 1)) if getattr(s, "modo", "") == "demo" and _con_cobertura(mt) else 1,
        familia=familia if familia in FAMILIAS_COMPATIBLES else None,
        familia_de=lambda p: _familia_de_posicion(est, p),
    )
    return None if ok else mot


def _tend(t: int) -> str:
    return {1: "alcista ▲", -1: "bajista ▼", 0: "lateral ◆"}[t]


def ciclo(s, mt: MT5, tg: Telegram, est: Estado, ahora: datetime | None = None, simulacro: bool = False,
          pausa_visual: float = 0.0) -> dict:
    """Un ciclo de los 6 agentes para el instrumento de `mt` (mt.symbol).
    `simulacro=True`: analiza igual pero NUNCA abre órdenes ni envía Telegram."""
    ahora = ahora or datetime.now(timezone.utc)
    loc = ahora.astimezone(ZoneInfo(s.tz_local))
    sym = mt.symbol
    cap = tope_spread(s, sym)
    info0 = mt.info()
    dg = int(info0.digits) if info0 is not None else 2
    n = lambda x: f"{x:,.{dg}f}"          # noqa: E731  precio con los decimales del instrumento
    fila = {"ts_utc": ahora.isoformat(timespec="seconds"), "ts_local": loc.isoformat(timespec="seconds"),
            "simbolo": sym, "modo": s.modo + ("/simulacro" if simulacro else "")}
    bit = Bitacora(s.data_dir, simulacro=simulacro, pausa_visual=pausa_visual, simbolo=sym)
    try:
        # 1 Radar
        with bit.rol("radar") as b:
            h1, h4, d1 = mt.velas("H1", VENTANA["H1"]), mt.velas("H4", VENTANA["H4"]), mt.velas("D1", VENTANA["D1"])
            spread = mt.spread_usd()
            r = radar(h1, h4, d1, PARAMS)
            b["resumen"] = f"{sym} {n(r.precio)} · H4 {_tend(r.tend_h4)}"
            b["lineas"] = [f"Precio {n(r.precio)} | spread {spread:g} (máx. {cap:g})",
                           f"ATR H1 {n(r.atr)} | ATR H4 {n(r.atr_h4)}",
                           f"Tendencia H1 {_tend(r.tend_h1)} · H4 {_tend(r.tend_h4)} · D1 {_tend(r.tend_d1)}",
                           f"EMA20/80 H4: {'rápida arriba' if r.ema_h4 > 0 else 'rápida abajo'}"
                           + (f" · ¡CRUCE {'alcista' if r.cruce_h4 > 0 else 'bajista'}!" if r.cruce_h4 else " · sin cruce")]
            b["datos"] = {"simbolo": sym, "digitos": dg, "precio": round(r.precio, dg), "spread": round(spread, dg),
                          "max_spread": cap, "atr_h1": round(r.atr, dg), "atr_h4": round(r.atr_h4, dg), "tend_h1": r.tend_h1, "tend_h4": r.tend_h4,
                          "tend_d1": r.tend_d1, "ema_h4": r.ema_h4, "cruce_h4": r.cruce_h4,
                          "ext_atr": round(r.ext_atr, 2)}
            if r.cruce_h4:
                b["estado_final"] = "alerta"
                b["tipo_alerta"], b["causa"] = "contexto", f"cruce EMA H4 {'alcista' if r.cruce_h4 > 0 else 'bajista'} en {sym}"
        # 2 Noticias (todos los instrumentos: RSS propios + calendario económico)
        with bit.rol("noticias") as b:
            try:
                ev, cal_origen = _cacheado("calendario", ahora,
                                           lambda: news.calendario_cacheado(s.data_dir / "calendario.json", ahora))
            except Exception as e:
                ev, cal_origen = None, f"calendario no disponible ({str(e)[:60]})"
            try:
                inf_n = _cacheado(f"noticias_{sym}", ahora, lambda: news.analizar(s, ahora, sym, ev))
            except Exception as e:
                log.warning("Noticias %s falló: %s", sym, e)
                inf_n = news.InformeNoticias(resumen="noticias no disponibles", simbolo=sym)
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
            prox = [e for e in inf_n.eventos if datetime.fromisoformat(e["fecha"]) >= ahora][:3]
            if not inf_n.calendario_ok:
                b["lineas"].append(f"Calendario: {cal_origen}")
            elif prox:
                b["lineas"] += [f"Calendario: {e['divisa']} {e['titulo']} "
                                f"{datetime.fromisoformat(e['fecha']).astimezone(ZoneInfo(s.tz_local)):%a %d %H:%M} (alto impacto)"
                                for e in prox]
            else:
                b["lineas"].append(f"Calendario: sin datos de alto impacto en 24 h para {', '.join(news.DIVISAS.get(sym, ('USD',)))}")
            b["lineas"].append(f"Sesgo de titulares: {inf_n.sesgo:+.2f} ({inf_n.sesgo_razon or '—'})")
            b["lineas"].append(f"Fuentes: {', '.join(inf_n.fuentes_ok) or 'ninguna respondió'}"
                               + (f" · fallaron: {', '.join(inf_n.fuentes_mal)}" if inf_n.fuentes_mal else "")
                               + f" · clasificación: {inf_n.fuente_clasificacion}")
            b["datos"] = {"titulares_6h": len(inf_n.titulares), "alto_impacto": inf_n.alto_impacto,
                          "motivo_impacto": inf_n.motivo_impacto, "sesgo": inf_n.sesgo, "sesgo_razon": inf_n.sesgo_razon,
                          "clasificacion": inf_n.fuente_clasificacion, "disponible": bool(inf_n.titulares or inf_n.recientes),
                          "fuentes_ok": inf_n.fuentes_ok, "fuentes_mal": inf_n.fuentes_mal,
                          "calendario": cal_origen if inf_n.calendario_ok else None, "eventos": inf_n.eventos, "aplica": True,
                          "ultimo": ({"titulo": ult.titulo, "fuente": ult.fuente, "fecha": ult.fecha.isoformat()}
                                     if ult else None)}
            if inf_n.alto_impacto:
                b["estado_final"] = "alerta"
                b["tipo_alerta"], b["causa"] = "riesgo", f"noticia/dato de alto impacto: {inf_n.motivo_impacto}"
        # 3 Sentimiento (todos los instrumentos)
        with bit.rol("sentimiento") as b:
            try:
                inf_s = _cacheado(f"sentimiento_{sym}", ahora, lambda: sentiment.analizar(s, sym, mt))
            except Exception as e:
                log.warning("Sentimiento %s falló: %s", sym, e)
                inf_s = sentiment.InformeSentimiento(resumen="sentimiento no disponible", simbolo=sym, indicadores=[])
            b["resumen"] = inf_s.resumen
            b["lineas"] = [f"{k}: {v}" for k, v in (inf_s.indicadores or [])] + \
                          [f"Lectura: {'COMPRA' if inf_s.voto > 0 else 'VENTA' if inf_s.voto < 0 else 'neutral'} — {inf_s.voto_razon or '—'}"]
            b["datos"] = {"fng": inf_s.fng, "fng_texto": inf_s.fng_texto, "funding": inf_s.funding,
                          "funding_fuente": inf_s.funding_fuente, "extremo": inf_s.extremo, "aplica": True,
                          "voto": inf_s.voto, "voto_razon": inf_s.voto_razon,
                          "indicadores": [list(x) for x in (inf_s.indicadores or [])]}
            if inf_s.extremo:
                b["estado_final"] = "alerta"
                b["tipo_alerta"], b["causa"] = "contexto", f"sentimiento extremo en {sym}: {inf_s.voto_razon} (solo contexto, no veta)"
                b["lineas"].append("Sentimiento extremo: penaliza operar con la multitud")
        # 4 Gráficos
        with bit.rol("graficos") as b:
            g = graficos(h1, PARAMS)
            cerca = ("YA ROTO" if g.dist_ruptura_atr <= 0 else
                     f"a {g.dist_ruptura_atr:.2f} ATR del disparo" if g.dist_ruptura_atr <= 1.0 else
                     f"lejos ({g.dist_ruptura_atr:.1f} ATR)")
            b["resumen"] = ({1: "ruptura alcista", -1: "ruptura bajista", 0: "dentro del canal"}[g.ruptura]
                            + f" · estructura {_tend(g.estructura)} · canal 200: {cerca}")
            b["lineas"] = [f"Canal {PARAMS.donchian_largo} velas (el que opera DON): "
                           f"{n(g.dc_bajo_largo)} – {n(g.dc_alto_largo)} · {cerca}",
                                       f"Donchian{PARAMS.donchian_n}: {n(g.dc_bajo)} – {n(g.dc_alto)}",
                           f"Bollinger: {n(g.bb_inf)} – {n(g.bb_sup)}" + (" (expansión)" if g.bb_expansion else ""),
                           f"Soporte {n(g.soporte)} | Resistencia {n(g.resistencia)}"]
            b["datos"] = {"donchian_largo": PARAMS.donchian_largo, "dc_alto_largo": round(g.dc_alto_largo, dg),
                          "dc_bajo_largo": round(g.dc_bajo_largo, dg), "dist_ruptura_atr": g.dist_ruptura_atr,
                          "donchian_n": PARAMS.donchian_n, "dc_alto": round(g.dc_alto, dg), "dc_bajo": round(g.dc_bajo, dg),
                          "ruptura": g.ruptura, "bb_sup": round(g.bb_sup, dg), "bb_inf": round(g.bb_inf, dg),
                          "bb_expansion": g.bb_expansion, "estructura": g.estructura,
                          "soporte": round(g.soporte, dg), "resistencia": round(g.resistencia, dg)}
        # 5 Escéptico
        with bit.rol("esceptico") as b:
            dep = f2.despliegue(sym)
            fila["estrategia"] = f"{dep.get('familia') or '—'} {dep['estado']}"
            if dep.get("familia") == "F2":
                e2 = f2.calcular(mt.velas("H1", f2.VELAS_H1), mt.dia_servidor())
                if not simulacro:
                    _gestionar_f2(s, mt, e2, sym, n, est=est, dep=dep)
                prop = _propuesta_f2(e2, r, g, est, sym)
                gatillo = "F2 régimen EMA50/200 D1"
                # Si F2 no opera en este instrumento, su propuesta NO puede ocupar el sitio. El ciclo da
                # prioridad a la estrategia del instrumento (`if prop.accion != "ESPERAR"`), así que una
                # propuesta que nunca se va a ejecutar silencia a DON, PA, LH y al consenso.
                # Pasó el 9-dic: F2 proponía en US100Cash con un stop de 2.644 puntos cuyo lote mínimo
                # arriesga 264,40 USD —más que el tope del usuario— y el consenso, que puntuaba 65 sobre
                # un umbral de 55, se pasó media mañana sin poder disparar.
                if dep["estado"] not in F2_OPERA and prop.accion != "ESPERAR":
                    fila["f2_cede"] = f"{dep['estado']}: {prop.accion} no ocupa el sitio"
                    prop = _replace(prop, accion="ESPERAR")
            else:
                prop = proponer(r, g, PARAMS)
                gatillo = "cruce EMA20/80 H4"
            origen = dep.get("familia") or "legado"
            if sym == "BTCUSD":
                if not simulacro and est.d.get("pa_abiertas"):
                    try:
                        gestionar_pa(s, mt, tg, est, ahora)
                    except Exception as e:
                        log.warning("PA gestión falló: %s", e)
                prop, origen, gatillo = _pa_en_esceptico(s, mt, est, r, g, prop, origen, gatillo, spread, fila, simulacro)
            if not simulacro:
                try:
                    gestionar_consenso(s, mt)
                except Exception as e:
                    log.warning("CONSENSO gestión falló: %s", e)
            if not simulacro and est.d.get("don_abiertas"):
                try:
                    gestionar_don(s, mt, est, ahora)
                except Exception as e:
                    log.warning("DON gestión falló: %s", e)
            prop, origen, gatillo = _don_en_esceptico(s, mt, est, h1, prop, origen, gatillo, fila, simulacro)
            if not simulacro and est.d.get("dia_abiertas"):
                try:
                    gestionar_dia(s, mt, est, ahora)
                except Exception as e:
                    log.warning("DIA gestión falló: %s", e)
            prop, origen, gatillo = _dia_en_esceptico(s, mt, est, prop, origen, gatillo, fila, simulacro)
            try:
                prop, origen, gatillo = _lh_en_ciclo(s, mt, est, fila, ahora, sym, prop, origen, gatillo, simulacro)
            except Exception as e:
                log.warning("LH %s: %s", sym, str(e)[:160])
            if not simulacro and getattr(s, "agil", False):
                try:
                    gestionar_agil(s, mt, est, ahora)
                except Exception as e:
                    log.warning("AGIL gestion fallo: %s", e)
            prop, origen, gatillo = _agil_en_esceptico(s, mt, est, h1, r, prop, origen, gatillo, spread, fila, simulacro)
            if not simulacro and est.d.get("mom_abiertas"):
                try:
                    gestionar_mom(s, mt, est, ahora)
                except Exception as e:
                    log.warning("MOM_H1 gestion fallo: %s", e)
            prop, origen, gatillo = _mom_en_esceptico(s, mt, est, h1, prop, origen, gatillo, spread, fila, simulacro)
            if not simulacro and est.d.get("orb_abiertas"):
                try:
                    gestionar_orb(s, mt, est, ahora)
                except Exception as e:
                    log.warning("ORB_LON_GOLD gestion fallo: %s", e)
            prop, origen, gatillo = _orb_en_esceptico(s, mt, est, h1, prop, origen, gatillo, spread, fila, simulacro)
            if not simulacro and est.d.get("sqz_abiertas"):
                try:
                    gestionar_sqz(s, mt, est, ahora)
                except Exception as e:
                    log.warning("SQUEEZE_H1 gestion fallo: %s", e)
            prop, origen, gatillo = _sqz_en_esceptico(s, mt, est, h1, prop, origen, gatillo, spread, fila, simulacro, h4=h4)
            u_cons, m_cons = umbral_consenso(s, sym), margen_consenso(s, sym)
            cons_info = {"activo": consenso_activo(s, sym), "umbral": u_cons, "margen": m_cons,
                         "motivo": ("la estrategia del instrumento ya dio señal" if prop.accion != "ESPERAR" else
                                    "" if consenso_activo(s, sym) else f"consenso apagado en {sym} (CONSENSO_{sym.upper()}=0, CONSENSO=0, MODO≠demo o cortado por vigilancia)")}
            if True:                            # los agentes SIEMPRE puntúan (para el panel); operar sigue exigiendo consenso_activo
                reg = bool(getattr(s, "usa_regimen", lambda _x: False)(sym))
                vs0 = consenso.votos(r, g, inf_n.sesgo, inf_s.fng, inf_s.funding,
                                     sent=(inf_s.voto, inf_s.voto_razon), regimen=reg)
                lado0, fav0, con0 = consenso.puntuar(vs0, u_cons, m_cons)
                comp = sum(x.puntos for x in vs0 if x.lado > 0)
                vent = sum(x.puntos for x in vs0 if x.lado < 0)
                cons_info.update(compra=comp, venta=vent, lado=lado0, favor=fav0, contra=con0,
                                 votos=[{"agente": x.agente, "lado": x.lado, "puntos": x.puntos, "razon": x.razon} for x in vs0])
                # puntuación EN VIVO con la vela en formación: solo para mostrar (cambia con cada tick; no decide)
                try:
                    h1v, h4v, d1v = (mt.velas(tf, VENTANA[tf], incluir_actual=True) for tf in ("H1", "H4", "D1"))
                    rv, gv = radar(h1v, h4v, d1v, PARAMS), graficos(h1v, PARAMS)
                    vsv = consenso.votos(rv, gv, inf_n.sesgo, inf_s.fng, inf_s.funding,
                                         sent=(inf_s.voto, inf_s.voto_razon), regimen=reg)
                    cons_info["en_vivo"] = {"compra": sum(x.puntos for x in vsv if x.lado > 0),
                                            "venta": sum(x.puntos for x in vsv if x.lado < 0), "precio": rv.precio,
                                            "t": ahora.isoformat(timespec="seconds"),
                                            "votos": [{"agente": x.agente, "lado": x.lado, "puntos": x.puntos, "razon": x.razon}
                                                      for x in vsv]}
                except Exception as e:
                    log.debug("puntuación en vivo %s: %s", sym, e)
            if prop.accion == "ESPERAR" and consenso_activo(s, sym):
                vs = consenso.votos(r, g, inf_n.sesgo, inf_s.fng, inf_s.funding,
                                    sent=(inf_s.voto, inf_s.voto_razon),
                                    regimen=bool(getattr(s, "usa_regimen", lambda _x: False)(sym)))
                ult = (est.d.get("consenso_ultima") or {}).get(sym)
                horas = (ahora - datetime.fromisoformat(ult)).total_seconds() / 3600 if ult else None
                pc = consenso.proponer(r, g, vs, horas, espera_h=getattr(s, "espera_consenso_horas", consenso.ESPERA_H),
                                       sym=sym, umbral=u_cons, margen=m_cons)
                fila["consenso"] = "{}/{}".format(*consenso.puntuar(vs, u_cons, m_cons)[1:])
                cons_info["motivo"] = pc.motivos[0]
                if pc.accion != "ESPERAR":
                    prop, origen, gatillo = pc, consenso.FAMILIA, "consenso de agentes (experimental)"
                else:
                    prop.motivos = list(prop.motivos) + pc.motivos
            if not simulacro:
                _anotar_votos(est, sym, cons_info, estrategia_aplica=(origen not in (consenso.FAMILIA,) and prop.accion != "ESPERAR"))
            hubo = prop.accion != "ESPERAR"
            accion_prop = prop.accion          # el lado propuesto: los vetos del Escéptico lo pasan a ESPERAR
            prop = esceptico(prop, spread, cap, s.min_rr,
                             noticia_alto_impacto=veta_noticia(origen, inf_n.alto_impacto),
                             veto_tendencia=veta_tendencia(origen))
            if origen == consenso.FAMILIA:
                fila["estrategia"] = "CONSENSO EXPERIMENTAL"
                dep = consenso_despliegue()
            if origen == "LH":
                dl = lh.despliegue()
                dep = {**dl, "familia": "LH"}
                fila["estrategia"] = f"LH {dl['estado']}"
            if origen == "DON":
                dep = don_despliegue(sym)
                fila["estrategia"] = f"DON {dep['estado']}"
            if origen == diaria.FAMILIA:
                d_dia = diaria.despliegue()
                dep = {"estado": d_dia.get("estado", "SOMBRA"), "familia": diaria.FAMILIA,
                       "riesgo_pct": float(d_dia.get("riesgo_pct", 0.0))}
                fila["estrategia"] = f"DIA {dep['estado']}"
            if origen == agil.FAMILIA:
                fila["estrategia"] = "AGIL EXPERIMENTAL"
                dep = {"estado": "EXPERIMENTAL", "familia": agil.FAMILIA, "riesgo_pct": min(float(s.riesgo_pct), agil.RIESGO_MAX_PCT)}
            if origen == mom.FAMILIA:
                p_mom = mom.ParamsMOM()
                fila["estrategia"] = "MOM_H1 ACTIVA"
                dep = {"estado": "ACTIVA", "familia": mom.FAMILIA, "riesgo_pct": p_mom.riesgo_pct}
            if origen == orb_gold.FAMILIA:
                p_orb = orb_gold.ParamsORB()
                fila["estrategia"] = "ORB_LON_GOLD EXPERIMENTAL"
                dep = {"estado": "EXPERIMENTAL", "familia": orb_gold.FAMILIA, "riesgo_pct": p_orb.riesgo_pct}
            if origen == sqz.FAMILIA:
                p_sqz = sqz.ParamsSQZ()
                fila["estrategia"] = "SQUEEZE_H1 ACTIVA"
                dep = {"estado": "ACTIVA", "familia": sqz.FAMILIA, "riesgo_pct": p_sqz.riesgo_pct}
            if origen == "PA":
                fila["estrategia"] = f"PA {pa.despliegue()['estado']}"
                dep = {"estado": "PA_ACTIVA", "familia": "PA", "riesgo_pct": 0.10}
                if prop.vetos:
                    fila["pa"] = "vetada por escéptico: " + "; ".join(prop.vetos)
            chequeos = [f"{'✔' if spread <= cap else '✘'} spread {spread:g} ≤ {cap:g}",
                        f"{'✘' if inf_n.alto_impacto else '✔'} sin noticia de alto impacto"]
            if hubo:
                chequeos += [f"{'✘' if any('tendencia' in v for v in prop.vetos) else '✔'} a favor de tendencia H4/D1",
                             f"{'✘' if any('R:R' in v for v in prop.vetos) else '✔'} R:R efectivo {prop.rr} ≥ {s.min_rr}"]
                b["resumen"] = ("VETO: " + "; ".join(prop.vetos)) if prop.vetos else f"Propuesta aceptada (conf {prop.confianza})"
                b["estado_final"] = "veto" if prop.vetos else "listo"
            else:
                b["resumen"] = "Nada que objetar: no hay propuesta (sin gatillo)"
            b["lineas"] = chequeos + [m for m in prop.motivos[:4]]
            chequeos.insert(0, f"Estrategia {fila['estrategia']}" + (" — sin ventaja demostrada" if dep["estado"] != "VALIDADA" else ""))
            filtros = [{"nombre": f"Gatillo ({gatillo})", "ok": hubo},
                       {"nombre": f"Spread ≤ {cap:g}" + (" USD" if sym == "BTCUSD" else ""), "ok": spread <= cap},
                       {"nombre": "Sin noticia de alto impacto", "ok": not inf_n.alto_impacto}]
            if hubo:
                filtros += [{"nombre": "A favor de tendencia H4/D1", "ok": not any("tendencia" in v for v in prop.vetos)},
                            {"nombre": f"R:R efectivo ≥ {s.min_rr}", "ok": not any("R:R" in v for v in prop.vetos)}]
            b["datos"] = {"hubo_propuesta": hubo, "propuesta": prop.accion, "vetos": list(prop.vetos),
                          "motivos": list(prop.motivos), "filtros": filtros, "consenso": cons_info, "origen": origen}
        # 6 Jefe (+ filtros duros y ejecución)
        with bit.rol("jefe") as b:
            # Los dos vetos se le pasan también al Jefe: dentro vuelve a correr el Escéptico y si no
            # los recibe los aplica por su cuenta, deshaciendo la exención (ADR-0024).
            dec: Decision = decidir(prop, inf_n, inf_s, spread, s, max_spread=cap, simbolo=sym,
                                    sentimiento_ya_votado=(origen == consenso.FAMILIA),
                                    veto_noticia=aplica_veto_noticia(origen),
                                    veto_tendencia=veta_tendencia(origen))
            demo = mt.es_demo()
            fila.update({
                "cuenta_demo": demo, "precio": round(r.precio, dg), "spread_usd": round(spread, dg),
                "atr_h1": round(r.atr, dg), "atr_h4": round(r.atr_h4, dg), "tend_h1": r.tend_h1, "tend_h4": r.tend_h4,
                "tend_d1": r.tend_d1, "ema_h4": r.ema_h4, "cruce_h4": r.cruce_h4, "accion": dec.accion,
                "entrada": round(dec.entrada, dg), "sl": round(dec.sl, dg), "tp": round(dec.tp, dg), "rr": dec.rr,
                "confianza": dec.confianza, "confianza_det": dec.confianza_det, "llm": dec.llm,
                "vetos": " | ".join(dec.vetos), "noticias_alto_impacto": inf_n.alto_impacto,
                "fng": inf_s.fng, "funding": inf_s.funding, "motivo": dec.motivo, "ejecutada": False,
            })
            ejecucion = "—"
            if dec.accion in ("COMPRA", "VENTA"):
                with _EXEC_LOCK:
                    lado = 1 if dec.accion == "COMPRA" else -1
                    info, cuenta = mt.info(), mt.cuenta()
                    d_sl, d_tp = abs(dec.entrada - dec.sl), abs(dec.tp - dec.entrada)
                    es_sweep = (
                        dep.get("familia") == agil.FAMILIA
                        and fila.get("agil_patron") == sweep.PATRON
                    )
                    if es_sweep:
                        # La señal usa BID; dimensionar con el precio ejecutable (ASK en compras).
                        sp0 = max(float(spread or 0.0), 0.0)
                        d_sl = sweep.ajustar_ejecucion(
                            lado, float(dec.sl), float(dec.entrada), float(dec.entrada) + sp0
                        )
                        d_tp = sweep.TP_R * d_sl
                    riesgo_pct = min(s.riesgo_pct, float(dep.get("riesgo_pct", 0.0))) if dep["estado"] != "SOLO_ANALIZA" else s.riesgo_pct
                    if dep.get("familia") == agil.FAMILIA and getattr(s, "agil_riesgo_dinamico", True):
                        riesgo_pct = min(riesgo_pct, agil.riesgo_pct_agil(s, str(fila.get("agil_calidad", agil.CALIDAD_ESTANDAR))))
                    perdidas_seg = int(mt.perdidas_seguidas_hoy(loc.date()))
                    racha_mitad = int(getattr(s, "racha_riesgo_mitad", 2))
                    escalado_racha = racha_mitad > 0 and perdidas_seg >= racha_mitad
                    if escalado_racha:
                        riesgo_antes = riesgo_pct
                        riesgo_pct = round(riesgo_pct * 0.5, 4)
                        log.info("Defensa racha %s: %d pérdidas seguidas hoy -> riesgo %.3f%% -> %.3f%% (0.5x)",
                                 sym, perdidas_seg, riesgo_antes, riesgo_pct)
                    tope_min_pct = riesgo_pct if escalado_racha else s.riesgo_pct     # antes del recorte: no debe quitar operaciones
                    if getattr(s, "vol_recorte", True) and dep.get("familia") in volatilidad.FAMILIAS:
                        w_vol = _peso_volatilidad(mt, sym)
                        if w_vol < 1.0:
                            riesgo_antes, riesgo_pct = riesgo_pct, round(riesgo_pct * w_vol, 4)
                            log.info("Volatilidad %s: más agitado de lo normal -> riesgo %.3f%% -> %.3f%% (ADR-0031)",
                                     sym, riesgo_antes, riesgo_pct)
                    vol = lotes(cuenta.balance, riesgo_pct, d_sl, info.trade_tick_value, info.trade_tick_size,
                                info.volume_min, info.volume_step, info.volume_max)
                    if vol <= 0 and dep["estado"] in ("ACTIVA", "INCUBACION", "EXPERIMENTAL", "PA_ACTIVA"):
                        # si el lote calculado redondea a cero se admite el mínimo, siempre que su riesgo no pase
                        # del tope del usuario (RIESGO_PCT, máx. 0,25 %). ACTIVA incluida: una familia con MÁS
                        # evidencia no puede tener MENOS margen que una en incubación.
                        r_min = info.volume_min * d_sl / info.trade_tick_size * info.trade_tick_value
                        if r_min <= cuenta.balance * tope_min_pct / 100:
                            vol = info.volume_min
                    riesgo_usd = vol * d_sl / info.trade_tick_size * info.trade_tick_value
                    dia = mt.resumen_dia(loc.date(), simbolo=sym)     # ops de ESTE instrumento; PnL propio
                    fn_dia_cta = getattr(mt, "resumen_dia_cuenta", None)
                    dia_cta = fn_dia_cta(loc.date()) if callable(fn_dia_cta) else dia
                    # ¿nos está cerrando posiciones otro sistema? (ver MT5.cierres_ajenos_hoy)
                    ajenos = mt.cierres_ajenos_hoy(loc.date())
                    if len(ajenos) >= 2 and est.d.get("aviso_ajenos") != str(loc.date()):
                        est["aviso_ajenos"] = str(loc.date())      # __setitem__ ya persiste
                        quien = ", ".join(sorted({o["cerrada_por"] for o in ajenos}))
                        tg.enviar(f"⛔ Otro sistema ha cerrado {len(ajenos)} posiciones de la Mesa hoy ({quien}). "
                                  f"Se deja de abrir: con un cierre forzado en ganancia DON pasa de PF 1,76 a 0,04. "
                                  f"Revisa que no esté corriendo BOT_Cierre_Positivo (CLOSED.ex5) en el terminal.")
                        log.warning("Cierres ajenos hoy: %d (%s) — se bloquea la apertura", len(ajenos), quien)
                    ctx = Contexto(modo=s.modo, cuenta_demo=demo, pausado=bool(est["pausado"]), confianza=dec.confianza,
                                   spread_usd=spread, posiciones_propias=len(mt.posiciones_propias()),
                                   ops_hoy=dia["ops_hoy"], pnl_hoy=dia_cta["pnl_hoy"],
                                   balance_inicio_dia=dia_cta["balance_inicio_dia"], tiene_sl_tp=d_sl > 0 and d_tp > 0,
                                   posiciones_globales=len(mt.posiciones_propias_todas()),
                                   ops_hoy_global=mt.resumen_dia(loc.date())["ops_hoy"],
                                   perdidas_seguidas_hoy=perdidas_seg,
                                   perdidas_simbolo_hoy=(int(mt.perdidas_simbolo_hoy(loc.date(), sym)) if callable(getattr(mt, "perdidas_simbolo_hoy", None)) else 0),
                                   cierres_ajenos_hoy=len(ajenos),
                                   riesgo_abierto_usd=mt.riesgo_abierto_usd(), riesgo_nuevo_usd=riesgo_usd,
                                   dist_sl=d_sl)
                    lim = limites(s, cap, sym)
                    if dep.get("familia") == "PA":       # solo BTCUSD y solo PA: 2 posiciones, 6 operaciones/día
                        lim = limites_pa(lim, s.modo)
                    # Anti-entrada tardía (todas las estrategias): una señal solo se ejecuta joven y sin que el
                    # movimiento ya haya ocurrido. Va antes que los filtros duros: es la condición más decisiva.
                    sen = _senal_de(origen, sym, dec.accion, h1, e2 if origen == "F2" else None, fila, r)
                    # Las velas OHLC de MT5 son BID: comparar BID vivo contra precio_nace (BID)
                    # evita contar el spread del broker como "movimiento ya hecho" en COMPRAS
                    # (ej. ETHUSD spread 2.5 / ATR 6.4 = +0.39 ATR > 0.25 ATR sin moverse 1 tick).
                    px_senal_vivo = float(r.precio)
                    if hasattr(mt, "tick"):
                        try:
                            tk_sen = mt.tick()
                            px_cand = float(tk_sen.bid)
                            if px_cand > 0:
                                px_senal_vivo = px_cand
                        except Exception:
                            pass
                    ver = sn.revisar(est, s, sen, px_senal_vivo, ahora, segundos_ciclo(s), anotar=not simulacro)
                    fila.update(senal_edad_min=round(ver.edad_min, 1), senal_mov_atr=round(ver.mov_atr, 2))
                    ok, motivo = (puede_operar(ctx, lim) if ver.ok else (False, ver.motivo))
                    if ok:
                        conflicto = _conflicto_posicion_abierta(mt, lado, s, simbolo=sym, est=est, familia=dep.get("familia"))
                        if conflicto:
                            ok, motivo = False, conflicto
                    if ok:
                        fn_riesgo_cta = getattr(mt, "riesgo_abierto_cuenta_usd", None)
                        riesgo_cta_usd = (fn_riesgo_cta(getattr(s, "riesgo_pct", 0.25))
                                          if callable(fn_riesgo_cta) else ctx.riesgo_abierto_usd)
                        base_cta = float(getattr(cuenta, "equity", 0.0) or getattr(cuenta, "balance", 0.0) or 0.0)
                        ok_rcta, mot_rcta = verificar_riesgo_abierto_cuenta(
                            riesgo_cta_usd,
                            riesgo_usd,
                            base_cta,
                            float(getattr(s, "max_riesgo_abierto_cuenta_pct", 0.75)),
                        )
                        if not ok_rcta:
                            ok, motivo = False, mot_rcta
                    if ok and dep["estado"] == "SOLO_ANALIZA":
                        ok, motivo = False, "solo analiza: sin estrategia validada para este instrumento"
                    if ok and vol <= 0:
                        ok, motivo = False, "el lote mínimo excede el riesgo permitido"
                    if ok and not simulacro and hasattr(mt, "tick"):
                        try:
                            tk_vivo = mt.tick()
                            ask_v = float(getattr(tk_vivo, "ask", 0.0) or 0.0)
                            bid_v = float(getattr(tk_vivo, "bid", 0.0) or 0.0)
                            px_vivo = ask_v if lado > 0 else bid_v
                            spread_vivo = (ask_v - bid_v) if (ask_v > 0 and bid_v > 0 and ask_v >= bid_v) else float(spread or 0.0)
                            max_desv_r = float(getattr(s, "max_desviacion_r", agil.MAX_SALTO_EJECUCION_R))
                            if dep.get("familia") == agil.FAMILIA:
                                agil_tope = float(getattr(s, "agil_max_salto_ejecucion_r", max_desv_r))
                                if agil_tope != agil.MAX_SALTO_EJECUCION_R:
                                    max_desv_r = agil_tope
                            ok_salto, mot_salto = agil.verificar_anti_salto_ejecucion(
                                lado,
                                float(dec.entrada),
                                px_vivo,
                                float(d_sl),
                                max_salto_r=max_desv_r,
                                spread_usd=spread_vivo,
                            )
                            if not ok_salto:
                                ok, motivo = False, mot_salto
                                log.warning("%s %s: bloqueada por %s", dep.get("familia", "MESA"), sym, mot_salto)
                        except Exception as e:
                            log.debug("%s %s: sin tick para anti-slippage: %s", dep.get("familia", "MESA"), sym, str(e)[:120])
                    if ok and es_sweep and not simulacro:
                        try:
                            tk_sw = mt.tick()
                            bid_sw, ask_sw = float(tk_sw.bid), float(tk_sw.ask)
                            nuevo_sl_sw = sweep.ajustar_ejecucion(lado, float(dec.sl), bid_sw, ask_sw)
                            sp_sw = max(0.0, ask_sw - bid_sw)
                            if bid_sw <= 0 or ask_sw <= 0 or not (nuevo_sl_sw > max(sp_sw * 1.5, 1e-9)):
                                ok, motivo = False, "SWEEP_M15 invalidada: precio ejecutable demasiado cerca del SL estructural"
                            else:
                                if nuevo_sl_sw > d_sl:
                                    import math
                                    paso_sw = float(info.volume_step)
                                    vol_sw = math.floor((vol * d_sl / nuevo_sl_sw) / paso_sw + 1e-9) * paso_sw
                                    vol_sw = round(vol_sw, 8)
                                    if vol_sw < float(info.volume_min):
                                        riesgo_min_sw = float(info.volume_min) * nuevo_sl_sw / info.trade_tick_size * info.trade_tick_value
                                        riesgo_lim_sw = max(riesgo_usd, cuenta.balance * riesgo_pct / 100.0)
                                        if riesgo_min_sw <= riesgo_lim_sw + 1e-9:
                                            vol_sw = float(info.volume_min)
                                        else:
                                            ok, motivo = False, "SWEEP_M15: el lote mínimo excede el riesgo permitido"
                                    vol = vol_sw
                                d_sl = nuevo_sl_sw
                                d_tp = sweep.TP_R * d_sl
                                riesgo_usd = vol * d_sl / info.trade_tick_size * info.trade_tick_value
                        except Exception as e:
                            ok, motivo = False, f"SWEEP_M15: no se pudo verificar el SL estructural ({str(e)[:80]})"
                    if simulacro:
                        ok, motivo = False, "simulacro desde el panel (no opera)"
                    ejecucion = f"NO ejecutada ({motivo})"
                    alerta_estrategia_enviada = False
                    msg_id_est = None
                    if ok:
                        try:
                            res = mt.abrir(lado, vol, d_sl, d_tp,
                                           comentario=("mesa_consenso" if dep.get("familia") == consenso.FAMILIA else
                                                       f"mesa_pa_{fila.get('pa_patron', '')}" if dep.get("familia") == "PA" else
                                                       "mesa_don" if dep.get("familia") == "DON" else
                                                       "mesa_dia" if dep.get("familia") == diaria.FAMILIA else
                                                       "mesa_lh" if dep.get("familia") == "LH" else (sweep.COMENTARIO if es_sweep else "mesa_agil") if dep.get("familia") == agil.FAMILIA else "mesa_mom" if dep.get("familia") == mom.FAMILIA else "mesa_orb" if dep.get("familia") == orb_gold.FAMILIA else "mesa_sqz" if dep.get("familia") == sqz.FAMILIA else "mesa_btc"))
                            fila.update(ticket=res["ticket"], ejecutada=True)
                            instancia.registrar(est, res["ticket"])
                            # una señal = una operación: esta firma no vuelve a abrir nada (aunque no haya cupos)
                            sn.marcar_ejecutada(est, sen, res["ticket"], anotar=not simulacro)
                            if dep.get("familia") == "PA":
                                ab = dict(est.d.get("pa_abiertas", {}))
                                ab[str(res["ticket"])] = {"patron": fila.get("pa_patron"), "entrada": res["precio"], "sl": res["sl"],
                                                          "tp": res["tp"], "riesgo_usd": round(riesgo_usd, 2), "lado": lado,
                                                          "t": ahora.isoformat()}
                                est["pa_abiertas"] = ab
                                msg_id_est = tg.enviar(formatear_alerta_telegram_operacion(
                                    sym, lado, res["precio"], res["sl"], tp=res["tp"], digitos=dg,
                                    fuente=f"Motor: PA ({fila.get('pa_patron', '')}) · Ticket #{res['ticket']} · Riesgo {riesgo_usd:.2f} USD",
                                ))
                                alerta_estrategia_enviada = True
                            if dep.get("familia") == "DON":
                                ab = dict(est.d.get("don_abiertas", {}))
                                ab[str(res["ticket"])] = {"entrada": res["precio"], "atr": round(r.atr, 8),
                                                          "pico": res["precio"], "t": ahora.isoformat()}
                                est["don_abiertas"] = ab
                                msg_id_est = tg.enviar(formatear_alerta_telegram_operacion(
                                    sym, dec.accion, res["precio"], res["sl"], tp=res.get("tp"), digitos=dg,
                                    fuente=f"Motor: DON (trailing {don.params_desplegados().trail_atr:g} ATR) · Ticket #{res['ticket']} · Riesgo {riesgo_usd:.2f} USD",
                                ))
                                alerta_estrategia_enviada = True
                            if dep.get("familia") == diaria.FAMILIA:
                                ab = dict(est.d.get("dia_abiertas", {}))
                                ab[str(res["ticket"])] = {"entrada": res["precio"], "atr": round(r.atr, 8),
                                                          "extremo": res["precio"], "lado": lado,
                                                          "t": ahora.isoformat()}
                                est["dia_abiertas"] = ab
                                msg_id_est = tg.enviar(formatear_alerta_telegram_operacion(
                                    sym, dec.accion, res["precio"], res["sl"], tp=res.get("tp"), digitos=dg,
                                    fuente=f"Motor: DIA (trailing {diaria.params_desplegados(sym).trail_atr:g} ATR) · Ticket #{res['ticket']} · Riesgo {riesgo_usd:.2f} USD",
                                ))
                                alerta_estrategia_enviada = True
                            if dep.get("familia") == agil.FAMILIA:
                                with est._lock:
                                    ab = dict(est.d.get("agil_abiertas", {}))
                                    ab[str(res["ticket"])] = {
                                        "simbolo": sym, "patron": fila.get("agil_patron", ""),
                                        "regimen": fila.get("agil_regimen", ""), "calidad": fila.get("agil_calidad", ""),
                                        "riesgo_pct": round(riesgo_pct, 4),
                                        "entrada": float(res["precio"]), "sl_inicial": float(res["sl"]),
                                        "tp_inicial": float(res["tp"]), "volumen_inicial": float(res.get("volumen", vol)),
                                        "lado": int(lado), "t": ahora.isoformat(), "parcial_tomado": False,
                                        "derisk_aplicado": False,
                                        "atr_h1": float(fila.get("agil_atr_h1") or 0.0),
                                        "max_precio": float(res["precio"]),
                                        "perfil": ("h1_golazo" if (str(sym).upper() in {s.upper() for s in agil.PERFIL_H1_SIMBOLOS} and float(fila.get("agil_atr_h1") or 0.0) > 0) else "m15"),
                                    }
                                    if es_sweep:
                                        ab[str(res["ticket"])].update(
                                            perfil=sweep.PERFIL,
                                            atr_m15=float(fila.get("agil_atr") or 0.0),
                                            senal_t=str(fila.get("agil_t") or ""),
                                            be_activo=False,
                                        )
                                    est["agil_abiertas"] = ab
                                msg_id_est = tg.enviar(formatear_alerta_telegram_operacion(
                                    sym, dec.accion, res["precio"], res["sl"], tp=res["tp"], digitos=dg,
                                    fuente=f"Motor: AGIL ({fila.get('agil_patron', '')}) · Ticket #{res['ticket']} · Riesgo {riesgo_usd:.2f} USD",
                                ))
                                alerta_estrategia_enviada = True
                            if dep.get("familia") == mom.FAMILIA:
                                p_mom = mom.ParamsMOM()
                                with est._lock:
                                    ab = dict(est.d.get("mom_abiertas", {}))
                                    ab[str(res["ticket"])] = {
                                        "simbolo": sym,
                                        "familia": mom.FAMILIA,
                                        "lado": int(lado),
                                        "entrada": float(res["precio"]),
                                        "sl_inicial": float(res["sl"]),
                                        "tp_inicial": float(res["tp"]),
                                        "atr_entrada": float(fila.get("mom_atr") or r.atr),
                                        "dist_sl": float(d_sl),
                                        "mejor_precio": float(res["precio"]),
                                        "be_activo": False,
                                        "ts_entrada": ahora.isoformat(),
                                        "t": ahora.isoformat(),
                                        "riesgo_pct": round(riesgo_pct, 4),
                                    }
                                    est["mom_abiertas"] = ab
                                msg_id_est = tg.enviar(formatear_alerta_telegram_operacion(
                                    sym, dec.accion, res["precio"], res["sl"], tp=res["tp"], digitos=dg,
                                    fuente=f"Motor: MOM_H1 · Ticket #{res['ticket']} · Riesgo {riesgo_usd:.2f} USD",
                                ))
                                alerta_estrategia_enviada = True
                            if dep.get("familia") == orb_gold.FAMILIA:
                                p_orb = orb_gold.ParamsORB()
                                with est._lock:
                                    ab = dict(est.d.get("orb_abiertas", {}))
                                    ab[str(res["ticket"])] = {
                                        "simbolo": sym,
                                        "familia": orb_gold.FAMILIA,
                                        "lado": int(lado),
                                        "entrada": float(res["precio"]),
                                        "sl_inicial": float(res["sl"]),
                                        "tp_inicial": float(res["tp"]),
                                        "atr_entrada": float(fila.get("orb_atr") or r.atr),
                                        "dist_sl": float(d_sl),
                                        "mejor_precio": float(res["precio"]),
                                        "be_activo": False,
                                        "ts_entrada": ahora.isoformat(),
                                        "t": ahora.isoformat(),
                                        "riesgo_pct": round(riesgo_pct, 4),
                                    }
                                    est["orb_abiertas"] = ab
                                msg_id_est = tg.enviar(formatear_alerta_telegram_operacion(
                                    sym, dec.accion, res["precio"], res["sl"], tp=res["tp"], digitos=dg,
                                    fuente=f"Motor: ORB_LON_GOLD · Ticket #{res['ticket']} · Riesgo {riesgo_usd:.2f} USD",
                                ))
                                alerta_estrategia_enviada = True
                            if dep.get("familia") == sqz.FAMILIA:
                                p_sqz = sqz.ParamsSQZ()
                                with est._lock:
                                    ab = dict(est.d.get("sqz_abiertas", {}))
                                    ab[str(res["ticket"])] = {
                                        "simbolo": sym,
                                        "familia": sqz.FAMILIA,
                                        "lado": int(lado),
                                        "entrada": float(res["precio"]),
                                        "sl_inicial": float(res["sl"]),
                                        "tp_inicial": float(res["tp"]),
                                        "atr_entrada": float(fila.get("sqz_atr") or r.atr),
                                        "dist_sl": float(d_sl),
                                        "mejor_precio": float(res["precio"]),
                                        "be_activo": False,
                                        "ts_entrada": ahora.isoformat(),
                                        "t": ahora.isoformat(),
                                        "riesgo_pct": round(riesgo_pct, 4),
                                    }
                                    est["sqz_abiertas"] = ab
                                msg_id_est = tg.enviar(formatear_alerta_telegram_operacion(
                                    sym, dec.accion, res["precio"], res["sl"], tp=res["tp"], digitos=dg,
                                    fuente=f"Motor: SQUEEZE_H1 · Ticket #{res['ticket']} · Riesgo {riesgo_usd:.2f} USD",
                                ))
                                alerta_estrategia_enviada = True
                            if dep.get("familia") == consenso.FAMILIA:
                                cu = dict(est.d.get("consenso_ultima", {}))
                                cu[sym] = ahora.isoformat()
                                est["consenso_ultima"] = cu
                            elif dep.get("familia") == "F2":
                                ent = dict(est.d.get("f2_entrada", {}))
                                ent[sym] = str(e2.dia)
                                est["f2_entrada"] = ent
                                with est._lock:
                                    ab_f2 = dict(est.d.get("f2_abiertas", {}))
                                    ab_f2[str(res["ticket"])] = {"simbolo": sym, "t": ahora.isoformat()}
                                    est["f2_abiertas"] = ab_f2
                            ejecucion = (f"ORDEN ABIERTA {sym} ticket {res['ticket']} @ {n(res['precio'])} "
                                         f"SL {n(res['sl'])} TP {n(res['tp'])}")
                        except MT5Error as e:
                            motivo, ejecucion = str(e), f"ERROR al abrir: {e}"
                    if ver.ok and not fila.get("ejecutada") and not simulacro:
                        # cupo lleno, enfriamiento, spread, veto, lote o error al abrir: la señal gastó su turno
                        sn.quemar(est, sym, motivo)
                    fila.update(volumen=vol, riesgo_usd=round(riesgo_usd, 2), motivo_ejecucion=motivo)
                    if not simulacro:
                        clave_av = f"{dec.accion}|{h4.index[-1]}"
                        _, fila["motivo_ejecucion"] = notificar_senal_ejecutada(
                            ejecutada=bool(fila.get("ejecutada")),
                            alerta_estrategia_enviada=alerta_estrategia_enviada,
                            msg_id_est=msg_id_est,
                            tg=tg,
                            est=est,
                            sym=sym,
                            clave_av=clave_av,
                            motivo=motivo,
                            dec=dec,
                            riesgo_usd=riesgo_usd,
                            vol=vol,
                            modo=s.modo,
                            ejecucion=ejecucion,
                            noticias=inf_n.resumen,
                            sentimiento=inf_s.resumen,
                            digitos=dg,
                        )
                    b["estado_final"] = "alerta"
                    b["tipo_alerta"], b["causa"] = "senal", f"{dec.accion} {sym}: {ejecucion}"
            elif hubo:
                # hubo señal y algo la tumbó (spread, tendencia, R:R, noticia, LLM, confianza). También gasta
                # su turno: si no, al levantarse el veto volvería a verse como nueva y entraría tarde.
                sen = _senal_de(origen, sym, accion_prop, h1, e2 if origen == "F2" else None, fila, r)
                ver = sn.revisar(est, s, sen, r.precio, ahora, segundos_ciclo(s), anotar=not simulacro)
                fila.update(senal_edad_min=round(ver.edad_min, 1), senal_mov_atr=round(ver.mov_atr, 2))
                vetos = "; ".join(dec.vetos) or dec.motivo[:80] or "sin confianza"
                if inf_n.alto_impacto and any("noticia" in v for v in dec.vetos) and inf_n.motivo_impacto:
                    vetos = f"{vetos} [{inf_n.motivo_impacto[:100]}]"
                if not simulacro:
                    sn.quemar(est, sym, f"vetada al nacer: {vetos}")
                fila["motivo_ejecucion"] = (ver.motivo if not ver.ok else
                                            f"descartada (edad {ver.edad_min:.1f} min / "
                                            f"movimiento {ver.mov_atr:+.2f} ATR) — vetada al nacer: {vetos}")
            else:
                fila["motivo_ejecucion"] = "ESPERAR"
            b["resumen"] = f"{dec.accion} · confianza {dec.confianza}" + (f" · {ejecucion}" if ejecucion != "—" else "")
            b["lineas"] = [f"Confianza reglas {dec.confianza_det} → final {dec.confianza} (mín. {min_confianza_de(s, sym)})",
                           f"LLM: {dec.llm}", f"Modo {s.modo}{' (PAUSADO)' if est['pausado'] else ''}"
                           + (" · SIMULACRO" if simulacro else "")]
            b["datos"] = {"accion": dec.accion, "confianza": dec.confianza, "confianza_det": dec.confianza_det,
                          "min_confianza": min_confianza_de(s, sym), "llm": dec.llm, "motivo": dec.motivo,
                          "vetos": list(dec.vetos), "entrada": round(dec.entrada, dg), "sl": round(dec.sl, dg),
                          "tp": round(dec.tp, dg), "rr": dec.rr, "simbolo": sym, "ejecucion": ejecucion, "simulacro": simulacro,
                          "pausado": bool(est["pausado"])}
            if dec.accion != "ESPERAR":
                b["lineas"].insert(0, f"Entrada {n(dec.entrada)} | SL {n(dec.sl)} | TP {n(dec.tp)} | R:R {dec.rr}")
                b["lineas"].append(ejecucion)
    except Exception as e:
        bit.terminar(error=str(e)[:300])
        raise

    bit.terminar(decision={k: fila.get(k) for k in ("accion", "confianza", "confianza_det", "entrada", "sl", "tp", "rr",
                                                     "precio", "ejecutada", "ticket", "motivo_ejecucion", "ts_local",
                                                     "motivo", "vetos", "simbolo")})
    if _anotar_en_csv(s, sym, fila, ahora, simulacro):
        registrar(s.data_dir / "decisiones.csv", fila)
    log.info("Ciclo %s %s%s: %s conf=%s (det %s) spread=%g vetos=%s | %s", loc.strftime("%Y-%m-%d %H:%M"), sym,
             " [simulacro]" if simulacro else "", dec.accion, dec.confianza, dec.confianza_det, spread, dec.vetos,
             fila["motivo_ejecucion"])
    return fila


_ULTIMA_FILA: dict[str, tuple[datetime, str]] = {}
CSV_ESPERAR_SEG = 300


def _anotar_en_csv(s, sym: str, fila: dict, ahora: datetime, simulacro: bool) -> bool:
    """Ciclos de segundos: una señal, un cambio de motivo o una ejecución se anotan siempre;
    un ESPERAR idéntico al anterior, como mucho cada 5 min (evita ~11.000 filas/día iguales)."""
    if simulacro or segundos_ciclo(s) >= 60:
        return True
    firma = f"{fila.get('accion')}|{fila.get('motivo')}|{fila.get('ejecutada')}|{fila.get('pa')}"
    prev = _ULTIMA_FILA.get(sym)
    if fila.get("accion") == "ESPERAR" and prev and prev[1] == firma and (ahora - prev[0]).total_seconds() < CSV_ESPERAR_SEG:
        return False
    _ULTIMA_FILA[sym] = (ahora, firma)
    return True


def _utc(ts, mas: timedelta | None = None) -> datetime:
    """Marca de tiempo de una VELA pasada a UTC. El índice de `mt.velas()` viene en hora de SERVIDOR naive
    (Europe/Athens, UTC+2/+3): tomarlo por UTC restaba 2-3 h a la edad de la señal y dejaba la ventana de F2
    abierta 3-4 h en vez de 1. El desplazamiento se suma YA en UTC, que evita las horas ambiguas del cambio."""
    t = ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts
    srv = datetime(t.year, t.month, t.day, t.hour, t.minute, t.second, tzinfo=TZ_SERVER)
    u = datetime.fromtimestamp(srv.timestamp(), tz=timezone.utc)
    return u + mas if mas else u


def _senal_de(origen: str, sym: str, accion: str, h1, e2, fila: dict, r) -> sn.Senal:
    """Identidad y reloj de la señal según su familia (ver mesa/senal.py).

    Todas se fechan por SU VELA, no por el primer ciclo que las vio: así ni un veto que dura media hora ni un
    reinicio del servicio resucitan una señal vieja con edad 0.
      PA:       la vela M5 que confirmó (se entra en la siguiente, no más tarde), ATR14 M15;
      F2:       el cierre del día, ATR22 D1;
      consenso: el cierre de la vela H1, ATR H1."""
    if origen == agil.FAMILIA and fila.get("agil_t"):
        return sn.Senal(sym, origen, accion, f"{fila.get('agil_patron')}|{fila.get('agil_t')}",
                        float(fila.get("agil_atr") or r.atr),
                        nace_en=_utc(datetime.fromisoformat(fila["agil_t"]), timedelta(minutes=15)),
                        precio_nace=float(fila.get("agil_precio") or r.precio), vela_seg=15 * 60)
    if origen == "PA" and fila.get("pa_confirm"):
        return sn.Senal(sym, origen, accion, f"{fila.get('pa_patron')}|{fila.get('pa_t')}",
                        float(fila.get("pa_atr") or r.atr),
                        nace_en=_utc(datetime.fromisoformat(fila["pa_confirm"]), timedelta(minutes=5)),
                        precio_nace=float(fila.get("pa_precio") or r.precio), vela_seg=5 * 60)
    if origen == mom.FAMILIA and fila.get("mom_t"):
        return sn.Senal(sym, origen, accion, str(fila["mom_t"]),
                        float(fila.get("mom_atr") or r.atr),
                        nace_en=_utc(h1.index[-1], timedelta(hours=1)),
                        precio_nace=float(h1.close.iloc[-1]), vela_seg=3600)
    if origen == orb_gold.FAMILIA and fila.get("orb_t"):
        return sn.Senal(sym, origen, accion, str(fila["orb_t"]),
                        float(fila.get("orb_atr") or r.atr),
                        nace_en=_utc(h1.index[-1], timedelta(hours=1)),
                        precio_nace=float(h1.close.iloc[-1]), vela_seg=3600)
    if origen == sqz.FAMILIA and fila.get("sqz_t"):
        return sn.Senal(sym, origen, accion, str(fila["sqz_t"]),
                        float(fila.get("sqz_atr") or r.atr),
                        nace_en=_utc(h1.index[-1], timedelta(hours=1)),
                        precio_nace=float(h1.close.iloc[-1]), vela_seg=3600)
    if origen == "F2" and e2 is not None:
        return sn.Senal(sym, origen, accion, str(e2.dia), float(e2.atr),
                        nace_en=_utc(e2.dia, timedelta(days=1)), precio_nace=float(e2.cierre),
                        vela_seg=24 * 3600)
    return sn.Senal(sym, origen, accion, str(h1.index[-1]), float(r.atr),
                    nace_en=_utc(h1.index[-1], timedelta(hours=1)), precio_nace=float(h1.close.iloc[-1]),
                    vela_seg=3600)


def _propuesta_f2(e2: "f2.EstadoF2", r, g, est: Estado, sym: str) -> Propuesta:
    lado = e2.senal
    if lado == 0:
        return Propuesta("ESPERAR", confianza=0, motivos=[f"sin gatillo: {e2.motivo()}"], radar=r, graficos=g)
    if not e2.vigente:
        return Propuesta("ESPERAR", confianza=0, motivos=[
            f"señal del día {e2.dia.date()} caducada: {e2.motivo()}, pero ya pasaron {e2.velas_desde_cierre} velas H1 "
            f"desde el cierre (máx. {f2.MAX_RETRASO_H1}); entrar ahora sería a otro precio"], radar=r, graficos=g)
    if est.d.get("f2_entrada", {}).get(sym) == str(e2.dia):
        return Propuesta("ESPERAR", confianza=0, motivos=[f"la señal del día {e2.dia.date()} ya se operó"], radar=r, graficos=g)
    entrada = r.precio
    return Propuesta("COMPRA" if lado > 0 else "VENTA", entrada, entrada - lado * f2.SL_ATR * e2.atr,
                     entrada + lado * f2.TP_ATR * e2.atr, f2.CONFIANZA, f2.TP_ATR / f2.SL_ATR,
                     [f"F2: {e2.motivo()}", f"stop chandelier {f2.SL_ATR:g} ATR22 D1 ({e2.atr:,.5g}), TP seguridad {f2.TP_ATR:g} ATR"],
                     [], r, g)


FAMILIAS_SIN_VETO_DE_TENDENCIA = ("F2", "DON", consenso.FAMILIA, agil.FAMILIA, mom.FAMILIA, orb_gold.FAMILIA, sqz.FAMILIA)
# GOLD reactivado en AGIL solo con PULLBACK_M15 bidireccional (ver AGIL_SOLO_PULLBACK_SIMBOLOS y research/gold_lab/).
AGIL_SIMBOLOS_DESACTIVADOS: tuple[str, ...] = ("ETHUSD", "EURUSD")   # ADR-0029 y ADR-0030; lo ya abierto se sigue gestionando


def veta_tendencia(origen: str) -> bool:
    """¿Le aplica a esta familia el veto por ir contra la tendencia H4/D1?

    F2 y el consenso nunca lo llevaron: su lógica ya mira la tendencia, y aplicarlo encima la
    contaría dos veces.

    DON sale el 17-dic-2026 (decisión del usuario; ADR-0023). Lo llevaba porque el ADR-0019 lo había
    medido inocuo —1,2 % de señales tumbadas, 0,0 R— y resultó que esa medición replicaba
    `strategy._tendencia` en vez de llamarla, con el cierre H1 en lugar del cierre de la vela H4/D1.
    El veto REAL tumba el 6,0 % de las señales y cuesta 64,9 R de cartera sobre 10-25 años: 874,0 R
    sin él frente a 809,1 R con él. Quitarlo restituye la estrategia de 24 años, que se validó sin
    ningún veto.

    Se destapó porque el veto mató la segunda señal de DON en vivo —US100Cash, 17-dic, R:R 7,85— y la
    fórmula de la investigación decía que no la tocaría. `tests/test_veto_tendencia_replica_el_vivo.py`
    ata ahora las dos implementaciones para que no vuelva a divergir en silencio."""
    return origen not in FAMILIAS_SIN_VETO_DE_TENDENCIA


FAMILIAS_SIN_VETO_DE_NOTICIAS = ("DON",)


def veta_noticia(origen: str, alto_impacto: bool) -> bool:
    """¿Le aplica a esta familia el veto por noticia de alto impacto?

    DON no (17-dic-2026, decisión del usuario; ADR-0019). DON se validó en 24 años SIN ningún veto;
    el de noticias se le añadió en vivo, nunca se midió —grado S— y mató 1 de 1 señales: la ruptura
    de GOLD del 9-dic-2026, R:R 7,85 y 0,3 minutos de edad. No es un filtro medido que se afloja, es
    una modificación no medida que se retira: la carga de la prueba la tiene el filtro añadido, no la
    estrategia de 24 años. El veto de TENDENCIA sí se queda en DON, que ese sí está medido (0,0 R de
    efecto en cartera sobre 1.427 operaciones).

    Vive aquí y no dentro de `esceptico` a propósito: `esceptico` no sabe de familias, y la línea que
    decidía esto en `_ciclo` no la cubría ninguna prueba. Ver tests/test_veto_noticias_don.py."""
    return bool(alto_impacto) and aplica_veto_noticia(origen)


def aplica_veto_noticia(origen: str) -> bool:
    """La política sola, sin el dato: ¿a esta familia le aplicaría el veto de noticias?

    Separada de `veta_noticia` porque el Jefe necesita la POLÍTICA (para pasársela al Escéptico que
    corre dentro) y el ciclo necesita la DECISIÓN (política + si hay noticia ahora mismo)."""
    return origen not in FAMILIAS_SIN_VETO_DE_NOTICIAS


def _peso_volatilidad(mt: MT5, sym: str) -> float:
    """Recorte por volatilidad (0,5 a 1). Si no hay velas diarias se opera con el riesgo de siempre."""
    try:
        return volatilidad.peso(mt.velas("D1", volatilidad.VELAS_D1)["close"])
    except Exception as e:
        log.warning("Volatilidad %s: sin velas D1, no se recorta: %s", sym, str(e)[:120])
        return 1.0


def don_despliegue(sym: str) -> dict:
    """Despliegue de la familia DON para un instrumento, o SOMBRA si no le toca."""
    d = don.despliegue()
    if sym not in (d.get("simbolos") or []):
        return {"estado": "SOMBRA", "familia": "DON", "riesgo_pct": 0.0}
    return {**d, "familia": "DON"}


def _don_en_esceptico(s, mt: MT5, est: Estado, h1, prop, origen, gatillo, fila: dict, simulacro=False):
    """Ruptura Donchian 200 H1, solo compras, con trailing. F2 y PA tienen prioridad si ya dieron señal."""
    dep = don_despliegue(mt.symbol)
    if dep["estado"] not in don.ESTADOS_OPERA:
        return prop, origen, gatillo
    p = don.params_desplegados(mt.symbol)
    usadas = set(est.d.get("don_usadas", []))
    try:
        # Oro mide el régimen en DÍAS (params_por_simbolo), así que necesita velas D1. El ciclo ya
        # las trae; se piden aparte solo si hacen falta más de las que trae, para no encarecer a los
        # instrumentos que no lo usan.
        d1 = mt.velas("D1", max(p.regimen_dias + 60, VENTANA["D1"])) if p.regimen_dias else None
        sig, mot = don.evaluar(h1, p, usadas, d1)
    except Exception as e:                                   # DON nunca tumba el ciclo
        fila["don"] = f"error: {str(e)[:70]}"
        log.warning("DON %s falló: %s", mt.symbol, str(e)[:160])
        return prop, origen, gatillo
    if sig is None:
        fila["don"] = f"{dep['estado']}: {mot}"
        return prop, origen, gatillo
    if not simulacro:
        est["don_usadas"] = (list(usadas) + [str(sig.t)])[-400:]
    if prop.accion != "ESPERAR":
        fila["don"] = f"{dep['estado']}: {mot} (otra familia tiene prioridad)"
        return prop, origen, gatillo
    fila["don"] = f"{dep['estado']}: COMPRA · {sig.motivo}"
    nueva = Propuesta("COMPRA", sig.entrada, sig.stop, sig.tp, confianza=max(s.min_confianza, 80),
                      rr=round(abs(sig.tp - sig.entrada) / abs(sig.entrada - sig.stop), 2),
                      radar=prop.radar, graficos=prop.graficos, motivos=[f"DON: {sig.motivo}"])
    return nueva, "DON", f"ruptura Donchian {p.donchian_n} H1"


# Comentarios con los que la Mesa marca cada familia al abrir (ver la llamada a `abrir`).
FAMILIAS_COMENTARIO = ("mesa_consenso", "mesa_pa", "mesa_don", "mesa_lh", "mesa_dia", "mesa_agil", "mesa_mom", "mesa_orb", "mesa_sqz", "mesa_btc")


def _de_otra_familia(pos, propia: str = "mesa_don") -> bool:
    """¿El comment declara EXPLÍCITAMENTE otra familia de la Mesa?

    Solo sirve para descartar, nunca para reconocer: un comment vacío, truncado o reescrito por el
    bróker no dice nada sobre de quién es la posición, y tratarlo como «no es mía» fue el fallo que
    dejaba posiciones sin gestión. Quién es nuestro lo dice nuestro propio registro (`*_abiertas`)."""
    c = str(getattr(pos, "comment", "") or "")
    return any(c.startswith(f) for f in FAMILIAS_COMENTARIO if not f.startswith(propia))


def gestionar_don(s, mt: MT5, est: Estado, ahora: datetime) -> None:
    """Posiciones DON: trailing ATR sobre el máximo alcanzado y salida por tiempo a `max_velas`."""
    abiertas = dict(est.d.get("don_abiertas", {}))
    # `posiciones_propias()` filtra por el instrumento del ciclo, y `don_abiertas` es GLOBAL. Con la
    # versión acotada, gestionar el ciclo de BTCUSD borraba del estado las entradas de GOLD y ETHUSD
    # —las daba por muertas porque no las veía— y esas posiciones se quedaban sin trailing y sin
    # salida por tiempo para siempre. Solo sobrevivía la del último instrumento del ciclo.
    # No se había visto nunca porque DON no ha abierto una sola operación desde que es ACTIVA, y su
    # única prueba leía el texto de esta función en vez de ejecutarla.
    # Y la familia NO se decide por el comment: lo escribe el bróker. MT5 lo trunca a 30 caracteres al
    # enviar la orden y el servidor puede reescribirlo (cierre parcial, rollover, un "[sl ...]" al tocar
    # el stop). Con `comment.startswith("mesa_don")` mandando, una posición repintada salía de `vivas`,
    # el bucle final la borraba de `don_abiertas` y se quedaba sin trailing y sin salida por tiempo para
    # siempre. La fuente de verdad es `don_abiertas`: lo escribimos NOSOTROS con el ticket que devuelve
    # MT5 al abrir. El comment solo se usa para DESCARTAR lo que se declara de otra familia.
    propias = {str(x.ticket): x for x in mt.posiciones_propias_todas()}
    vivas = {tk: x for tk, x in propias.items() if tk in abiertas and not _de_otra_familia(x)}
    for tk, x in vivas.items():
        info = abiertas[tk]
        p = don.params_desplegados(getattr(x, "symbol", None))   # cada posición, el canal de SU instrumento
        t_ab = datetime.fromisoformat(info["t"])
        if (ahora - t_ab).total_seconds() >= p.max_velas * 3600:
            mt.para(getattr(x, "symbol", mt.symbol)).cerrar(x)
            log.info("DON: #%s %s cerrada por tiempo (%d velas H1)", tk, getattr(x, "symbol", "?"),
                     p.max_velas)
            continue
        pico = max(float(info.get("pico", info["entrada"])), float(x.price_current))
        if pico > float(info.get("pico", 0)):
            info["pico"] = pico
            abiertas[tk] = info
            est["don_abiertas"] = abiertas
        nuevo = don.trailing(float(info["entrada"]), float(info["atr"]), pico, p)
        if nuevo > x.sl + 1e-9:
            try:
                if mt.para(getattr(x, "symbol", mt.symbol)).modificar_sl(x, nuevo) is not False:
                    log.info("DON: #%s %s trailing %s -> %s (pico %s)", tk, getattr(x, "symbol", "?"),
                             f"{x.sl:,.5g}", f"{nuevo:,.5g}", f"{pico:,.5g}")
            except MT5Error as e:
                log.warning("DON: no pude mover el stop de #%s: %s", tk, str(e)[:120])
    # Se olvida SOLO lo que ya no existe en el bróker (stop, TP, cierre manual, otro sistema). Nunca
    # por no reconocer su comment: eso era borrar una posición viva, y es irreversible.
    for tk in [k for k in abiertas if k not in propias]:
        del abiertas[tk]
    est["don_abiertas"] = abiertas


def _dia_en_esceptico(s, mt: MT5, est: Estado, prop, origen, gatillo, fila: dict, simulacro=False):
    """Familia DIA: tendencia en velas diarias, los DOS lados. DON tiene prioridad si ya dio señal.

    OJO con el nombre: el ciclo usa `dia` como variable local (mt.resumen_dia), asi que el modulo se
    importa como `diaria`. Llamarlo `dia` lo taparia dentro del ciclo y el fallo solo saltaria al
    intentar abrir una posicion.

    DON va primero a propósito: lleva el protocolo entero más el historial, y DIA nace EXPERIMENTAL.
    Cuando las dos coinciden —el 44,7 % de las veces, por el solape medido— manda DON."""
    if not diaria.opera(mt.symbol):
        return prop, origen, gatillo
    p = diaria.params_desplegados(mt.symbol)
    usadas = set(est.d.get("dia_usadas", []))
    try:
        # El ciclo trae VENTANA["H1"] = 900 velas, suficientes para DON (419) y cortas para DIA, que
        # necesita ~1.800 para la EMA50 DIARIA mas el canal de 20 dias. Con las 900 del ciclo nunca
        # habria disparado y el motivo «faltan velas» habria pasado por normal. Pide las suyas.
        sig, mot = diaria.evaluar(mt.velas("H1", diaria.VELAS_H1), p, usadas)
    except Exception as e:                                   # DIA nunca tumba el ciclo
        fila["dia"] = f"error: {str(e)[:70]}"
        log.warning("DIA %s falló: %s", mt.symbol, str(e)[:160])
        return prop, origen, gatillo
    if sig is None:
        fila["dia"] = f"{diaria.despliegue().get('estado')}: {mot}"
        return prop, origen, gatillo
    if not simulacro:
        est["dia_usadas"] = (list(usadas) + [str(sig.t.date())])[-120:]
    if prop.accion != "ESPERAR":
        fila["dia"] = f"{mot} (otra familia tiene prioridad)"
        return prop, origen, gatillo
    accion = "COMPRA" if sig.lado > 0 else "VENTA"
    fila["dia"] = f"{accion} · {sig.motivo}"
    nueva = Propuesta(accion, sig.entrada, sig.stop, sig.tp, confianza=max(s.min_confianza, 80),
                      rr=round(abs(sig.tp - sig.entrada) / abs(sig.entrada - sig.stop), 2),
                      radar=prop.radar, graficos=prop.graficos, motivos=[f"DIA: {sig.motivo}"])
    return nueva, diaria.FAMILIA, f"cierre diario fuera del canal de {p.canal_dias} días"


def gestionar_dia(s, mt: MT5, est: Estado, ahora: datetime) -> None:
    """Posiciones DIA: trailing sobre el extremo alcanzado y salida por tiempo a `max_velas`.

    A diferencia de DON, DIA opera los dos lados: para una venta el extremo es el MÍNIMO y el stop
    baja. Mezclar los dos casos en el mismo bucle es donde esto se rompería sin que nadie lo viera,
    así que el lado se lee de la posición y `diaria.trailing` lo recibe explícito."""
    abiertas = dict(est.d.get("dia_abiertas", {}))
    # Mismo criterio que `gestionar_don`: manda NUESTRO registro, no el comment del bróker. Ver la
    # nota larga allí; DIA ya opera BTCUSD y ETHUSD, así que corría el mismo riesgo.
    propias = {str(x.ticket): x for x in mt.posiciones_propias_todas()}
    vivas = {tk: x for tk, x in propias.items()
             if tk in abiertas and not _de_otra_familia(x, "mesa_dia")}
    for tk, x in vivas.items():
        info = abiertas.get(tk)
        if not info:
            continue
        p = diaria.params_desplegados(getattr(x, "symbol", None))
        t_ab = datetime.fromisoformat(info["t"])
        if (ahora - t_ab).total_seconds() >= p.max_velas * 3600:
            mt.cerrar(x)
            log.info("DIA: #%s cerrada por tiempo (%d velas H1)", tk, p.max_velas)
            continue
        lado = 1 if x.type == mt.mt5.POSITION_TYPE_BUY else -1
        prev = float(info.get("extremo", info["entrada"]))
        extremo = max(prev, float(x.price_current)) if lado > 0 else min(prev, float(x.price_current))
        if extremo != prev:
            info["extremo"] = extremo
            abiertas[tk] = info
            est["dia_abiertas"] = abiertas
        nuevo = diaria.trailing(float(info["entrada"]), float(info["atr"]), extremo, lado, p)
        mejora = (nuevo - x.sl) * lado > 1e-9      # solo si APRIETA, en el sentido que toque
        if mejora:
            try:
                if mt.modificar_sl(x, nuevo) is not False:
                    log.info("DIA: #%s trailing %s -> %s (extremo %s)", tk, f"{x.sl:,.5g}",
                             f"{nuevo:,.5g}", f"{extremo:,.5g}")
            except MT5Error as e:
                log.warning("DIA: no pude mover el stop de #%s: %s", tk, str(e)[:120])
    for tk in [k for k in abiertas if k not in propias]:   # solo lo que ya no existe en el bróker
        del abiertas[tk]
    est["dia_abiertas"] = abiertas


LH_CSV = "lh_senales.csv"
LH_COLS = ("ts_utc", "ts_local", "simbolo", "lado", "t_h4", "nivel", "extremo_barrido",
           "entrada", "stop", "tp", "r_puntos", "atr_m1", "spread", "motivo")


def _lh_en_ciclo(s, mt: MT5, est: Estado, fila: dict, ahora: datetime, sym: str, prop, origen, gatillo,
                 simulacro: bool = False):
    """Familia LH. SIEMPRE detecta y registra; OPERA solo si su despliegue está en ESTADOS_OPERA.

    En SOMBRA se comporta como un observador puro (devuelve la propuesta tal cual). En EXPERIMENTAL propone
    como cualquier otra familia, respetando la prioridad: si F2, PA o DON ya dieron señal, LH no pisa.

    Para qué: acumular muestra hacia delante (el bróker solo guarda 82 días de M1, y el protocolo pide 200
    operaciones por instrumento) y comprobar la PARIDAD —que el detector en vivo ve lo mismo que el del
    backtest sobre las mismas velas—. Si algún día pasa a EXPERIMENTAL, se engancha donde PA, no aquí."""
    dep = lh.despliegue()
    if sym not in (dep.get("simbolos") or []):
        return prop, origen, gatillo
    p = lh.params_desplegados()
    try:
        h4 = mt.velas("H4", lh.VELAS_H4)
        m1 = mt.velas("M1", lh.VELAS_M1)
    except Exception as e:
        fila["lh"] = f"sin velas ({str(e)[:60]})"
        return prop, origen, gatillo
    usadas = set(est.d.get("lh_usadas", []))
    try:
        sig, mot = lh.evaluar(h4, m1[m1.index >= h4.index[-1]], p, usadas)
    except Exception as e:                                   # LH jamás puede tumbar el ciclo
        fila["lh"] = f"error del detector: {str(e)[:70]}"
        log.warning("LH %s falló: %s", sym, str(e)[:160])
        return prop, origen, gatillo
    estado = dep.get("estado", "SOMBRA")
    if sig is None:
        fila["lh"] = f"{estado}: {mot}"
        return prop, origen, gatillo
    clave = f"{sym}|{sig.t_h4}"
    fila["lh"] = (f"{estado}: SEÑAL {'COMPRA' if sig.lado > 0 else 'VENTA'} "
                  f"entrada {sig.entrada:,.5g} stop {sig.stop:,.5g}")
    tp = lh.objetivo(sig.entrada, sig.stop, sig.lado, p)
    if estado in lh.ESTADOS_OPERA and prop.accion == "ESPERAR":
        prop = Propuesta("COMPRA" if sig.lado > 0 else "VENTA", sig.entrada, sig.stop, tp,
                         confianza=max(s.min_confianza, 80),
                         rr=round(abs(tp - sig.entrada) / abs(sig.entrada - sig.stop), 2),
                         radar=prop.radar, graficos=prop.graficos, motivos=[f"LH: {sig.motivo}"])
        origen, gatillo = "LH", "LH barrido de liquidez H4 + continuación M1"
    elif estado in lh.ESTADOS_OPERA:
        fila["lh"] += " (otra familia tiene prioridad)"
    if simulacro or clave in usadas:
        return prop, origen, gatillo
    est["lh_usadas"] = (list(usadas) + [clave])[-400:]
    loc = ahora.astimezone(ZoneInfo(s.tz_local))
    registrar(s.data_dir / LH_CSV, {
        "ts_utc": ahora.isoformat(timespec="seconds"), "ts_local": loc.isoformat(timespec="seconds"),
        "simbolo": sym, "lado": "COMPRA" if sig.lado > 0 else "VENTA", "t_h4": str(sig.t_h4),
        "nivel": sig.nivel, "extremo_barrido": sig.extremo_barrido, "entrada": sig.entrada,
        "stop": sig.stop, "tp": tp, "r_puntos": round(abs(sig.entrada - sig.stop), 8),
        "atr_m1": round(sig.atr, 8), "spread": round(mt.spread_usd(), 8), "motivo": sig.motivo[:300],
    }, columnas=LH_COLS)
    log.info("LH %s [%s]: %s %s entrada %s stop %s TP %s", sym, estado,
             "COMPRA" if sig.lado > 0 else "VENTA", sig.t_h4, f"{sig.entrada:,.5g}",
             f"{sig.stop:,.5g}", f"{tp:,.5g}")
    return prop, origen, gatillo


def _pa_en_esceptico(s, mt, est, r, g, prop, origen, gatillo, spread, fila, simulacro=False):
    """PA (acción del precio) BTCUSD. F2 tiene prioridad. Si PA no está ACTIVA (no aprobó el backtest), solo registra."""
    dpa = pa.despliegue()
    p = pa.ParamsPA(**dpa["params"])
    if not (s.modo == "demo"):
        fila["pa"] = "PA no opera fuera de demo"
        return prop, origen, gatillo
    try:
        m15, m5 = mt.velas("M15", pa.VELAS_M15), mt.velas("M5", pa.VELAS_M5)
        usadas = set(est.d.get("pa_usadas", []))
        spa, mot = pa.evaluar_vivo(m15, m5, p, usadas)
    except Exception as e:                                  # PA nunca tumba el ciclo
        spa, mot = None, f"PA sin datos: {str(e)[:120]}"
    activa = dpa["estado"] in pa.ESTADOS_OPERA
    if spa is not None:
        if not simulacro:
            est["pa_usadas"] = (list(usadas) + [f"{spa.patron}|{spa.t}"])[-300:]
        if not activa or spa.patron not in dpa["patrones"]:
            mot = (f"SOMBRA ({spa.patron} cortado por la vigilancia, no opera): " if activa
                   else "SOMBRA (patrón no aprobó el backtest, no opera): ") + mot
        elif prop.accion != "ESPERAR":
            mot = "F2 tiene prioridad: " + mot
        else:
            e = r.precio
            tp = pa.objetivo(e, spa.stop, spa.lado, spread, p)
            prop = Propuesta("COMPRA" if spa.lado > 0 else "VENTA", e, spa.stop, tp, confianza=80,
                             rr=round(abs(tp - e) / abs(e - spa.stop), 2), radar=r, graficos=g,
                             motivos=[f"PA {mot}"] + list(spa.evidencias))
            origen, gatillo = "PA", f"PA {spa.patron} ({pa.NOMBRE[spa.patron]})"
            fila["pa_patron"], fila["pa_t"], fila["pa_atr"] = spa.patron, str(spa.t), float(spa.atr)
            fila["pa_confirm"], fila["pa_precio"] = str(spa.t_confirm) if spa.t_confirm is not None else "", float(e)
    elif not activa:
        mot = "SOMBRA: " + mot
    if activa and dpa["estado"] == "EXPERIMENTAL":
        mot = "EXPERIMENTAL: " + mot
    fila["pa"] = mot
    log.info("Ciclo PA BTCUSD: %s", mot)
    return prop, origen, gatillo


def _agil_en_esceptico(s, mt: MT5, est: Estado, h1, r, prop, origen, gatillo, spread: float, fila: dict, simulacro: bool = False):
    if not getattr(s, "agil", False):
        return prop, origen, gatillo
    sym = mt.symbol
    if str(sym or "").strip().upper() in AGIL_SIMBOLOS_DESACTIVADOS:
        fila["agil"] = f"PAUSADA en {sym}: sin ganancia neta en la simulación (ADR-0029, ADR-0030)"
        return prop, origen, gatillo
    with est._lock:
        usadas = set(est.d.get("agil_usadas", []))
    try:
        m15 = mt.velas("M15", agil.VELAS_M15)
        # Usar cierre BID de la vela M15 + BID vivo (nunca r.precio = cierre H1 de hace 15-59 min),
        # evitando que avance_atr, SL/TP y sn.revisar midan el movimiento desde el cierre H1 anterior.
        cierre_m15 = float(m15["close"].iloc[-1]) if (m15 is not None and len(m15) > 0) else float(r.precio)
        px_agil_vivo = cierre_m15
        if hasattr(mt, "tick"):
            try:
                tk_agil = mt.tick()
                px_cand = float(tk_agil.bid)
                if px_cand > 0:
                    px_agil_vivo = px_cand
            except Exception:
                pass
        sig, mot = agil.evaluar(
            m15,
            h1,
            px_agil_vivo,
            spread,
            sym,
            usadas,
            us100_bloqueo_horas_utc=getattr(s, "us100_bloqueo_horas_utc", agil.US100_BLOQUEO_HORAS_UTC),
            gold_ruptura_asia_horas_utc=getattr(s, "gold_ruptura_asia_horas_utc", agil.GOLD_RUPTURA_ASIA_HORAS_UTC),
            tz_velas=TZ_SERVER,
            tend_h1=getattr(r, "tend_h1", None),
            tend_h4=(getattr(r, "reg_h4", 0) or getattr(r, "tend_h4", None)),
            **({"cargar_m15_sweep": lambda: mt.velas("M15", sweep.VELAS_M15)} if sweep.activo(sym) else {}),
        )
    except Exception as e:
        fila["agil"] = f"error: {str(e)[:70]}"
        log.warning("AGIL %s fallo: %s", sym, str(e)[:160])
        return prop, origen, gatillo
    if sig is None:
        fila["agil"] = f"ESPERAR: {mot}"
        log.info("Ciclo AGIL %s: %s", sym, fila["agil"])
        return prop, origen, gatillo
    clave = f"{sym}|{sig.t}"
    if not simulacro:
        with est._lock:
            lst = list(est.d.get("agil_usadas", []))
            if clave not in lst:
                lst.append(clave)
            est["agil_usadas"] = lst[-400:]
    if prop.accion != "ESPERAR":
        fila["agil"] = f"{mot} (otra familia tiene prioridad)"
        log.info("Ciclo AGIL %s: %s", sym, fila["agil"])
        return prop, origen, gatillo
    accion = "COMPRA" if sig.lado > 0 else "VENTA"
    fila.update(agil=f"EXPERIMENTAL: {accion} [{sig.calidad} | {sig.regimen}] | {sig.motivo}",
                agil_patron=sig.patron, agil_t=str(sig.t), agil_regimen=sig.regimen, agil_calidad=sig.calidad,
                agil_atr=round(sig.atr_m15, 8), agil_atr_h1=round(sig.atr_h1, 8), agil_precio=round(cierre_m15, 8))
    log.info("Ciclo AGIL %s: %s", sym, fila["agil"])
    rr = round(abs(sig.tp - sig.entrada) / abs(sig.entrada - sig.stop), 2)
    if sig.patron == sweep.PATRON:
        rr = sweep.TP_R
    nueva = Propuesta(accion, sig.entrada, sig.stop, sig.tp, confianza=max(s.min_confianza, 78),
                      rr=rr, radar=prop.radar, graficos=prop.graficos, motivos=[f"AGIL ({sig.patron}): {sig.motivo}"])
    return nueva, agil.FAMILIA, f"AGIL {sig.patron} M15/H1"


TIMESTOP_HUECO_MIN = 30.0            # hueco sin observar la posicion (mercado cerrado / servicio caido)
TIMESTOP_GRACIA_REAPERTURA_MIN = 15  # sin time-stop los primeros 15 min tras reabrir (gap + spread de apertura)
TIMESTOP_VISTO_CADA_SEG = 300.0      # frecuencia de guardado de la ultima observacion


def _parse_utc(v) -> datetime | None:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v))
    except Exception:
        return None
    return d if d.tzinfo is not None else d.replace(tzinfo=timezone.utc)


def _edad_posicion_min(meta: dict, pos, ahora: datetime | None) -> float | None:
    """Edad en minutos de una posición abierta usando est['agil_abiertas'][tk]['t'] o pos.time."""
    t_ab = None
    t_str = meta.get("t") if isinstance(meta, dict) else None
    if t_str:
        try:
            t_ab = datetime.fromisoformat(str(t_str))
        except Exception:
            t_ab = None
    if t_ab is None:
        raw_t = getattr(pos, "time", None)
        if raw_t:
            try:
                t_ab = datetime.fromtimestamp(int(raw_t), tz=timezone.utc)
            except Exception:
                t_ab = None
    if t_ab is None:
        return None
    ref = ahora if ahora is not None else datetime.now(timezone.utc)
    if t_ab.tzinfo is None and ref.tzinfo is not None:
        t_ab = t_ab.replace(tzinfo=ref.tzinfo)
    elif t_ab.tzinfo is not None and ref.tzinfo is None:
        ref = ref.replace(tzinfo=t_ab.tzinfo)
    return (ref - t_ab).total_seconds() / 60.0


def _en_ventana_pre_rollover_gold_miercoles(ref_utc: datetime) -> bool:
    """Miércoles 21:50-21:58 UTC (15:50-15:58 UTC-6): ventana previa al triple swap de GOLD en XM."""
    if ref_utc.weekday() != 2:
        return False
    mins = ref_utc.hour * 60 + ref_utc.minute
    return agil.GOLD_PRE_ROLLOVER_MIERCOLES_INICIO_MIN <= mins <= agil.GOLD_PRE_ROLLOVER_MIERCOLES_FIN_MIN


def gestionar_agil(s, mt: MT5, est: Estado | None = None, ahora: datetime | None = None) -> None:
    """Salidas asimétricas para posiciones AGIL (comentario mesa_agil o ticket registrado en agil_abiertas):
    1) Time-stop por estancamiento (>= AGIL_TIMESTOP_VELAS velas M15 con < AGIL_TIMESTOP_MIN_R sin parcial).
    2) Toma parcial en +AGIL_PARCIAL_R (o anticipada en pre-rollover miércoles GOLD BUY >= +0.60R), asegura SL >= BE y expande TP.
    3) Break-even con colchón (+BE_BUFFER_R = +0.10R) al alcanzar +BE_R (1.0R) o en pre-rollover miércoles GOLD BUY >= +0.60R.
    4) Trailing estructural M15 (EMA20 + swing 3 velas) en el runner, estrictamente a favor."""
    derisk_r = float(getattr(s, "agil_derisk_r", agil.DERISK_R))
    derisk_sl_r = float(getattr(s, "agil_derisk_sl_r", agil.DERISK_SL_R))
    be_r = float(getattr(s, "agil_be_r", agil.BE_R))
    be_buffer_r = float(getattr(s, "agil_be_buffer_r", agil.BE_BUFFER_R))
    parcial_r = float(getattr(s, "agil_parcial_r", agil.PARCIAL_R))
    parcial_frac = float(getattr(s, "agil_parcial_fraccion", agil.PARCIAL_FRACCION))
    runner_tp_r = float(getattr(s, "agil_runner_tp_r", agil.RUNNER_TP_R))
    timestop_velas = int(getattr(s, "agil_timestop_velas", agil.TIMESTOP_VELAS))
    timestop_min_r = float(getattr(s, "agil_timestop_min_r", agil.TIMESTOP_MIN_R))
    pre_rollover_min_r = float(getattr(s, "agil_gold_pre_rollover_min_r", agil.GOLD_PRE_ROLLOVER_MIERCOLES_MIN_R))

    ref_utc = (ahora.astimezone(timezone.utc) if (ahora is not None and ahora.tzinfo is not None)
               else (ahora.replace(tzinfo=timezone.utc) if ahora is not None else datetime.now(timezone.utc)))
    en_pre_rollover_mie = _en_ventana_pre_rollover_gold_miercoles(ref_utc)

    sym_actual = getattr(mt, "symbol", None)
    if est is not None:
        with est._lock:
            abiertas = dict(est.d.get("agil_abiertas", {}))
    else:
        abiertas = {}
    posiciones = [x for x in mt.posiciones_propias()
                  if str(getattr(x, "comment", "") or "").startswith("mesa_agil") or str(x.ticket) in abiertas]
    estado_modificado = False
    vivas_tks = {str(x.ticket) for x in posiciones}
    m15_cache = None
    m15_cargado = False

    for x in posiciones:
        tk = str(x.ticket)
        lado = 1 if x.type == 0 else -1
        adoptada = tk not in abiertas
        meta = dict(abiertas.get(tk) or {})
        sl_actual = float(getattr(x, "sl", 0.0) or 0.0)
        tp_actual = float(getattr(x, "tp", 0.0) or 0.0)
        pos_sweep = sweep.es_posicion(meta, x)
        if "sl_inicial" not in meta:
            if pos_sweep and tp_actual > 0 and (tp_actual - x.price_open) * lado > 0:
                meta["sl_inicial"] = x.price_open - lado * (abs(tp_actual - x.price_open) / sweep.TP_R)
            elif sl_actual > 0 and (x.price_open - sl_actual) * lado > 0:
                meta["sl_inicial"] = sl_actual
            elif tp_actual > 0 and (tp_actual - x.price_open) * lado > 0:
                meta["sl_inicial"] = x.price_open - lado * (abs(tp_actual - x.price_open) / agil.RR_OBJETIVO)
        if pos_sweep:
            meta["perfil"] = sweep.PERFIL
            meta["patron"] = sweep.PATRON
            if not meta.get("t"):
                pos_time = getattr(x, "time", 0)
                if pos_time:
                    try:
                        from datetime import timezone as _tz
                        srv = datetime.fromtimestamp(int(pos_time), tz=_tz.utc).replace(tzinfo=TZ_SERVER)
                        meta["t"] = srv.astimezone(timezone.utc).isoformat()
                    except Exception:
                        pass
        meta.setdefault("simbolo", x.symbol)
        meta.setdefault("entrada", float(x.price_open))
        meta.setdefault("parcial_tomado", False)
        meta.setdefault("derisk_aplicado", False)
        if tk not in abiertas or abiertas[tk] != meta:
            abiertas[tk] = meta
            estado_modificado = True

        sl_ini = float(meta.get("sl_inicial") or 0.0)
        dist_r = abs(x.price_open - sl_ini) if sl_ini > 0 else abs(x.price_open - sl_actual)
        if dist_r <= 0:
            continue

        r_actual = (x.price_current - x.price_open) * lado / dist_r
        prev_max_r = float(meta.get("max_r", 0.0) or 0.0)
        max_r = max(prev_max_r, float(r_actual))
        if "max_r" not in meta or max_r > prev_max_r + 1e-12:
            meta["max_r"] = round(max_r, 6)
            abiertas[tk] = meta
            estado_modificado = True
        be_sl = float(x.price_open) + lado * be_buffer_r * dist_r
        ya_en_be = (sl_actual >= be_sl - 1e-9) if lado > 0 else (sl_actual > 0 and sl_actual <= be_sl + 1e-9)
        parcial_tomado = bool(meta.get("parcial_tomado", False))
        derisk_aplicado = bool(meta.get("derisk_aplicado", False))

        prev_max_px = float(meta.get("max_precio") or x.price_open)
        cur_px = float(x.price_current)
        max_px = max(prev_max_px, cur_px) if lado > 0 else min(prev_max_px, cur_px)
        if "max_precio" not in meta or (lado > 0 and max_px > prev_max_px + 1e-12) or (lado < 0 and max_px < prev_max_px - 1e-12):
            meta["max_precio"] = round(max_px, 8)
            abiertas[tk] = meta
            estado_modificado = True

        if pos_sweep:
            barras_sw = None
            try:
                barras_sw = mt.velas("M15", sweep.VELAS_M15)
            except Exception as e:
                log.warning("AGIL SWEEP_M15: sin velas M15 para #%s: %s", x.ticket, str(e)[:120])

            atr_sw = float(meta.get("atr_m15") or 0.0)
            mejor_sw = float(max_px)
            maxr_sw = float(max_r)
            entrada_sw = float(x.price_open)
            sp_sw = 0.0
            try:
                if hasattr(mt, "tick"):
                    tk_sw = mt.tick()
                    sp_sw = max(0.0, float(tk_sw.ask) - float(tk_sw.bid))
            except Exception:
                sp_sw = 0.0
            cerradas_sw = 0
            if barras_sw is not None and len(barras_sw) > 0:
                atr_calc = sweep.atr_ultimo(barras_sw, 14)
                if atr_calc == atr_calc and atr_calc > 0:
                    atr_sw = float(atr_calc)
                try:
                    import pandas as pd
                    if meta.get("senal_t"):
                        desde_sw = barras_sw[barras_sw.index > pd.Timestamp(meta["senal_t"])]
                    elif meta.get("t"):
                        t_sw = pd.Timestamp(_parse_utc(meta["t"])).tz_convert(TZ_SERVER).tz_localize(None)
                        # La vela en curso al abrir contiene movimientos previos: contar desde la siguiente.
                        desde_sw = barras_sw[barras_sw.index > t_sw.floor("15min")]
                    else:
                        desde_sw = barras_sw.iloc[0:0]
                    cerradas_sw = len(desde_sw)
                    if cerradas_sw:
                        if lado > 0:
                            mejor_sw = max(mejor_sw, float(desde_sw["high"].max()))
                        else:
                            mejor_sw = min(mejor_sw, float(desde_sw["low"].min()) + sp_sw)
                        maxr_sw = max(maxr_sw, (mejor_sw - entrada_sw) * lado / dist_r)
                except Exception as e:
                    log.warning("AGIL SWEEP_M15: no pude leer recorrido de #%s: %s", x.ticket, str(e)[:120])

            # Mismo limite que la simulacion: 192 velas M15 despues de la vela de entrada.
            edad_sw = _edad_posicion_min(meta, x, ref_utc)
            vence_sw = cerradas_sw > sweep.MAX_VELAS or (
                barras_sw is None and edad_sw is not None and edad_sw >= (sweep.MAX_VELAS + 1) * 15
            )
            if vence_sw and hasattr(mt, "cerrar"):
                try:
                    mt.cerrar(x)
                    log.info("AGIL SWEEP_M15: #%s %s cerrada por limite de %d velas M15", x.ticket, x.symbol, sweep.MAX_VELAS)
                    abiertas.pop(tk, None)
                    vivas_tks.discard(tk)
                    estado_modificado = True
                    continue
                except Exception as e:
                    log.warning("AGIL SWEEP_M15: no pude cerrar #%s: %s", x.ticket, str(e)[:120])

            info_sw = mt.info() if hasattr(mt, "info") else None
            point_sw = float(getattr(info_sw, "point", 0.0) or 0.0)
            stops_sw = float(getattr(info_sw, "trade_stops_level", 0) or 0.0)
            dist_min_sw = max(stops_sw * point_sw, point_sw * 10, 1e-6)
            cand_sw, fuente_sw, be_sw = sweep.calcular_trailing(
                lado, entrada_sw, dist_r, mejor_sw, maxr_sw, atr_sw, sl_actual, cur_px,
                be_activo=bool(meta.get("be_activo", False)), dist_min=dist_min_sw,
            )
            meta.update(atr_m15=round(atr_sw, 8), max_precio=round(mejor_sw, 8),
                        max_r=round(maxr_sw, 6), be_activo=be_sw)
            if cand_sw is not None:
                try:
                    mt.modificar_sl(x, cand_sw)
                    log.info("AGIL SWEEP_M15: #%s %s %s -> SL %.5g (max_r +%.2fR)",
                             x.ticket, x.symbol, fuente_sw, cand_sw, maxr_sw)
                except Exception as e:
                    log.warning("AGIL SWEEP_M15: no pude mover SL #%s: %s", x.ticket, str(e)[:120])
            if abiertas.get(tk) != meta:
                abiertas[tk] = meta
                estado_modificado = True
            continue

        # Perfil H1 golazos (BTCUSD/ETHUSD/GOLD/US100Cash): sin time-stop 2h ni parcial temprano; BE +2.0R + trailing 5.0 ATR H1.
        # Si una posición viva fue adoptada tras reinicio/corrupción de state.json, reconstruimos perfil y atr_h1
        # desde el SL inicial (dist_r / CRIPTO_SL_ATR_H1) para no aplicar jamás el time-stop M15 de 2h por error.
        sym_pos_u = str(getattr(x, "symbol", "") or "").upper()
        es_perfil_h1 = sym_pos_u in {sym_h1.upper() for sym_h1 in agil.PERFIL_H1_SIMBOLOS}
        rr_tp_pos = ((tp_actual - float(x.price_open)) * lado / dist_r) if (tp_actual > 0 and dist_r > 0) else 0.0
        if adoptada and es_perfil_h1 and "perfil" not in meta and rr_tp_pos >= agil.CRIPTO_RR_OBJETIVO * 0.75:
            meta["perfil"] = "h1_golazo"
        atr_h1_meta = float(meta.get("atr_h1") or 0.0)
        if meta.get("perfil") in ("cripto_h1", "h1_golazo") and atr_h1_meta <= 0 and dist_r > 0:
            atr_h1_meta = round(dist_r / agil.CRIPTO_SL_ATR_H1, 8)
            meta["atr_h1"] = atr_h1_meta
            abiertas[tk] = meta
            estado_modificado = True
            log.warning("AGIL: #%s %s metadatos recuperados tras reinicio (perfil=%s, atr_h1=%.5g)",
                        x.ticket, x.symbol, meta["perfil"], atr_h1_meta)
        if meta.get("perfil") in ("cripto_h1", "h1_golazo") and atr_h1_meta > 0:
            info = mt.info() if hasattr(mt, "info") else None
            point = float(getattr(info, "point", 0.0) or 0.0)
            stops_lvl = float(getattr(info, "trade_stops_level", 0) or 0.0)
            dist_min = max(stops_lvl * point, point * 10, 1e-6)
            cand_sl, fuente_sl = agil.calcular_trailing_cripto_h1(
                lado, float(x.price_open), dist_r, atr_h1_meta, max_px, max_r, sl_actual, cur_px, dist_min=dist_min
            )
            if cand_sl is not None:
                try:
                    mt.modificar_sl(x, cand_sl)
                    sl_actual = cand_sl
                    log.info("AGIL CRIPTO: #%s %s %s -> SL %.5g (max_r +%.2fR)",
                             x.ticket, x.symbol, fuente_sl or "trailing_cripto_h1", cand_sl, max_r)
                except Exception as e:
                    log.warning("AGIL CRIPTO: no pude mover SL #%s: %s", x.ticket, str(e)[:120])
            continue

        # Tiempo de mercado: el time-stop solo cuenta minutos observados con mercado abierto.
        # Un hueco sin observar (fin de semana, feriado, cierre diario o servicio caido) se descuenta,
        # y tras la reapertura hay una gracia para no cerrar contra el gap y el spread de apertura.
        pausa_min = float(meta.get("pausa_min", 0.0) or 0.0)
        visto = _parse_utc(meta.get("visto_utc"))
        if visto is not None:
            hueco_min = (ref_utc - visto).total_seconds() / 60.0
            if hueco_min >= TIMESTOP_HUECO_MIN:
                pausa_min += hueco_min
                meta["pausa_min"] = round(pausa_min, 2)
                meta["reapertura_utc"] = ref_utc.isoformat()
                log.info("AGIL: #%s %s hueco de mercado %.0f min descontado del time-stop (gracia %d min)",
                         x.ticket, x.symbol, hueco_min, TIMESTOP_GRACIA_REAPERTURA_MIN)
        if adoptada and visto is None and "reapertura_utc" not in meta:
            meta["reapertura_utc"] = ref_utc.isoformat()
            log.warning("AGIL: #%s %s adoptada sin historial de observación; gracia %d min antes de time-stop",
                        x.ticket, x.symbol, TIMESTOP_GRACIA_REAPERTURA_MIN)
        if visto is None or (ref_utc - visto).total_seconds() >= TIMESTOP_VISTO_CADA_SEG:
            meta["visto_utc"] = ref_utc.isoformat()
            abiertas[tk] = meta
            estado_modificado = True
        reap = _parse_utc(meta.get("reapertura_utc"))
        en_gracia_reapertura = reap is not None and (ref_utc - reap).total_seconds() < TIMESTOP_GRACIA_REAPERTURA_MIN * 60.0

        # 1) Time-stop por estancamiento (solo sin parcial y sin progreso suficiente)
        if timestop_velas > 0 and not parcial_tomado and r_actual < timestop_min_r and r_actual < be_r:
            edad_min = _edad_posicion_min(meta, x, ahora)
            edad_mercado = (edad_min - pausa_min) if edad_min is not None else None
            if (edad_mercado is not None and edad_mercado >= timestop_velas * 15.0 and not en_gracia_reapertura
                    and hasattr(mt, "cerrar")):
                try:
                    mt.cerrar(x)
                    log.info("AGIL: #%s %s cerrada por TIMESTOP_ESTANCAMIENTO (%.0f min de mercado >= %d velas M15, %.2f R < %.2f R)",
                             x.ticket, x.symbol, edad_mercado, timestop_velas, r_actual, timestop_min_r)
                    abiertas.pop(tk, None)
                    vivas_tks.discard(tk)
                    estado_modificado = True
                    continue
                except Exception as e:
                    log.warning("AGIL: no pude cerrar #%s por time-stop: %s", x.ticket, str(e)[:120])

        sym_pos = str(getattr(x, "symbol", "") or "").upper()
        pre_rollover_gold_buy = (
            en_pre_rollover_mie and sym_pos in ("GOLD", "XAUUSD") and lado > 0 and r_actual >= pre_rollover_min_r
        )

        # 2) Toma parcial en +1.0R (o anticipada pre-rollover miércoles GOLD BUY >= +0.60R) + asegurar BE + expandir TP del runner
        vol_actual = float(getattr(x, "volume", 0.0) or 0.0)
        dispara_parcial = (parcial_r > 0 and r_actual >= parcial_r) or pre_rollover_gold_buy
        if (parcial_frac > 0 and not parcial_tomado and dispara_parcial
                and vol_actual > 0 and hasattr(mt, "cerrar_parcial")):
            try:
                res_p = mt.cerrar_parcial(x, vol_actual * parcial_frac)
                if res_p:
                    meta["parcial_tomado"] = True
                    if pre_rollover_gold_buy and (parcial_r <= 0 or r_actual < parcial_r):
                        meta["parcial_motivo"] = "pre_rollover_miercoles"
                    if isinstance(res_p, dict):
                        if "volumen" in res_p:
                            meta["parcial_vol"] = res_p["volumen"]
                        if res_p.get("precio") is not None:
                            r_parcial = (float(res_p["precio"]) - float(x.price_open)) * lado / dist_r
                            if r_parcial > max_r:
                                max_r = float(r_parcial)
                                meta["max_r"] = round(max_r, 6)
                    abiertas[tk] = meta
                    estado_modificado = True
                    if meta.get("parcial_motivo") == "pre_rollover_miercoles":
                        log.info("AGIL: #%s %s pre-rollover miércoles (triple swap) -> parcial anticipado (+%.2f R, cerrado %.4g)",
                                 x.ticket, x.symbol, r_actual, meta.get("parcial_vol", vol_actual * parcial_frac))
                    else:
                        log.info("AGIL: #%s %s toma parcial (+%.2f R, cerrado %.4g)",
                                 x.ticket, x.symbol, r_actual, meta.get("parcial_vol", vol_actual * parcial_frac))
                    info_p = mt.info() if hasattr(mt, "info") else None
                    point_p = float(getattr(info_p, "point", 0.0) or 0.0)
                    stops_p = float(getattr(info_p, "trade_stops_level", 0) or 0.0)
                    dist_min_p = max(stops_p * point_p, point_p * 10, 1e-6)
                    sl_base_p = sl_actual if ya_en_be else be_sl
                    lock_sl_p = agil.calcular_profit_lock_sl(
                        lado, float(x.price_open), dist_r, max_r, sl_base_p, float(x.price_current), dist_min=dist_min_p
                    )
                    nuevo_sl = lock_sl_p if lock_sl_p is not None else (be_sl if not ya_en_be else None)
                    nuevo_tp = (x.price_open + lado * runner_tp_r * dist_r) if runner_tp_r > 0 else None
                    if nuevo_tp is not None and tp_actual > 0:
                        if (lado > 0 and nuevo_tp <= tp_actual) or (lado < 0 and nuevo_tp >= tp_actual):
                            nuevo_tp = None
                    if nuevo_sl is not None or nuevo_tp is not None:
                        if hasattr(mt, "modificar_sl_tp"):
                            mt.modificar_sl_tp(x, sl=nuevo_sl, tp=nuevo_tp)
                            log.info("AGIL: #%s %s runner actualizado (SL=%s, TP=%s)",
                                     x.ticket, x.symbol, nuevo_sl, nuevo_tp)
                        elif nuevo_sl is not None:
                            mt.modificar_sl(x, nuevo_sl)
                    continue
            except Exception as e:
                log.warning("AGIL: fallo toma parcial #%s: %s", x.ticket, str(e)[:120])

        # 3) Break-even con colchón (+0.10R) al alcanzar +1.0R o en pre-rollover miércoles GOLD BUY >= +0.60R
        if not ya_en_be and (r_actual >= be_r or pre_rollover_gold_buy):
            try:
                mt.modificar_sl(x, be_sl)
                sl_actual = be_sl
                ya_en_be = True
                if pre_rollover_gold_buy and r_actual < be_r:
                    log.info("AGIL: #%s %s pre-rollover miércoles -> break-even protegido (+%.2f R -> SL %.5g)",
                             x.ticket, x.symbol, r_actual, be_sl)
                else:
                    log.info("AGIL: #%s %s a break-even protegido (+%.2g R -> SL %.5g)", x.ticket, x.symbol, be_r, be_sl)
            except Exception as e:
                log.warning("AGIL: no pude mover stop #%s: %s", x.ticket, str(e)[:120])

        # 3b) De-risk en +1.0R (antes del parcial/BE en +1.40R): mueve SL a -0.35R para recortar 65% del riesgo
        #     sin estrangular el pullback M15 con un BE pegado al spread.
        if (not parcial_tomado and not ya_en_be and not derisk_aplicado
                and derisk_r > 0 and r_actual >= derisk_r):
            derisk_sl = float(x.price_open) + lado * derisk_sl_r * dist_r
            mejora_derisk = ((sl_actual <= 0 or derisk_sl > sl_actual + 1e-9) if lado > 0
                             else (sl_actual <= 0 or derisk_sl < sl_actual - 1e-9))
            if mejora_derisk:
                try:
                    mt.modificar_sl(x, derisk_sl)
                    sl_actual = derisk_sl
                    meta["derisk_aplicado"] = True
                    abiertas[tk] = meta
                    estado_modificado = True
                    log.info("AGIL: #%s %s de-risk (+%.2f R >= +%.2g R -> SL %.5g [%.2g R])",
                             x.ticket, x.symbol, r_actual, derisk_r, derisk_sl, derisk_sl_r)
                except Exception as e:
                    log.warning("AGIL: no pude aplicar de-risk #%s: %s", x.ticket, str(e)[:120])
            else:
                meta["derisk_aplicado"] = True
                abiertas[tk] = meta
                estado_modificado = True

        # 4) Gestion avanzada del runner: profit-lock progresivo + perdida EMA8 M15 + trailing estructural M15
        if parcial_tomado or pre_rollover_gold_buy or (parcial_r > 0 and r_actual >= parcial_r):
            if hasattr(mt, "velas") and not m15_cargado:
                m15_cargado = True
                try:
                    m15_cache = mt.velas("M15", agil.VELAS_M15)
                except Exception as e:
                    log.warning("AGIL: sin velas M15 para trailing %s: %s", x.symbol, str(e)[:120])
                    m15_cache = None
            info = mt.info() if hasattr(mt, "info") else None
            point = float(getattr(info, "point", 0.0) or 0.0)
            stops_lvl = float(getattr(info, "trade_stops_level", 0) or 0.0)
            dist_min = max(stops_lvl * point, point * 10, 1e-6)
            if parcial_tomado:
                cand_sl, fuente_sl = agil.calcular_sl_runner(
                    m15_cache, lado, float(x.price_open), dist_r, max_r, sl_actual, float(x.price_current), dist_min=dist_min
                )
            elif m15_cache is not None:
                cand_sl = agil.calcular_trailing_estructural(
                    m15_cache, lado, float(x.price_open), sl_actual, float(x.price_current), dist_min=dist_min
                )
                fuente_sl = "trailing_estructural" if cand_sl is not None else None
            else:
                cand_sl, fuente_sl = None, None
            if cand_sl is not None:
                try:
                    if mt.modificar_sl(x, cand_sl):
                        log.info("AGIL: #%s %s runner [%s] (max_r=%.2fR) SL %.5g -> %.5g",
                                 x.ticket, x.symbol, fuente_sl, max_r, sl_actual, cand_sl)
                except Exception as e:
                    log.warning("AGIL: no pude aplicar ajuste runner #%s: %s", x.ticket, str(e)[:120])

    # Limpieza de tickets cerrados SOLO para el símbolo de este ciclo (seguro en paralelo)
    if est is not None:
        for tk in list(abiertas.keys()):
            if tk in vivas_tks:
                continue
            sym_tk = abiertas[tk].get("simbolo")
            if sym_actual is None or sym_tk == sym_actual:
                del abiertas[tk]
                estado_modificado = True
        if estado_modificado:
            with est._lock:
                # Re-merge para no pisar tickets de otros símbolos escritos en paralelo
                actual = dict(est.d.get("agil_abiertas", {}))
                for tk in list(actual.keys()):
                    if (sym_actual is None or actual[tk].get("simbolo") == sym_actual) and tk not in vivas_tks:
                        del actual[tk]
                for tk in vivas_tks:
                    if tk in abiertas:
                        actual[tk] = abiertas[tk]
                est["agil_abiertas"] = actual




def _mom_en_esceptico(s, mt: MT5, est: Estado, h1, prop, origen, gatillo, spread: float, fila: dict, simulacro: bool = False):
    """Familia MOM_H1: ruptura bidireccional Donchian 30 H1 + EMA100 para BTCUSD y ETHUSD (0.10% riesgo)."""
    sym = getattr(mt, "symbol", None) or getattr(s, "symbol", "")
    if not mom.simbolo_activo(sym):
        return prop, origen, gatillo
    if str(sym).strip().upper() in mom.SIMBOLOS_PAUSADOS:
        fila["mom"] = f"PAUSADA en {sym}: sin ventaja demostrada neta de swap (ADR-0028)"
        return prop, origen, gatillo
    p = mom.ParamsMOM()
    try:
        ab_mom = dict(est.d.get("mom_abiertas", {}))
        vivas_sym = [
            x for x in (mt.posiciones_propias() or [])
            if str(getattr(x, "comment", "") or "").startswith("mesa_mom") or str(getattr(x, "ticket", "")) in ab_mom
        ]
        if vivas_sym:
            fila["mom"] = f"ACTIVA: ya hay posicion MOM_H1 abierta en {sym} (#{getattr(vivas_sym[0], 'ticket', '?')})"
            return prop, origen, gatillo
    except Exception:
        pass

    usadas = set(est.d.get("mom_usadas", []))
    try:
        sig, mot = mom.evaluar(h1, float(spread or 0.0), sym, usadas=usadas, p=p, tz_velas=TZ_SERVER)
    except Exception as e:
        fila["mom"] = f"error: {str(e)[:70]}"
        log.warning("MOM_H1 %s fallo: %s", sym, str(e)[:160])
        return prop, origen, gatillo
    if sig is None:
        fila["mom"] = f"ACTIVA: {mot}"
        return prop, origen, gatillo

    clave = f"{sym.upper()}|{sig.t}"
    if not simulacro:
        with est._lock:
            lst = list(est.d.get("mom_usadas", []))
            if clave not in lst:
                lst.append(clave)
            est["mom_usadas"] = lst[-400:]

    if prop.accion != "ESPERAR":
        fila["mom"] = f"ACTIVA: {mot} (otra familia tiene prioridad)"
        return prop, origen, gatillo

    accion = "COMPRA" if sig.lado > 0 else "VENTA"
    fila.update(
        mom=f"ACTIVA: {accion} | {sig.motivo}",
        mom_t=str(sig.t),
        mom_atr=round(sig.atr, 8),
    )
    rr = round(abs(sig.tp - sig.entrada) / abs(sig.entrada - sig.stop), 2)
    nueva = Propuesta(
        accion,
        sig.entrada,
        sig.stop,
        sig.tp,
        confianza=max(s.min_confianza, 80),
        rr=rr,
        radar=prop.radar,
        graficos=prop.graficos,
        motivos=[f"MOM_H1: {sig.motivo}"],
    )
    return nueva, mom.FAMILIA, f"ruptura Donchian {p.donchian_n} H1 + EMA{p.ema_tendencia}"


def gestionar_mom(s, mt: MT5, est: Estado, ahora: datetime) -> None:
    """Gestiona posiciones MOM_H1: BE en +1.5R (+0.10R), trailing 6.0 ATR H1 monotonico y cierre a 168 h."""
    with est._lock:
        abiertas = dict(est.d.get("mom_abiertas", {}))
    if not abiertas:
        return
    p = mom.ParamsMOM()
    propias = {str(x.ticket): x for x in mt.posiciones_propias_todas()}
    vivas = {tk: x for tk, x in propias.items() if tk in abiertas and not _de_otra_familia(x, "mesa_mom")}
    cambio = False
    for tk, x in vivas.items():
        info = dict(abiertas[tk])
        sym_p = getattr(x, "symbol", None) or info.get("simbolo") or mt.symbol
        ts_ent = info.get("ts_entrada") or info.get("t")
        if ts_ent and mom.expiro_tiempo(ts_ent, ahora, p):
            try:
                mt.para(sym_p).cerrar(x)
                log.info("MOM_H1: #%s %s cerrada por tiempo (%dh)", tk, sym_p, p.max_hold_horas)
            except MT5Error as e:
                log.warning("MOM_H1: no pude cerrar #%s por tiempo: %s", tk, str(e)[:120])
            continue

        lado = int(info.get("lado") or (1 if getattr(x, "type", 0) == 0 else -1))
        entrada = float(info.get("entrada") or getattr(x, "price_open", 0.0))
        px_act = float(getattr(x, "price_current", entrada) or entrada)
        mejor_prev = float(info.get("mejor_precio", entrada))
        mejor = max(mejor_prev, px_act) if lado > 0 else min(mejor_prev, px_act)
        if mejor != mejor_prev:
            info["mejor_precio"] = mejor
            abiertas[tk] = info
            cambio = True

        atr_ent = float(info.get("atr_entrada") or 0.0)
        dist_sl = float(info.get("dist_sl") or abs(entrada - float(info.get("sl_inicial") or getattr(x, "sl", 0.0))))
        sl_act = float(getattr(x, "sl", 0.0) or 0.0)
        nuevo_sl, evento = mom.calcular_stop_gestion(entrada, lado, atr_ent, dist_sl, sl_act, mejor, p)
        if nuevo_sl is not None:
            try:
                if mt.para(sym_p).modificar_sl(x, nuevo_sl) is not False:
                    if "BE" in evento and not info.get("be_activo"):
                        info["be_activo"] = True
                        abiertas[tk] = info
                        cambio = True
                    log.info(
                        "MOM_H1: #%s %s %s SL %s -> %s (mejor %s)",
                        tk, sym_p, evento, f"{sl_act:,.5g}", f"{nuevo_sl:,.5g}", f"{mejor:,.5g}",
                    )
            except MT5Error as e:
                log.warning("MOM_H1: no pude mover SL de #%s: %s", tk, str(e)[:120])

    for tk in [k for k in list(abiertas.keys()) if k not in propias]:
        del abiertas[tk]
        cambio = True
    if cambio:
        with est._lock:
            est["mom_abiertas"] = abiertas




def _orb_en_esceptico(s, mt: MT5, est: Estado, h1, prop, origen, gatillo, spread: float, fila: dict, simulacro: bool = False):
    """Familia ORB_LON_GOLD: ruptura del rango asiatico (00-06) en 07-11, hora de SERVIDOR, para GOLD (0.10% riesgo)."""
    sym = getattr(mt, "symbol", None) or getattr(s, "symbol", "")
    if not orb_gold.simbolo_activo(sym):
        return prop, origen, gatillo
    p = orb_gold.ParamsORB()
    try:
        ab_orb = dict(est.d.get("orb_abiertas", {}))
        vivas_sym = [
            x for x in (mt.posiciones_propias() or [])
            if str(getattr(x, "comment", "") or "").startswith("mesa_orb") or str(getattr(x, "ticket", "")) in ab_orb
        ]
        if vivas_sym:
            fila["orb"] = f"EXPERIMENTAL: ya hay posicion ORB_LON_GOLD abierta en {sym} (#{getattr(vivas_sym[0], 'ticket', '?')})"
            return prop, origen, gatillo
    except Exception:
        pass

    usadas = set(est.d.get("orb_usadas", []))
    try:
        sig, mot = orb_gold.evaluar(h1, float(spread or 0.0), sym, usadas=usadas, p=p)
    except Exception as e:
        fila["orb"] = f"error: {str(e)[:70]}"
        log.warning("ORB_LON_GOLD %s fallo: %s", sym, str(e)[:160])
        return prop, origen, gatillo
    if sig is None:
        fila["orb"] = f"EXPERIMENTAL: {mot}"
        return prop, origen, gatillo

    clave_vela = f"{sym.upper()}|{sig.t}"
    clave_dia = f"{sym.upper()}|{sig.dia}"
    if not simulacro:
        with est._lock:
            lst = list(est.d.get("orb_usadas", []))
            for cl in (clave_vela, clave_dia):
                if cl not in lst:
                    lst.append(cl)
            est["orb_usadas"] = lst[-400:]

    if prop.accion != "ESPERAR":
        fila["orb"] = f"EXPERIMENTAL: {mot} (otra familia tiene prioridad)"
        return prop, origen, gatillo

    accion = "COMPRA"
    fila.update(
        orb=f"EXPERIMENTAL: {accion} | {sig.motivo}",
        orb_t=str(sig.t),
        orb_atr=round(sig.atr, 8),
    )
    rr = round(abs(sig.tp - sig.entrada) / abs(sig.entrada - sig.stop), 2)
    nueva = Propuesta(
        accion,
        sig.entrada,
        sig.stop,
        sig.tp,
        confianza=max(s.min_confianza, 80),
        rr=rr,
        radar=prop.radar,
        graficos=prop.graficos,
        motivos=[f"ORB_LON_GOLD: {sig.motivo}"],
    )
    return nueva, orb_gold.FAMILIA, f"ruptura rango Asia en Londres + EMA{p.ema_tendencia}"


def gestionar_orb(s, mt: MT5, est: Estado, ahora: datetime) -> None:
    """Gestiona posiciones ORB_LON_GOLD: BE en +1.5R (+0.10R), trailing 6.0 ATR H1 monotonico y cierre a 24 h."""
    with est._lock:
        abiertas = dict(est.d.get("orb_abiertas", {}))
    if not abiertas:
        return
    p = orb_gold.ParamsORB()
    propias = {str(x.ticket): x for x in mt.posiciones_propias_todas()}
    vivas = {tk: x for tk, x in propias.items() if tk in abiertas and not _de_otra_familia(x, "mesa_orb")}
    cambio = False
    for tk, x in vivas.items():
        info = dict(abiertas[tk])
        sym_p = getattr(x, "symbol", None) or info.get("simbolo") or mt.symbol
        ts_ent = info.get("ts_entrada") or info.get("t")
        if ts_ent and orb_gold.expiro_tiempo(ts_ent, ahora, p):
            try:
                mt.para(sym_p).cerrar(x)
                log.info("ORB_LON_GOLD: #%s %s cerrada por tiempo (%dh)", tk, sym_p, p.max_hold_horas)
            except MT5Error as e:
                log.warning("ORB_LON_GOLD: no pude cerrar #%s por tiempo: %s", tk, str(e)[:120])
            continue

        lado = int(info.get("lado") or (1 if getattr(x, "type", 0) == 0 else -1))
        entrada = float(info.get("entrada") or getattr(x, "price_open", 0.0))
        px_act = float(getattr(x, "price_current", entrada) or entrada)
        mejor_prev = float(info.get("mejor_precio", entrada))
        mejor = max(mejor_prev, px_act) if lado > 0 else min(mejor_prev, px_act)
        if mejor != mejor_prev:
            info["mejor_precio"] = mejor
            abiertas[tk] = info
            cambio = True

        atr_ent = float(info.get("atr_entrada") or 0.0)
        dist_sl = float(info.get("dist_sl") or abs(entrada - float(info.get("sl_inicial") or getattr(x, "sl", 0.0))))
        sl_act = float(getattr(x, "sl", 0.0) or 0.0)
        nuevo_sl, evento = orb_gold.calcular_stop_gestion(entrada, lado, atr_ent, dist_sl, sl_act, mejor, p)
        if nuevo_sl is not None:
            try:
                if mt.para(sym_p).modificar_sl(x, nuevo_sl) is not False:
                    if "BE" in evento and not info.get("be_activo"):
                        info["be_activo"] = True
                        abiertas[tk] = info
                        cambio = True
                    log.info(
                        "ORB_LON_GOLD: #%s %s %s SL %s -> %s (mejor %s)",
                        tk, sym_p, evento, f"{sl_act:,.5g}", f"{nuevo_sl:,.5g}", f"{mejor:,.5g}",
                    )
            except MT5Error as e:
                log.warning("ORB_LON_GOLD: no pude mover SL de #%s: %s", tk, str(e)[:120])

    for tk in [k for k in list(abiertas.keys()) if k not in propias]:
        del abiertas[tk]
        cambio = True
    if cambio:
        with est._lock:
            est["orb_abiertas"] = abiertas

def _sqz_en_esceptico(s, mt: MT5, est: Estado, h1, prop, origen, gatillo, spread: float, fila: dict, simulacro: bool = False, h4=None):
    """Familia SQUEEZE_H1: compresión Bollinger + ruptura Donchian 12 H1 para BTCUSD y ETHUSD (0.10% riesgo)."""
    if not getattr(s, "squeeze_h1", True):
        return prop, origen, gatillo
    sym = getattr(mt, "symbol", None) or getattr(s, "symbol", "")
    simbolos_cfg = getattr(s, "squeeze_simbolos", sqz.SIMBOLOS_ACTIVOS) or sqz.SIMBOLOS_ACTIVOS
    if not sqz.simbolo_activo(sym, simbolos_cfg):
        return prop, origen, gatillo
    if str(sym).strip().upper() in sqz.SIMBOLOS_PAUSADOS:
        fila["sqz"] = f"PAUSADA en {sym}: sin ventaja demostrada neta de swap (ADR-0028)"
        return prop, origen, gatillo
    p = sqz.ParamsSQZ()
    try:
        ab_sqz = dict(est.d.get("sqz_abiertas", {}))
        vivas_sym = [
            x for x in (mt.posiciones_propias() or [])
            if str(getattr(x, "comment", "") or "").startswith("mesa_sqz") or str(getattr(x, "ticket", "")) in ab_sqz
        ]
        if vivas_sym:
            fila["sqz"] = f"ACTIVA: ya hay posicion SQUEEZE_H1 abierta en {sym} (#{getattr(vivas_sym[0], 'ticket', '?')})"
            return prop, origen, gatillo
    except Exception:
        pass

    usadas = set(est.d.get("sqz_usadas", []))
    try:
        sig, mot = sqz.evaluar(h1, float(spread or 0.0), sym, usadas=usadas, p=p, simbolos_activos=simbolos_cfg, h4=h4)
    except Exception as e:
        fila["sqz"] = f"error: {str(e)[:70]}"
        log.warning("SQUEEZE_H1 %s fallo: %s", sym, str(e)[:160])
        return prop, origen, gatillo
    if sig is None:
        fila["sqz"] = f"ACTIVA: {mot}"
        return prop, origen, gatillo

    clave = f"{sym.upper()}|{sig.t}"
    if not simulacro:
        with est._lock:
            lst = list(est.d.get("sqz_usadas", []))
            if clave not in lst:
                lst.append(clave)
            est["sqz_usadas"] = lst[-400:]

    if prop.accion != "ESPERAR":
        fila["sqz"] = f"ACTIVA: {mot} (otra familia tiene prioridad)"
        return prop, origen, gatillo

    accion = "COMPRA" if sig.lado > 0 else "VENTA"
    fila.update(
        sqz=f"ACTIVA: {accion} | {sig.motivo}",
        sqz_t=str(sig.t),
        sqz_atr=round(sig.atr, 8),
    )
    rr = round(abs(sig.tp - sig.entrada) / abs(sig.entrada - sig.stop), 2)
    nueva = Propuesta(
        accion,
        sig.entrada,
        sig.stop,
        sig.tp,
        confianza=max(s.min_confianza, 80),
        rr=rr,
        radar=prop.radar,
        graficos=prop.graficos,
        motivos=[f"SQUEEZE_H1: {sig.motivo}"],
    )
    return nueva, sqz.FAMILIA, f"compresión BB + ruptura Donchian {p.donchian_n} H1"


def gestionar_sqz(s, mt: MT5, est: Estado, ahora: datetime) -> None:
    """Gestiona posiciones SQUEEZE_H1: BE en +1.5R (+0.10R), trailing 5.5 ATR H1 monotonico y cierre a 168 h."""
    with est._lock:
        abiertas = dict(est.d.get("sqz_abiertas", {}))
    if not abiertas:
        return
    p = sqz.ParamsSQZ()
    propias = {str(x.ticket): x for x in mt.posiciones_propias_todas()}
    vivas = {tk: x for tk, x in propias.items() if tk in abiertas and not _de_otra_familia(x, "mesa_sqz")}
    cambio = False
    for tk, x in vivas.items():
        info = dict(abiertas[tk])
        sym_p = getattr(x, "symbol", None) or info.get("simbolo") or mt.symbol
        ts_ent = info.get("ts_entrada") or info.get("t")
        if ts_ent and sqz.expiro_tiempo(ts_ent, ahora, p):
            try:
                mt.para(sym_p).cerrar(x)
                log.info("SQUEEZE_H1: #%s %s cerrada por tiempo (%dh)", tk, sym_p, p.max_hold_horas)
            except MT5Error as e:
                log.warning("SQUEEZE_H1: no pude cerrar #%s por tiempo: %s", tk, str(e)[:120])
            continue

        lado = int(info.get("lado") or (1 if getattr(x, "type", 0) == 0 else -1))
        entrada = float(info.get("entrada") or getattr(x, "price_open", 0.0))
        px_act = float(getattr(x, "price_current", entrada) or entrada)
        mejor_prev = float(info.get("mejor_precio", entrada))
        mejor = max(mejor_prev, px_act) if lado > 0 else min(mejor_prev, px_act)
        if mejor != mejor_prev:
            info["mejor_precio"] = mejor
            abiertas[tk] = info
            cambio = True

        atr_ent = float(info.get("atr_entrada") or 0.0)
        dist_sl = float(info.get("dist_sl") or abs(entrada - float(info.get("sl_inicial") or getattr(x, "sl", 0.0))))
        sl_act = float(getattr(x, "sl", 0.0) or 0.0)
        nuevo_sl, evento = sqz.calcular_stop_gestion(entrada, lado, atr_ent, dist_sl, sl_act, mejor, p)
        if nuevo_sl is not None:
            try:
                if mt.para(sym_p).modificar_sl(x, nuevo_sl) is not False:
                    if "BE" in evento and not info.get("be_activo"):
                        info["be_activo"] = True
                        abiertas[tk] = info
                        cambio = True
                    log.info(
                        "SQUEEZE_H1: #%s %s %s SL %s -> %s (mejor %s)",
                        tk, sym_p, evento, f"{sl_act:,.5g}", f"{nuevo_sl:,.5g}", f"{mejor:,.5g}",
                    )
            except MT5Error as e:
                log.warning("SQUEEZE_H1: no pude mover SL de #%s: %s", tk, str(e)[:120])

    for tk in [k for k in list(abiertas.keys()) if k not in propias]:
        del abiertas[tk]
        cambio = True
    if cambio:
        with est._lock:
            est["sqz_abiertas"] = abiertas



def gestionar_consenso(s, mt: MT5) -> None:
    """Posiciones del CONSENSO: break-even al alcanzar +BE_CONSENSO_R.

    El consenso era la única familia SIN gestor: sus posiciones se abrían y no se tocaban hasta el SL o
    el TP. El 10-dic las ocho abiertas llegaron a sumar +183,90 USD y acabaron en −241,46 —425,36
    devueltos— y el usuario pidió protegerlas.

    Conviene recordar lo que dice la medición, porque va en contra: sobre 10 años TODOS los niveles de
    break-even empeoran el resultado, y además multiplican las operaciones (2.311 → 4.790 a +0,3 R)
    porque cerrar en la entrada libera el hueco y entra otra señal enseguida. El acierto se desploma al
    1,9 %. Por eso el valor por defecto es el menos dañino de los medidos, 1,5 R. Ver ADR-0014.

    Solo SUBE el stop (nunca lo afloja) y solo toca posiciones con nuestro magic y comentario propio."""
    be = float(getattr(s, "be_consenso_r", 1.5) or 0.0)
    if be <= 0:
        return
    for x in mt.posiciones_propias_todas():
        if not str(getattr(x, "comment", "")).startswith("mesa_consenso"):
            continue
        lado = 1 if x.type == mt.mt5.POSITION_TYPE_BUY else -1
        r_px = abs(x.price_open - x.sl)
        if r_px <= 0:
            continue
        ya_protegida = (x.sl - x.price_open) * lado >= 0
        if ya_protegida or (x.price_current - x.price_open) * lado < be * r_px:
            continue
        try:
            mt.para(x.symbol).modificar_sl(x, x.price_open)
            log.info("CONSENSO: #%s %s a break-even (+%.2g R alcanzado)", x.ticket, x.symbol, be)
        except MT5Error as e:
            log.warning("CONSENSO: no pude mover el stop de #%s: %s", x.ticket, str(e)[:120])


def gestionar_pa(s, mt: MT5, tg: Telegram, est: Estado, ahora: datetime) -> None:
    """Posiciones PA: break-even a 1 R, salida por tiempo a las 8 h; aviso de cierre con su R."""
    p = pa.params_desplegados()
    abiertas = dict(est.d.get("pa_abiertas", {}))
    # Global y no acotada al instrumento del ciclo, por el mismo motivo que en gestionar_don: el
    # estado `pa_abiertas` es global y el bucle de abajo borra de él lo que no ve. Hoy PA solo
    # operaría BTCUSD, así que las dos vistas coinciden; el día que operase otro instrumento, la
    # versión acotada le borraría la entrada y lo dejaría sin break-even ni salida por tiempo.
    vivas = {str(x.ticket): x for x in mt.posiciones_propias_todas()
             if str(getattr(x, "comment", "")).startswith("mesa_pa")}
    for tk, x in vivas.items():
        info = abiertas.get(tk)
        lado = 1 if x.type == mt.mt5.POSITION_TYPE_BUY else -1
        r_px = abs(x.price_open - info["sl"]) if info else abs(x.price_open - x.sl)
        t_ab = datetime.fromisoformat(info["t"]) if info else None
        if t_ab and (ahora - t_ab).total_seconds() >= p.max_horas * 3600:
            mt.cerrar(x)
            log.info("PA: #%s cerrada por tiempo (%g h)", tk, p.max_horas)
            continue
        precio = x.price_current
        if r_px > 0 and (precio - x.price_open) * lado >= p.be_r * r_px and (x.sl - x.price_open) * lado < 0:
            mt.modificar_sl(x, x.price_open)
            log.info("PA: #%s a break-even", tk)
    for tk, info in list(abiertas.items()):
        if tk in vivas:
            continue
        # todos los deals de ESA posición (la abrió la Mesa), aunque el cierre lo haga otro EA o se cierre a mano
        neto = sum(d.profit + d.swap + d.commission for d in (mt.mt5.history_deals_get(position=int(tk)) or []))
        r_ = neto / info["riesgo_usd"] if info.get("riesgo_usd") else 0.0
        tg.enviar(f"{'✅' if neto >= 0 else '🔴'} PA salida BTCUSD {info.get('patron')} ticket {tk}: "
                  f"{neto:+.2f} USD = {r_:+.2f} R (entrada {info['entrada']}, SL {info['sl']}, TP {info['tp']})")
        log.info("PA: #%s cerrada %+.2f USD (%+.2f R)", tk, neto, r_)
        del abiertas[tk]
    est["pa_abiertas"] = abiertas


def consenso_despliegue() -> dict:
    d = f2.despliegue(consenso.FAMILIA)
    return {**d, "familia": consenso.FAMILIA, "riesgo_pct": min(float(d.get("riesgo_pct", 0) or 0), consenso.RIESGO_PCT)}


def consenso_activo(s, sym: str | None = None) -> bool:
    """Solo en DEMO, con CONSENSO=1, si la vigilancia no lo cortó y si ese instrumento no está apagado.

    `CONSENSO_<SIMBOLO>=0` apaga el consenso de un instrumento concreto sin tocar a los demás (ver
    config._consenso_apagado: Oro y EURUSD salieron con expectativa negativa en el backtest del 7-dic)."""
    if not (bool(getattr(s, "consenso", False)) and s.modo == "demo"
            and consenso_despliegue()["estado"] == "EXPERIMENTAL"):
        return False
    opera = getattr(s, "consenso_opera", None)
    return bool(opera(sym)) if (sym is not None and callable(opera)) else True


def _gestionar_f2(s, mt: MT5, e2: "f2.EstadoF2", sym: str, n,
                  est: Estado | None = None, dep: dict | None = None) -> None:
    """Posiciones propias de F2: cerrar si el régimen D1 giró; si no, subir/bajar el stop chandelier.

    Blinda posiciones de AGIL/PA/DON/DIA/LH tanto por prefijo de comentario como por ticket registrado
    en est (XM borra o reescribe comment tras un cierre parcial), y evita que F2 cierre posiciones
    cuando F2 está en SOLO_ANALIZA / fuera de F2_OPERA salvo tickets explícitos de F2."""
    import pandas as pd
    tickets_ajenos_f2: set[str] = set()
    tickets_f2: set[str] = set()
    if est is not None:
        lock = getattr(est, "_lock", None)
        if lock is not None:
            with lock:
                d_snap = dict(est.d)
        else:
            d_snap = dict(getattr(est, "d", {}) or {})
        for clave in ("agil_abiertas", "pa_abiertas", "don_abiertas", "dia_abiertas", "lh_abiertas", "mom_abiertas", "orb_abiertas", "sqz_abiertas"):
            reg = d_snap.get(clave)
            if isinstance(reg, dict):
                tickets_ajenos_f2.update(str(k) for k in reg.keys())
        reg_f2 = d_snap.get("f2_abiertas")
        if isinstance(reg_f2, dict):
            tickets_f2.update(str(k) for k in reg_f2.keys())

    f2_opera = True if dep is None else (str(dep.get("estado", "")) in F2_OPERA)

    for p in mt.posiciones_propias():
        tk = str(getattr(p, "ticket", ""))
        com = str(getattr(p, "comment", "") or "")
        if com.startswith(("mesa_consenso", "mesa_pa", "mesa_don", "mesa_lh", "mesa_dia", "mesa_agil", "mesa_mom", "mesa_orb", "mesa_sqz")):
            continue                       # consenso, PA, DON, LH, DIA y AGIL tienen su propia gestión
        if tk in tickets_ajenos_f2:
            continue                       # blindaje por ticket si el broker borró/alteró comment tras parcial
        es_ticket_f2 = (tk in tickets_f2) or com.startswith("mesa_f2")
        if not f2_opera and not es_ticket_f2:
            continue                       # F2 en SOLO_ANALIZA no cierra ni gestiona posiciones que no sean suyas
        lado = 1 if p.type == mt.mt5.POSITION_TYPE_BUY else -1
        acc = f2.gestion(e2, lado, p.price_open, pd.Timestamp(p.time, unit="s"))
        if acc["accion"] == "cerrar":
            res = mt.cerrar(p)
            log.info("F2 %s: cerrada #%s @ %s (%s)", sym, p.ticket, res.get("precio"), acc["motivo"])
        else:
            sl = acc["sl"]
            mejora = (sl > p.sl) if lado > 0 else (p.sl == 0 or sl < p.sl)
            if not mejora:
                continue
            t, info = mt.tick(), mt.info()
            aire = (t.bid - sl) if lado > 0 else (sl - t.ask)
            if aire <= 0:
                # el broker rechaza un SL ya superado (10016) y el error se repetiría en cada ciclo; el simulador sale a la apertura
                res = mt.cerrar(p)
                log.info("F2 %s: cerrada #%s @ %s (el precio ya pasó el stop %s)", sym, p.ticket, res.get("precio"), n(sl))
            elif aire < getattr(info, "trade_stops_level", 0) * getattr(info, "point", 0.0):
                log.info("F2 %s: stop #%s a %s pendiente, demasiado cerca del precio", sym, p.ticket, n(sl))
            elif abs(sl - p.sl) >= 10 * info.trade_tick_size:
                mt.modificar_sl(p, sl)
                log.info("F2 %s: stop #%s %s -> %s (extremo %s)", sym, p.ticket, n(p.sl), n(sl), n(acc["extremo"]))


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
            f"#{r['ticket']} {r.get('symbol', '')}: " + (f"cerrada @ {r['precio']:,}" if "precio" in r else f"ERROR {r['error']}")
            for r in res)
    if cmd == "/estado":
        lineas = [f"🏦 Mesa — MODO {s.modo}{' (PAUSADA)' if est['pausado'] else ''} · {', '.join(s.simbolos)}"]
        if mt is not None:
            try:
                a = mt.cuenta()
                loc = datetime.now(ZoneInfo(s.tz_local))
                dia = mt.resumen_dia(loc.date())
                ps = mt.posiciones_propias_todas()
                lineas += [
                    f"Cuenta {a.login} {'DEMO' if mt.es_demo() else 'REAL'} | balance {a.balance:,.2f} | equity {a.equity:,.2f}",
                    f"PnL hoy (global) {dia['pnl_hoy']:+.2f} | stop diario "
                    + ("sin límite" if sin_tope(s.stop_diario_pct, s.modo) else f"−{s.stop_diario_pct}%"),
                ]
                cupo = " (sin límite)" if sin_tope(s.max_ops_dia, s.modo) else f"/{s.max_ops_dia}"
                for sym in s.simbolos:
                    m = mt.para(sym)
                    ds = m.resumen_dia(loc.date(), simbolo=sym)
                    lineas.append(f"{sym}: spread {m.spread_usd():g} (máx. {tope_spread(s, sym):g}) · ops hoy "
                                  f"{ds['ops_hoy']}{cupo}" + ("" if m.mercado_abierto() else " · mercado cerrado"))
                lineas.append(f"Posiciones propias: {len(ps)}")
                lineas += [f"  #{p.ticket} {p.symbol} {'BUY' if p.type == 0 else 'SELL'} {p.volume} @ {p.price_open:,} "
                           f"SL {p.sl:,} TP {p.tp:,} PnL {p.profit:+.2f}" for p in ps]
            except Exception as e:
                lineas.append(f"MT5 error: {e}")
        lineas.append(f"Último ciclo: {est['ultimo_ciclo'] or '—'} (horario {s.hora_inicio}:00–{s.hora_fin}:00 El Salvador)")
        return "\n".join(lineas)
    return "Comandos: /estado /pausa /reanudar /cerrar_todo"


# --------------------------------------------------------------- servicio
def proximo_ciclo(s, ahora: datetime) -> datetime:
    """Próximo inicio de turno dentro del horario, en hora local (en punto: +20 s por el cierre de la vela H1)."""
    from datetime import timedelta
    seg = segundos_ciclo(s)
    if seg < 60:
        loc = ahora.astimezone(ZoneInfo(s.tz_local)).replace(microsecond=0)
        loc = loc.replace(second=loc.second - loc.second % seg)
        for _ in range(48 * 3600 // seg):
            loc += timedelta(seconds=seg)
            if s.hora_inicio <= loc.hour <= s.hora_fin:
                return loc.replace(second=20) if (loc.minute, loc.second) == (0, 0) else loc
        return loc
    m = minutos_ciclo(s)
    loc = ahora.astimezone(ZoneInfo(s.tz_local)).replace(second=0, microsecond=0)
    loc = loc.replace(minute=loc.minute - loc.minute % m)
    for _ in range(48 * 60 // m):
        loc += timedelta(minutes=m)
        if s.hora_inicio <= loc.hour <= s.hora_fin:
            return loc.replace(second=20) if loc.minute == 0 else loc
    return loc


def foto_cuenta(s, mt: MT5 | None, est: Estado) -> dict:
    """Instantánea para el panel (la toma el hilo principal: MT5 nunca se usa desde el hilo del panel)."""
    sqz_abren = ([x for x in (getattr(s, "squeeze_simbolos", None) or sqz.SIMBOLOS_ACTIVOS) if x not in sqz.SIMBOLOS_PAUSADOS]
                 if getattr(s, "squeeze_h1", True) else [])
    ahora = datetime.now(timezone.utc)
    d = {"latido": ahora.isoformat(timespec="seconds"), "modo": s.modo, "pausado": bool(est["pausado"]),
         "ultimo_ciclo": est["ultimo_ciclo"], "proximo_ciclo": proximo_ciclo(s, ahora).isoformat(timespec="seconds"),
         "horario": "24 h" if (s.hora_inicio, s.hora_fin) == (0, 23) else f"{s.hora_inicio}:00–{s.hora_fin}:59",
         "ciclo_min": minutos_ciclo(s), "ciclo_seg": segundos_ciclo(s), "ciclo_texto": texto_ciclo(s), "mt5_ok": False, "agil": bool(getattr(s, "agil", False)), "max_ops_dia": s.max_ops_dia,
         "min_confianza": s.min_confianza, "magic": s.magic, "simbolo": s.symbol, "simbolos": list(s.simbolos),
         "max_ops_dia_instrumento": s.max_ops_dia,
         # el panel escribe «sin límite» en vez del número cuando el tope está desactivado (demo, 0)
         "sin_limite_ops": sin_tope(s.max_ops_dia, s.modo),
         "sin_limite_posiciones": sin_tope(s.max_posiciones, s.modo),
         "stop_diario_texto": texto_tope(s.stop_diario_pct, s.modo, "%"), "limites_texto": texto_limites(s),
         # umbral/margen del consenso de cada instrumento (el panel pinta el del que esté mirando)
         "umbral_consenso": {x: [umbral_consenso(s, x), margen_consenso(s, x)] for x in s.simbolos},
         "min_confianza_simbolo": {x: min_confianza_de(s, x) for x in s.simbolos},
         "umbrales_consenso_texto": texto_umbrales_consenso(s),
         "mom_h1": {"activo": True, "simbolos": [x for x in mom.SIMBOLOS_ACTIVOS if x not in mom.SIMBOLOS_PAUSADOS], "pausados": list(mom.SIMBOLOS_PAUSADOS), "riesgo_pct": mom.ParamsMOM().riesgo_pct, "abiertas": len(est.d.get("mom_abiertas") or {})},
         "orb_gold": {"activo": True, "estado": "EXPERIMENTAL", "simbolos": list(orb_gold.SIMBOLOS_ACTIVOS), "riesgo_pct": orb_gold.ParamsORB().riesgo_pct, "abiertas": len(est.d.get("orb_abiertas") or {})},
         "squeeze_h1": {"activo": bool(sqz_abren), "simbolos": sqz_abren, "pausados": list(sqz.SIMBOLOS_PAUSADOS), "riesgo_pct": sqz.ParamsSQZ().riesgo_pct, "abiertas": len(est.d.get("sqz_abiertas") or {})},
         "agil_desactivados": list(AGIL_SIMBOLOS_DESACTIVADOS)}
    if mt is None:
        return d
    try:
        a, t = mt.cuenta(), mt.tick()
        dia = mt.resumen_dia(ahora.astimezone(ZoneInfo(s.tz_local)).date())
        ps = mt.posiciones_propias_todas()
        d.update(mt5_ok=True, demo=mt.es_demo(), balance=a.balance, equity=a.equity, moneda=a.currency,
                 bid=t.bid, ask=t.ask, spread=round(t.ask - t.bid, 2), ops_hoy=dia["ops_hoy"],
                 max_ops_dia=s.max_ops_dia * len(s.simbolos), pnl_hoy=round(dia["pnl_hoy"], 2),
                 realizado_hoy=round(dia["realizado"], 2), flotante_hoy=round(dia["flotante"], 2),
                 operaciones_hoy=dia.get("operaciones", []),
                 posiciones=[{"ticket": p.ticket, "simbolo": p.symbol, "lado": "COMPRA" if p.type == 0 else "VENTA",
                              "volumen": p.volume, "precio": p.price_open, "sl": p.sl, "tp": p.tp,
                              "pnl": round(p.profit, 2)} for p in ps])
        try:
            from .atribucion import registrar_operaciones_cerradas
            cerradas = list(dia.get("operaciones") or [])
            fn_rec = getattr(mt, "operaciones_cerradas_recientes", None)
            if callable(fn_rec):
                cerradas.extend(fn_rec(dias=3) or [])
            registrar_operaciones_cerradas(s.data_dir, cerradas)
        except Exception as e:
            log.debug("No se pudieron persistir operaciones cerradas: %s", e)
        ultimos = est.d.get("instrumentos", {})
        instr = []
        hoy = ahora.astimezone(ZoneInfo(s.tz_local)).date()
        for sym in s.simbolos:
            m = mt.para(sym)
            dep_i = f2.despliegue(sym)
            fila = {"simbolo": sym, "nombre": NOMBRE.get(sym, sym), "max_spread": tope_spread(s, sym),
                    "estrategia": dep_i.get("familia"), "estado_estrategia": dep_i["estado"],
                    "ultimo": ultimos.get(sym), "votos": (est.d.get("votos") or {}).get(sym),
                    # Sin esto el panel pintaba «▼ VENTA 70 ✓ listo» para el CONSENSO, que está
                    # CORTADA desde el 12-dic (ADR-0017). El marcador solo comparaba puntos contra
                    # el umbral, así que anunciaba como lista una familia que no puede abrir nada.
                    # El front no puede deducirlo: tiene que venir de la función que lo DECIDE.
                    "consenso_activo": consenso_activo(s, sym),
                    "consenso_estado": consenso_despliegue().get("estado", "SOMBRA")}
            try:
                ti, inf = m.tick(), m.info()
                fila.update(bid=ti.bid, ask=ti.ask, spread=round(ti.ask - ti.bid, inf.digits), digitos=inf.digits,
                            abierto=m.mercado_abierto(), ops_hoy=m.resumen_dia(hoy, simbolo=sym)["ops_hoy"],
                            posiciones=sum(1 for p in ps if p.symbol == sym),
                            pnl=round(sum(p.profit for p in ps if p.symbol == sym), 2))
            except Exception as e:
                fila["error"] = str(e)[:120]
            instr.append(fila)
        d["instrumentos"] = instr
    except Exception as e:
        d["error"] = str(e)[:200]
    return d


def datos_grafico(mt: MT5, n: int = 250) -> dict:
    """Velas M15/H1/H4 cerradas + vela en curso, EMA20/80 y cruces, para el gráfico del panel (tiempos en ms UTC)."""
    import pandas as pd
    from .indicators import ema as _ema
    from .mt5_client import TZ_SERVER

    out = {"simbolo": mt.symbol}
    inf = mt.info()
    dg = int(inf.digits) if inf is not None else 2
    for tf in ("H4", "H1", "M15"):
        df = mt.velas(tf, VENTANA.get(tf, 300))
        try:
            df_viva = mt.velas(tf, 1, incluir_actual=True)
            if df_viva is not None and len(df_viva) > 0:
                df = pd.concat([df, df_viva])
                df = df[~df.index.duplicated(keep="last")].sort_index()
        except TypeError:
            pass
        except Exception:
            pass
        e20, e80 = _ema(df["close"], 20), _ema(df["close"], 80)
        diff = (e20 - e80).to_numpy()
        utc = df.index.tz_localize(TZ_SERVER, ambiguous="NaT", nonexistent="shift_forward").tz_convert("UTC")
        ms = utc.as_unit("ms").asi8.tolist()
        velas, cruces = [], []
        ini = max(0, len(df) - n)
        for i in range(ini, len(df)):
            if ms[i] is None or pd.isna(utc[i]):
                continue
            velas.append([ms[i], round(float(df["open"].iloc[i]), dg), round(float(df["high"].iloc[i]), dg),
                          round(float(df["low"].iloc[i]), dg), round(float(df["close"].iloc[i]), dg),
                          None if pd.isna(e20.iloc[i]) else round(float(e20.iloc[i]), dg),
                          None if pd.isna(e80.iloc[i]) else round(float(e80.iloc[i]), dg)])
            if i > 0 and not (pd.isna(diff[i]) or pd.isna(diff[i - 1])) and (diff[i] > 0) != (diff[i - 1] > 0):
                cruces.append({"t": ms[i], "lado": "alcista" if diff[i] > 0 else "bajista",
                               "precio": round(float(df["close"].iloc[i]), dg)})
        out[tf] = {"velas": velas, "cruces": cruces}
    out["digitos"] = dg
    out["generado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return out


def _anotar(est: Estado, sym: str, fila: dict | None = None, estado: str | None = None, simulacro: bool = False) -> None:
    """Última decisión por instrumento (para el panel y /estado)."""
    with est._lock:
        _anotar_unlocked(est, sym, fila, estado, simulacro)


def _anotar_unlocked(est: Estado, sym: str, fila: dict | None = None, estado: str | None = None, simulacro: bool = False) -> None:
    todos = dict(est.d.get("instrumentos", {}))
    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if fila is not None:
        todos[sym] = {"t": ahora, "accion": fila.get("accion"), "confianza": fila.get("confianza"),
                      "ejecutada": bool(fila.get("ejecutada")), "motivo_ejecucion": fila.get("motivo_ejecucion"),
                      "simulacro": simulacro}
    else:
        todos[sym] = {**(todos.get(sym) or {}), "t_estado": ahora, "estado": estado}
    est["instrumentos"] = todos


def _anotar_votos(est: Estado, sym: str, cons_info: dict, estrategia_aplica: bool) -> None:
    """Puntuación de cada agente por instrumento (último ciclo con mercado abierto), para el panel."""
    with est._lock:
        _anotar_votos_unlocked(est, sym, cons_info, estrategia_aplica)


def _anotar_votos_unlocked(est: Estado, sym: str, cons_info: dict, estrategia_aplica: bool) -> None:
    todos = dict(est.d.get("votos", {}))
    todos[sym] = {**cons_info, "t": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "estrategia_aplica": bool(estrategia_aplica)}
    est["votos"] = todos


def ciclo_mesa(s, mt: MT5, tg: Telegram, est: Estado, ahora: datetime | None = None, simulacro: bool = False,
               pausa_visual: float = 0.0, hechos: set | None = None) -> list[dict]:
    pendientes = [sym for sym in s.simbolos if hechos is None or sym not in hechos]
    if not pendientes:
        return []
    hechos_lock = threading.Lock()
    def _correr(sym: str) -> dict | None:
        m = mt.para(sym)
        if not m.mercado_abierto():
            log.info("%s: mercado cerrado, sin ciclo", sym)
            _anotar(est, sym, estado="mercado cerrado")
            res = None
        else:
            fila = ciclo(s, m, tg, est, ahora, simulacro=simulacro, pausa_visual=pausa_visual)
            _anotar(est, sym, fila, simulacro=simulacro)
            res = fila
        if hechos is not None:
            with hechos_lock:
                hechos.add(sym)
        return res
    if len(pendientes) == 1 or pausa_visual >= 1.0:
        return [f for sym in pendientes if (f := _correr(sym)) is not None]
    filas, err_mt5 = [], None
    with ThreadPoolExecutor(max_workers=len(pendientes), thread_name_prefix="mesa-sym") as pool:
        for sym, fut in [(sym, pool.submit(_correr, sym)) for sym in pendientes]:
            try:
                f = fut.result()
                if f is not None:
                    filas.append(f)
            except MT5Error as e:
                if err_mt5 is None:
                    err_mt5 = e
    if err_mt5 is not None:
        raise err_mt5
    return filas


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



# Alertas automáticas de Plan de Entrada SMC desactivadas: Telegram solo avisa cuando MESA abre
# una operación real. El gráfico (/grafico) y el botón bajo demanda 🎯 Plan siguen 100% activos.
PLAN_TELEGRAM_AUTO = False
PLAN_TELEGRAM_COOLDOWN_SEG = 1800.0


def notificar_senal_ejecutada(
    *,
    ejecutada: bool,
    alerta_estrategia_enviada: bool,
    msg_id_est: int | None,
    tg: Telegram,
    est,
    sym: str,
    clave_av: str,
    motivo: str,
    dec,
    riesgo_usd: float,
    vol: float,
    modo: str,
    ejecucion: str,
    noticias: str,
    sentimiento: str,
    digitos: int = 2,
) -> tuple[int | None, str]:
    """Envía alerta de entrada por Telegram SOLO cuando MESA realmente abrió una operación en MT5."""
    avisos = dict(est.d.get("avisos", {}))
    if alerta_estrategia_enviada:
        avisos[sym] = clave_av
        est["avisos"] = avisos
        return msg_id_est, f"{motivo}; telegram={'ok' if msg_id_est else 'fallo'}"
    if not ejecutada:
        return None, f"{motivo}; telegram=omitida (no ejecutada)"
    msg_id = tg.enviar(formatear_senal(dec, sym, riesgo_usd, vol, modo, ejecucion,
                                       noticias, sentimiento, digitos=digitos))
    avisos[sym] = clave_av
    est["avisos"] = avisos
    return msg_id, f"{motivo}; telegram={'ok' if msg_id else 'fallo'}"


def _tolerancia_plan_telegram(simbolo: str) -> float:
    u = str(simbolo or "").strip().upper()
    if u == "BTCUSD":
        return 25.0
    if u == "US100CASH":
        return 5.0
    if u == "ETHUSD":
        return 3.0
    if u in ("GOLD", "XAUUSD"):
        return 1.0
    return 0.001


def _clave_plan_telegram(simbolo: str, plan: dict) -> str:
    u = str(simbolo or "").strip().upper()
    paso = 10.0 if u == "BTCUSD" else (1.0 if u in ("GOLD", "XAUUSD", "ETHUSD", "US100CASH") else 0.0005)
    def _q(val) -> str:
        if val is None:
            return "-"
        return f"{round(float(val) / paso) * paso:.4f}"
    zona = plan.get("entrada_zona")
    if isinstance(zona, (list, tuple)) and len(zona) >= 2 and zona[0] is not None and zona[1] is not None:
        ent_txt = f"{_q(zona[0])}:{_q(zona[1])}"
    else:
        ent_txt = _q(plan.get("entrada"))
    tp_ref = plan.get("tp") if plan.get("tp") is not None else plan.get("tp1")
    return f"{u}|{str(plan.get('accion') or '').upper()}|{str(plan.get('lado') or '').upper()}|{ent_txt}|{_q(plan.get('sl'))}|{_q(tp_ref)}"


def notificar_plan_entrada_desde_plan(
    plan: dict | None,
    simbolo: str,
    tg: Telegram,
    est,
    *,
    tf: str = "M15",
    digitos: int = 2,
    cooldown_seg: float = PLAN_TELEGRAM_COOLDOWN_SEG,
    ahora_ts: float | None = None,
    permitir_auto: bool = PLAN_TELEGRAM_AUTO,
) -> int | None:
    """Envía por Telegram un Plan de Entrada SMC accionable (desactivado por defecto: solo bajo demanda en 🎯 Plan)."""
    if not permitir_auto or not tg.activo or not es_plan_entrada_accionable(plan):
        return None
    assert plan is not None
    ts = float(time.time() if ahora_ts is None else ahora_ts)
    clave = _clave_plan_telegram(simbolo, plan)
    accion = str(plan.get("accion") or "").upper()
    lado = str(plan.get("lado") or "").upper()
    entrada = float(plan["entrada"])
    sl = float(plan["sl"])
    tp_ref = float(plan["tp"]) if plan.get("tp") is not None else float(plan["tp1"])

    planes = dict(est.d.get("planes_tg_enviados", {}))
    prev = planes.get(simbolo)
    if isinstance(prev, dict):
        if prev.get("clave") == clave:
            return None
        tol = _tolerancia_plan_telegram(simbolo)
        if (
            prev.get("lado") == lado
            and prev.get("accion") == accion
            and (ts - float(prev.get("ts") or 0.0)) < cooldown_seg
            and abs(entrada - float(prev.get("entrada") or 0.0)) <= tol
            and abs(sl - float(prev.get("sl") or 0.0)) <= tol
        ):
            return None

    texto = formatear_plan_entrada_telegram(plan, simbolo, tf=tf, digitos=digitos)
    if not texto:
        return None
    msg_id = tg.enviar(texto)
    if msg_id is not None:
        planes[simbolo] = {
            "clave": clave,
            "ts": ts,
            "accion": accion,
            "lado": lado,
            "entrada": entrada,
            "sl": sl,
            "tp": tp_ref,
        }
        est["planes_tg_enviados"] = planes
    return msg_id


def notificar_plan_entrada_grafico(
    data_dir: Path,
    simbolo: str,
    tg: Telegram,
    est,
    *,
    tf: str = "M15",
    velas: int = 250,
    cooldown_seg: float = PLAN_TELEGRAM_COOLDOWN_SEG,
    ahora_ts: float | None = None,
    permitir_auto: bool = PLAN_TELEGRAM_AUTO,
) -> int | None:
    """Evalúa el Plan de Entrada SMC del gráfico (/grafico); el envío automático está desactivado por defecto."""
    if not permitir_auto or not tg.activo:
        return None
    from .estructura_grafico import construir_analisis_grafico
    analisis = construir_analisis_grafico(data_dir, simbolo=simbolo, tf=tf, velas=velas)
    return notificar_plan_entrada_desde_plan(
        analisis.get("plan_entrada"),
        simbolo,
        tg,
        est,
        tf=tf,
        digitos=int(analisis.get("digitos") or 2),
        cooldown_seg=cooldown_seg,
        ahora_ts=ahora_ts,
        permitir_auto=permitir_auto,
    )


def servicio(s) -> None:
    est = Estado(s.data_dir / "state.json")
    tg = Telegram(s.tg_token, s.tg_chat_id)
    mt: MT5 | None = None
    mt_ref: list[MT5 | None] = [None]
    alertas = Alertas()
    intentado = ""          # hora cuyo ciclo falló al menos una vez
    omitido_avisado = ""
    ultima_foto = 0.0
    ultimo_grafico = 0.0
    ultima_instancia = 0.0      # revisión de doble instancia: la 1.ª, al arrancar
    recortar_eventos(s.data_dir / "eventos.jsonl")
    from .panel import iniciar_en_hilo, tomar_orden
    from .miniapp import iniciar_en_hilo as iniciar_miniapp
    iniciar_en_hilo(s.data_dir, s.log_dir, s.panel_port)
    iniciar_miniapp(s.data_dir, s.tg_token, s.tg_chat_id, s.miniapp_port)
    hechos: tuple[str, set] = ("", set())      # (hora, instrumentos ya analizados en esa hora)
    cada = texto_ciclo(s)
    horario = "24 h" if (s.hora_inicio, s.hora_fin) == (0, 23) else f"{s.hora_inicio}:00–{s.hora_fin}:59"
    ultimo_recorte = time.time()
    estr = ", ".join(f"{x} {f2.despliegue(x).get('familia') or ''} {f2.despliegue(x)['estado']}".replace("  ", " ")
                     for x in s.simbolos)
    topes = texto_limites(s)
    log.info("Límites de cantidad: %s", topes)
    log.info("Umbral consenso por instrumento: %s", texto_umbrales_consenso(s))
    from .telegram_control import ControlTelegram, ControlTelegramPoller, teclado_principal
    poller_tg: ControlTelegramPoller | None = None
    if s.tg_comandos and tg.activo:
        ctrl_tg = ControlTelegram(s, tg, est, lambda: mt_ref[0])
        poller_tg = ControlTelegramPoller(ctrl_tg)
        poller_tg.iniciar()
        ctrl_tg._enviar(
            f"🏦 Mesa iniciada. MODO={s.modo}. Estrategias: {estr} (ninguna con ventaja demostrada). "
            f"Análisis {cada}, {horario} (El Salvador).\nLímites: {topes}.\n"
            "Control interactivo por Telegram ACTIVO.",
            reply_markup=teclado_principal(),
        )
    else:
        tg.enviar(f"🏦 Mesa iniciada. MODO={s.modo}. Estrategias: {estr} (ninguna con ventaja demostrada). "
                  f"Análisis {cada}, {horario} (El Salvador).\nLímites: {topes}."
                  + ("" if s.tg_comandos else " Comandos de Telegram desactivados (TELEGRAM_COMANDOS=0)."))
    while True:
        toca, clave = False, ""
        try:
            ahora = datetime.now(timezone.utc)
            toca, clave = toca_ciclo(s, ahora, est["ultimo_ciclo"])
            if (not toca and segundos_ciclo(s) >= 3600 and intentado == clave and est["ultimo_ciclo"] != clave
                    and omitido_avisado != clave):
                omitido_avisado = clave           # pasó la ventana de reintento sin éxito
                tg.enviar(f"⚠️ Mesa BTC: ciclo de las {clave[-2:]}:00 omitido (MT5 no respondió en 15 min).")
            if mt is None or (toca and not mt.viva()):
                log.info("Conectando con MT5...")
                mt = MT5(s)
                mt.conectar()
                mt_ref[0] = mt
            if mt is not None and time.time() - ultima_instancia >= 600:
                ultima_instancia = time.time()
                try:
                    aviso = instancia.revisar(s, mt, est)
                    if aviso:
                        tg.enviar(aviso)
                except Exception as e:
                    log.warning("Revisión de doble instancia falló: %s", e)
            if toca:
                if hechos[0] != clave:
                    hechos = (clave, set())
                ciclo_mesa(s, mt, tg, est, ahora, pausa_visual=pausa_efectiva(s), hechos=hechos[1])
                est["ultimo_ciclo"] = clave      # solo se marca cuando TODOS los instrumentos terminaron bien
                ultima_foto = 0.0
            orden = tomar_orden(s.data_dir)
            if orden == "analizar":
                log.info("Panel: simulacro solicitado")
                ciclo_mesa(s, mt, tg, est, simulacro=True, pausa_visual=max(s.pausa_visual, 1.0))
                ultima_foto = 0.0
            elif orden in ("pausa", "reanudar"):
                tg.enviar(procesar_comando("/" + orden, s, mt, est) + " (desde el panel)")
                ultima_foto = 0.0
            if mt is not None and time.time() - ultimo_grafico >= 60:
                ultimo_grafico = time.time()
                for i, sym in enumerate(s.simbolos):
                    try:
                        m_sym = mt.para(sym)
                        g = datos_grafico(m_sym)
                        escribir_json(s.data_dir / f"grafico_{sym}.json", g)
                        if i == 0:
                            escribir_json(s.data_dir / "grafico.json", g)
                        # Plan de Entrada SMC es solo guía visual del gráfico y consulta bajo demanda (botón 🎯 Plan);
                        # no se envía automáticamente por Telegram para avisar únicamente operaciones reales abiertas.
                        if PLAN_TELEGRAM_AUTO and tg.activo and m_sym.mercado_abierto():
                            notificar_plan_entrada_grafico(s.data_dir, sym, tg, est, permitir_auto=True)
                    except Exception as e:
                        log.warning("Gráfico %s no actualizado: %s", sym, e)
            if time.time() - ultimo_recorte >= 3600:
                ultimo_recorte = time.time()
                recortar_eventos(s.data_dir / "eventos.jsonl")
                if mt is not None:
                    try:
                        from . import vigilancia
                        estado_v = vigilancia.revisar(s, mt, tg)
                        loc_v = datetime.now(ZoneInfo(s.tz_local))
                        semana = loc_v.strftime("%G-W%V")
                        if loc_v.weekday() == 0 and loc_v.hour >= 8 and est.d.get("informe_semana") != semana:
                            tg.enviar(vigilancia.informe(estado_v))
                            est["informe_semana"] = semana
                    except Exception as e:
                        log.warning("Vigilancia falló: %s", e)
            if time.time() - ultima_foto >= 10:
                escribir_json(s.data_dir / "panel.json", foto_cuenta(s, mt, est))
                ultima_foto = time.time()
            # El control interactivo de Telegram corre en hilo daemon (ControlTelegramPoller)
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
                mt_ref[0] = None
                try:
                    escribir_json(s.data_dir / "panel.json", foto_cuenta(s, None, est))
                except Exception:
                    pass
                time.sleep(25)
            aviso = alertas.error(str(e), time.time())
            if aviso:
                tg.enviar(aviso)
        time.sleep(1)
