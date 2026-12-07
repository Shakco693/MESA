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
    riesgo_abierto_usd: float = 0.0    # pérdida si saltan TODOS los SL abiertos (0 si el SL ya está en ganancia)
    riesgo_nuevo_usd: float = 0.0      # pérdida si salta el SL de la orden propuesta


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
    max_riesgo_abierto_pct: float = 1.50


def riesgo_abierto_excedido(c: "Contexto", lim: "Limites") -> bool:
    return c.balance_inicio_dia > 0 and (c.riesgo_abierto_usd + c.riesgo_nuevo_usd
                                         > c.balance_inicio_dia * lim.max_riesgo_abierto_pct / 100.0 + 1e-9)


def stop_diario_alcanzado(pnl_hoy: float, balance_inicio_dia: float, stop_pct: float) -> bool:
    return balance_inicio_dia > 0 and pnl_hoy <= -balance_inicio_dia * stop_pct / 100.0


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
    if c.posiciones_propias >= lim.max_posiciones:
        return False, f"ya hay {c.posiciones_propias} posición propia abierta"
    if c.ops_hoy >= lim.max_ops_dia:
        return False, f"{c.ops_hoy} operaciones hoy (máx {lim.max_ops_dia})"
    if stop_diario_alcanzado(c.pnl_hoy, c.balance_inicio_dia, lim.stop_diario_pct):
        return False, f"stop diario: PnL hoy {c.pnl_hoy:.2f} <= -{lim.stop_diario_pct}%"
    if c.posiciones_globales >= lim.max_posiciones_global:
        return False, f"cartera: {c.posiciones_globales} posiciones abiertas (máx {lim.max_posiciones_global})"
    if c.ops_hoy_global >= lim.max_ops_dia_global:
        return False, f"cartera: {c.ops_hoy_global} operaciones hoy (máx {lim.max_ops_dia_global})"
    if c.perdidas_seguidas_hoy >= lim.max_perdidas_seguidas:
        return False, f"cartera: {c.perdidas_seguidas_hoy} pérdidas seguidas hoy (máx {lim.max_perdidas_seguidas})"
    if riesgo_abierto_excedido(c, lim):
        return False, (f"cartera: riesgo abierto {c.riesgo_abierto_usd + c.riesgo_nuevo_usd:.2f} USD "
                       f"> {lim.max_riesgo_abierto_pct}% del balance")
    return True, "ok"


def evaluar_filtros(c: Contexto, lim: Limites = Limites()) -> list[dict]:
    """SOLO PARA MOSTRAR: cada filtro duro con su resultado, en el mismo orden y con las mismas condiciones
    que `puede_operar` (que sigue siendo la única que decide). Un test garantiza que ambos coinciden."""
    demo_ok = not (c.modo == "demo" and not c.cuenta_demo) and not (not c.cuenta_demo and c.modo != "real")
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
        {"filtro": f"Posiciones propias < {lim.max_posiciones}", "ok": c.posiciones_propias < lim.max_posiciones,
         "detalle": str(c.posiciones_propias)},
        {"filtro": f"Operaciones hoy < {lim.max_ops_dia}", "ok": c.ops_hoy < lim.max_ops_dia, "detalle": str(c.ops_hoy)},
        {"filtro": f"Stop diario −{lim.stop_diario_pct}% no alcanzado",
         "ok": not stop_diario_alcanzado(c.pnl_hoy, c.balance_inicio_dia, lim.stop_diario_pct),
         "detalle": f"PnL hoy {c.pnl_hoy:+.2f}"},
        {"filtro": f"Posiciones de la cartera < {lim.max_posiciones_global}",
         "ok": c.posiciones_globales < lim.max_posiciones_global, "detalle": str(c.posiciones_globales)},
        {"filtro": f"Operaciones de la cartera hoy < {lim.max_ops_dia_global}",
         "ok": c.ops_hoy_global < lim.max_ops_dia_global, "detalle": str(c.ops_hoy_global)},
        {"filtro": f"Pérdidas seguidas hoy < {lim.max_perdidas_seguidas}",
         "ok": c.perdidas_seguidas_hoy < lim.max_perdidas_seguidas, "detalle": str(c.perdidas_seguidas_hoy)},
        {"filtro": f"Riesgo abierto ≤ {lim.max_riesgo_abierto_pct}% (con la orden nueva)",
         "ok": not riesgo_abierto_excedido(c, lim),
         "detalle": f"{c.riesgo_abierto_usd + c.riesgo_nuevo_usd:.2f} USD"},
    ]
