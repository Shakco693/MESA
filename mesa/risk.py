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


@dataclass(frozen=True)
class Limites:
    min_confianza: int = 70
    max_spread_usd: float = 80.0
    max_posiciones: int = 1
    max_ops_dia: int = 3
    stop_diario_pct: float = 1.0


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
    return True, "ok"
