"""Sizing y límites duros. Funciones puras: se prueban sin MT5."""
from __future__ import annotations

import math
from dataclasses import dataclass


def lotes(balance: float, riesgo_pct: float, dist_sl: float, tick_value: float, tick_size: float,
          vol_min: float, vol_step: float, vol_max: float) -> float:
    """Lotes para arriesgar `riesgo_pct`% del balance si salta el SL. Redondea HACIA ABAJO.

    Si ni el lote mínimo cabe dentro del riesgo, devuelve 0.0 (no se opera: nunca se excede el riesgo).
    """
    if min(balance, riesgo_pct, dist_sl, tick_value, tick_size, vol_step) <= 0:
        return 0.0
    riesgo_usd = balance * riesgo_pct / 100.0
    perdida_por_lote = dist_sl / tick_size * tick_value
    bruto = riesgo_usd / perdida_por_lote
    pasos = math.floor(bruto / vol_step + 1e-9)
    vol = round(pasos * vol_step, 8)
    vol = min(vol, vol_max)
    return vol if vol >= vol_min - 1e-12 else 0.0


@dataclass
class Contexto:
    modo: str                  # solo_senales | demo | real
    cuenta_demo: bool
    pausado: bool
    confianza: int
    spread_usd: float
    posiciones_propias: int
    ops_hoy: int
    pnl_hoy: float             # realizado + flotante de posiciones propias, USD
    balance_inicio_dia: float
    tiene_sl_tp: bool = True
    # cartera (todos los instrumentos propios, magic de la Mesa)
    posiciones_globales: int = 0
    ops_hoy_global: int = 0
    perdidas_seguidas_hoy: int = 0
    perdidas_simbolo_hoy: int = 0
    riesgo_abierto_usd: float = 0.0    # pérdida si saltan TODOS los SL abiertos (0 si el SL ya está en ganancia)
    riesgo_nuevo_usd: float = 0.0      # pérdida si salta el SL de la orden propuesta
    dist_sl: float = 0.0               # distancia entrada→SL en precio, MISMAS unidades que spread_usd
    cierres_ajenos_hoy: int = 0        # posiciones NUESTRAS que ha cerrado otro hoy (ni la Mesa ni su SL/TP)


@dataclass(frozen=True)
class Limites:
    min_confianza: int = 70
    max_spread_usd: float = 80.0
    max_posiciones: int = 1
    max_ops_dia: int = 3
    stop_diario_pct: float = 1.0
    max_posiciones_global: int = 6
    max_ops_dia_global: int = 12
    max_perdidas_seguidas: int = 3
    max_perdidas_simbolo_dia: int = 2
    max_riesgo_abierto_pct: float = 1.50
    min_sl_spreads: float = 4.0        # el SL debe estar al menos a N spreads de la entrada
    max_cierres_ajenos: int = 2        # si otro nos cierra tantas posiciones hoy, se deja de abrir


SIN_LIMITE = 0            # valor que desactiva un tope de CANTIDAD (solo en MODO=demo)
SIN_LIMITE_TXT = "sin límite"


def sin_tope(valor: float, modo: str) -> bool:
    """¿Este límite de cantidad está desactivado?

    SOLO en MODO=demo y SOLO con 0 (o menos): mientras se ajustan las estrategias la mesa opera sin topes de
    cantidad (ver config.py, donde 0 es además el valor por defecto en demo).
    En MODO=real 0 NO significa «sin límite»: sigue siendo un tope de 0, exactamente como antes.

    No afecta a nada que no sea cantidad: riesgo por operación, SL/TP, spread, MIN_RR, MIN_CONFIANZA y la regla
    anti-entrada tardía siguen igual en los dos modos."""
    return modo == "demo" and valor <= 0


def texto_tope(valor: float, modo: str, sufijo: str = "") -> str:
    """Cómo se escribe un tope en el panel, el log y Telegram: «sin límite» o su valor."""
    return SIN_LIMITE_TXT if sin_tope(valor, modo) else f"{valor:g}{sufijo}"


def riesgo_abierto_excedido(c: "Contexto", lim: "Limites") -> bool:
    if sin_tope(lim.max_riesgo_abierto_pct, c.modo):
        return False
    return c.balance_inicio_dia > 0 and (c.riesgo_abierto_usd + c.riesgo_nuevo_usd
                                         > c.balance_inicio_dia * lim.max_riesgo_abierto_pct / 100.0 + 1e-9)


def stop_diario_alcanzado(pnl_hoy: float, balance_inicio_dia: float, stop_pct: float) -> bool:
    return balance_inicio_dia > 0 and pnl_hoy <= -balance_inicio_dia * stop_pct / 100.0


def sl_demasiado_cerca(c: "Contexto", lim: "Limites") -> bool:
    """Un SL pegado al spread se lo come el deslizamiento al saltar.

    Medido en las salidas por stop reales de la Mesa: a 15-75 spreads de distancia el deslizamiento es de
    0,01-0,02 R; a 5,8 spreads sube a 0,12 R y a 4,3 spreads, a 0,25 R —un cuarto del riesgo—. En R duele
    el doble si el stop mide la mitad, porque R ES el stop. Y un stop ceñido salta en movimientos rápidos,
    que es justo cuando el libro se vacía.

    Sobre las 1.438 operaciones de DON con el deslizamiento modelado, exigir 4 spreads baja la caída
    máxima de 55,3 R a 38,0 R (un 31 % menos) a cambio del 2 % del rendimiento total; el PF sube de 1,63
    a 1,77. Cualquier mínimo de 3 en adelante da la misma caída, así que el 4 no es un valor delicado."""
    if sin_tope(lim.min_sl_spreads, c.modo) or c.spread_usd <= 0 or c.dist_sl <= 0:
        return False
    return c.dist_sl < lim.min_sl_spreads * c.spread_usd


def puede_operar(c: Contexto, lim: Limites = Limites()) -> tuple[bool, str]:
    """Devuelve (True, 'ok') o (False, motivo). El orden importa solo para el mensaje."""
    if c.modo == "solo_senales":
        return False, "MODO=solo_senales"
    if c.modo not in ("demo", "real"):
        return False, f"MODO desconocido {c.modo!r}"
    if not c.cuenta_demo and c.modo != "real":
        return False, "cuenta NO demo y MODO != real"
    if c.modo == "demo" and not c.cuenta_demo:
        return False, "MODO=demo pero la cuenta no es demo"
    if c.pausado:
        return False, "pausado por /pausa"
    if not c.tiene_sl_tp:
        return False, "orden sin SL/TP"
    if c.confianza < lim.min_confianza:
        return False, f"confianza {c.confianza} < {lim.min_confianza}"
    if c.spread_usd > lim.max_spread_usd:
        return False, f"spread {c.spread_usd:.0f} > {lim.max_spread_usd:.0f}"
    if sl_demasiado_cerca(c, lim):
        return False, (f"SL a {c.dist_sl / c.spread_usd:.1f} spreads de la entrada "
                       f"(mínimo {lim.min_sl_spreads:g})")
    if not sin_tope(lim.max_posiciones, c.modo) and c.posiciones_propias >= lim.max_posiciones:
        return False, f"ya hay {c.posiciones_propias} posición propia abierta"
    if not sin_tope(lim.max_ops_dia, c.modo) and c.ops_hoy >= lim.max_ops_dia:
        return False, f"{c.ops_hoy} operaciones hoy (máx {lim.max_ops_dia})"
    if not sin_tope(lim.stop_diario_pct, c.modo) and stop_diario_alcanzado(c.pnl_hoy, c.balance_inicio_dia,
                                                                          lim.stop_diario_pct):
        return False, f"stop diario: PnL hoy {c.pnl_hoy:.2f} <= -{lim.stop_diario_pct}%"
    if not sin_tope(lim.max_posiciones_global, c.modo) and c.posiciones_globales >= lim.max_posiciones_global:
        return False, f"cartera: {c.posiciones_globales} posiciones abiertas (máx {lim.max_posiciones_global})"
    if not sin_tope(lim.max_ops_dia_global, c.modo) and c.ops_hoy_global >= lim.max_ops_dia_global:
        return False, f"cartera: {c.ops_hoy_global} operaciones hoy (máx {lim.max_ops_dia_global})"
    if not sin_tope(lim.max_perdidas_seguidas, c.modo) and c.perdidas_seguidas_hoy >= lim.max_perdidas_seguidas:
        return False, f"cartera: {c.perdidas_seguidas_hoy} pérdidas seguidas hoy (máx {lim.max_perdidas_seguidas})"
    if not sin_tope(lim.max_perdidas_simbolo_dia, c.modo) and c.perdidas_simbolo_hoy >= lim.max_perdidas_simbolo_dia:
        return False, f"símbolo pausado hoy: {c.perdidas_simbolo_hoy} pérdidas en el mismo símbolo (máx {lim.max_perdidas_simbolo_dia})"
    if not sin_tope(lim.max_cierres_ajenos, c.modo) and c.cierres_ajenos_hoy >= lim.max_cierres_ajenos:
        return False, (f"otro sistema ha cerrado {c.cierres_ajenos_hoy} posiciones nuestras hoy "
                       f"(máx {lim.max_cierres_ajenos}): abrir más solo alimenta la fuga")
    if riesgo_abierto_excedido(c, lim):
        return False, (f"cartera: riesgo abierto {c.riesgo_abierto_usd + c.riesgo_nuevo_usd:.2f} USD "
                       f"> {lim.max_riesgo_abierto_pct}% del balance")
    return True, "ok"


def evaluar_filtros(c: Contexto, lim: Limites = Limites()) -> list[dict]:
    """SOLO PARA MOSTRAR: cada filtro duro con su resultado, en el mismo orden y con las mismas condiciones
    que `puede_operar` (que sigue siendo la única que decide). Un test garantiza que ambos coinciden."""
    demo_ok = not (c.modo == "demo" and not c.cuenta_demo) and not (not c.cuenta_demo and c.modo != "real")
    # topes desactivados (0 en demo): el filtro se muestra como «sin límite» y siempre en verde
    s_pos = sin_tope(lim.max_posiciones, c.modo)
    s_ops = sin_tope(lim.max_ops_dia, c.modo)
    s_stop = sin_tope(lim.stop_diario_pct, c.modo)
    s_posg = sin_tope(lim.max_posiciones_global, c.modo)
    s_opsg = sin_tope(lim.max_ops_dia_global, c.modo)
    s_per = sin_tope(lim.max_perdidas_seguidas, c.modo)
    s_psym = sin_tope(lim.max_perdidas_simbolo_dia, c.modo)
    s_rie = sin_tope(lim.max_riesgo_abierto_pct, c.modo)
    s_sl = sin_tope(lim.min_sl_spreads, c.modo)
    s_caj = sin_tope(lim.max_cierres_ajenos, c.modo)
    return [
        {"filtro": "Modo permite operar", "ok": c.modo in ("demo", "real"), "detalle": f"MODO={c.modo}"},
        {"filtro": "Cuenta compatible con el modo", "ok": demo_ok,
         "detalle": f"cuenta {'DEMO' if c.cuenta_demo else 'REAL'} · modo {c.modo}"},
        {"filtro": "Órdenes no pausadas", "ok": not c.pausado, "detalle": "pausado" if c.pausado else "activo"},
        {"filtro": "Orden con SL y TP", "ok": c.tiene_sl_tp, "detalle": "sí" if c.tiene_sl_tp else "no"},
        {"filtro": f"Confianza ≥ {lim.min_confianza}", "ok": c.confianza >= lim.min_confianza,
         "detalle": str(c.confianza)},
        {"filtro": f"Spread ≤ {lim.max_spread_usd:.0f} USD", "ok": c.spread_usd <= lim.max_spread_usd,
         "detalle": f"{c.spread_usd:.0f} USD"},
        {"filtro": f"SL ≥ {lim.min_sl_spreads:g} spreads de la entrada" if not s_sl else
                   f"Distancia mínima del SL: {SIN_LIMITE_TXT}",
         "ok": not sl_demasiado_cerca(c, lim),
         "detalle": (f"{c.dist_sl / c.spread_usd:.1f} spreads" if c.spread_usd > 0 and c.dist_sl > 0 else "—")},
        {"filtro": f"Posiciones propias: {SIN_LIMITE_TXT}" if s_pos else f"Posiciones propias < {lim.max_posiciones}",
         "ok": s_pos or c.posiciones_propias < lim.max_posiciones, "detalle": str(c.posiciones_propias)},
        {"filtro": f"Operaciones hoy: {SIN_LIMITE_TXT}" if s_ops else f"Operaciones hoy < {lim.max_ops_dia}",
         "ok": s_ops or c.ops_hoy < lim.max_ops_dia, "detalle": str(c.ops_hoy)},
        {"filtro": f"Stop diario: {SIN_LIMITE_TXT}" if s_stop else f"Stop diario −{lim.stop_diario_pct}% no alcanzado",
         "ok": s_stop or not stop_diario_alcanzado(c.pnl_hoy, c.balance_inicio_dia, lim.stop_diario_pct),
         "detalle": f"PnL hoy {c.pnl_hoy:+.2f}"},
        {"filtro": f"Posiciones de la cartera: {SIN_LIMITE_TXT}" if s_posg else
                   f"Posiciones de la cartera < {lim.max_posiciones_global}",
         "ok": s_posg or c.posiciones_globales < lim.max_posiciones_global, "detalle": str(c.posiciones_globales)},
        {"filtro": f"Operaciones de la cartera hoy: {SIN_LIMITE_TXT}" if s_opsg else
                   f"Operaciones de la cartera hoy < {lim.max_ops_dia_global}",
         "ok": s_opsg or c.ops_hoy_global < lim.max_ops_dia_global, "detalle": str(c.ops_hoy_global)},
        {"filtro": f"Pérdidas seguidas hoy: {SIN_LIMITE_TXT}" if s_per else
                   f"Pérdidas seguidas hoy < {lim.max_perdidas_seguidas}",
         "ok": s_per or c.perdidas_seguidas_hoy < lim.max_perdidas_seguidas, "detalle": str(c.perdidas_seguidas_hoy)},
        {"filtro": f"Pérdidas símbolo hoy: {SIN_LIMITE_TXT}" if s_psym else
                   f"Pérdidas símbolo hoy < {lim.max_perdidas_simbolo_dia}",
         "ok": s_psym or c.perdidas_simbolo_hoy < lim.max_perdidas_simbolo_dia, "detalle": str(c.perdidas_simbolo_hoy)},
        {"filtro": f"Cierres ajenos hoy: {SIN_LIMITE_TXT}" if s_caj else
                   f"Cierres ajenos hoy < {lim.max_cierres_ajenos}",
         "ok": s_caj or c.cierres_ajenos_hoy < lim.max_cierres_ajenos,
         "detalle": str(c.cierres_ajenos_hoy)},
        {"filtro": f"Riesgo abierto: {SIN_LIMITE_TXT}" if s_rie else
                   f"Riesgo abierto ≤ {lim.max_riesgo_abierto_pct}% (con la orden nueva)",
         "ok": not riesgo_abierto_excedido(c, lim),
         "detalle": f"{c.riesgo_abierto_usd + c.riesgo_nuevo_usd:.2f} USD"},
    ]


# -------------------------------------------------- cartera / cuenta completa
GRUPOS_CORRELACION_DEFAULT: dict[str, tuple[str, ...]] = {
    "CRYPTO": ("BTCUSD", "ETHUSD"),
}


def _lado_posicion(pos) -> int:
    t = getattr(pos, "type", None)
    if t == 0:
        return 1
    if t == 1:
        return -1
    return 0


def grupo_correlacion_de(simbolo: str, grupos: dict[str, tuple[str, ...]] | None = None) -> str | None:
    """Devuelve el nombre del grupo de correlación al que pertenece simbolo (o None si no pertenece a ninguno)."""
    sym_u = (simbolo or "").strip().upper()
    if not sym_u:
        return None
    mapa = GRUPOS_CORRELACION_DEFAULT if grupos is None else grupos
    for nombre, miembros in mapa.items():
        if any((m or "").strip().upper() == sym_u for m in miembros):
            return nombre
    return None


def _es_manual(p) -> bool:
    """True si la posición es manual en MT5 (magic == 0)."""
    mg = getattr(p, "magic", None)
    if mg is None:
        return False
    try:
        return int(mg) == 0
    except (TypeError, ValueError):
        return False


def verificar_conflicto_cuenta(
    simbolo: str,
    lado: int,
    posiciones_cuenta: list,
    *,
    grupos_correlacion: dict[str, tuple[str, ...]] | None = None,
    max_posiciones_por_grupo: int = 1,
    bloquear_apilamiento_cuenta: bool = True,
    magic_propio: int | None = None,
    max_por_simbolo: int = 1,
    familia: str | None = None,
    familia_de=None,
) -> tuple[bool, str]:
    """Verifica conflictos a nivel CUENTA completa (todos los magics/EAs y manual):
    1. Anti-cobertura: jamás permite compra y venta simultáneas en el mismo símbolo (incluso si existe una posición manual magic=0).
    2. Anti-apilamiento: bloquea abrir misma dirección si ya existe posición abierta en el símbolo por un bot (propio o ajeno, magic != 0).
       Las posiciones manuales (magic == 0) permiten abrir otra operación en la misma dirección en el mismo instrumento.
       Con `max_por_simbolo` > 1 caben más posiciones de la Mesa en la misma dirección si son de familias DISTINTAS (ADR-0032).
       `familia_de(pos)` dice de quién es cada una; si alguna no se reconoce, se bloquea.
    3. Correlación por grupo: limita el máximo de símbolos distintos activos simultáneamente por bots (magic != 0) en activos correlacionados (p. ej. CRYPTO).
    """
    vistas: list = []
    tickets: set = set()
    for p in (posiciones_cuenta or []):
        tk = getattr(p, "ticket", id(p))
        if tk not in tickets:
            tickets.add(tk)
            vistas.append(p)
    if not vistas:
        return True, "ok"

    sym_u = (simbolo or "").strip().upper()
    mismo_simbolo = [p for p in vistas if (getattr(p, "symbol", "") or "").strip().upper() == sym_u] if sym_u else list(vistas)

    for p in mismo_simbolo:
        if _lado_posicion(p) == -lado:
            return False, "anti-cobertura: ya hay posición contraria abierta en este símbolo (no se abre compra y venta simultáneas)"

    if bloquear_apilamiento_cuenta and mismo_simbolo:
        no_manuales = [p for p in mismo_simbolo if not _es_manual(p)]
        if no_manuales:
            ajena = next((p for p in no_manuales if magic_propio is not None and getattr(p, "magic", None) != magic_propio), None)
            if ajena is not None:
                mg = getattr(ajena, "magic", 0)
                return False, (
                    f"BLOQUEADO_APILAMIENTO_SIMBOLO: ya hay posición abierta en {simbolo} en la misma dirección "
                    f"por otro bot (magic {mg}; máx 1 posición activa por símbolo)"
                )
            abiertas = {familia_de(p) for p in no_manuales} if familia and familia_de else {None}
            if len(no_manuales) >= max_por_simbolo or None in abiertas or familia in abiertas:
                return False, (
                    f"BLOQUEADO_APILAMIENTO_SIMBOLO: ya hay {len(no_manuales)} posición abierta en {simbolo or 'este símbolo'} "
                    f"(máx {max_por_simbolo} posición activa por símbolo{', de familias distintas' if max_por_simbolo > 1 else ''})"
                )

    if max_posiciones_por_grupo > 0 and sym_u:
        mapa = GRUPOS_CORRELACION_DEFAULT if grupos_correlacion is None else grupos_correlacion
        grupo = grupo_correlacion_de(sym_u, mapa)
        if grupo is not None:
            miembros = {(m or "").strip().upper() for m in mapa[grupo]}
            en_grupo = [
                p for p in vistas
                if not _es_manual(p) and (getattr(p, "symbol", "") or "").strip().upper() in miembros
            ]
            simbolos_en_grupo = {
                (getattr(p, "symbol", "") or "").strip().upper()
                for p in en_grupo
                if (getattr(p, "symbol", "") or "").strip()
            }
            if sym_u not in simbolos_en_grupo and len(simbolos_en_grupo) >= max_posiciones_por_grupo:
                activos = sorted({str(getattr(p, "symbol", "") or "") for p in en_grupo})
                n_sym = len(simbolos_en_grupo)
                etiqueta = "símbolo activo" if n_sym == 1 else "símbolos activos"
                return False, (
                    f"correlacion_grupo:{grupo} — ya hay {n_sym} {etiqueta} en el grupo {grupo} "
                    f"({', '.join(activos)}; máx {max_posiciones_por_grupo})"
                )

    return True, "ok"


def verificar_riesgo_abierto_cuenta(
    riesgo_abierto_cuenta_usd: float,
    riesgo_nuevo_usd: float,
    base_cuenta_usd: float,
    max_riesgo_abierto_cuenta_pct: float,
) -> tuple[bool, str]:
    """Tope duro de riesgo abierto a nivel CUENTA completa (todos los bots + manual)."""
    if max_riesgo_abierto_cuenta_pct <= 0 or base_cuenta_usd <= 0:
        return True, "ok"
    total_usd = float(riesgo_abierto_cuenta_usd) + float(riesgo_nuevo_usd)
    total_pct = (total_usd / float(base_cuenta_usd)) * 100.0
    if total_pct > float(max_riesgo_abierto_cuenta_pct) + 1e-9:
        return False, (
            f"riesgo_abierto_cuenta: {total_pct:.2f}% ({total_usd:.2f} USD) "
            f"> tope {max_riesgo_abierto_cuenta_pct:g}% de la cuenta"
        )
    return True, "ok"
