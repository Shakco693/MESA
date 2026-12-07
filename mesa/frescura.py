"""Regla GLOBAL anti-entrada tardía (pedido del usuario, 2026-12-07). Vale para TODAS las estrategias.

Dos ideas:

1) Una señal NACE con la vela que la produce. Se identifica por
   (estrategia, símbolo, lado, vela de nacimiento) y guarda su partida de nacimiento:
   hora de nacimiento (= CIERRE de esa vela), precio de la señal (= cierre de esa vela)
   y ATR del timeframe de su estrategia. Como la identidad sale de la vela y no del momento
   en que la Mesa la mira, la MISMA señal nunca cambia de nombre ni revive tras un reinicio.

2) Solo se ejecuta si se cumplen LAS DOS condiciones:
   a) FRESCURA: edad ≤ el máximo de su estrategia (configurable en mesa/config.py).
      consenso 5 min (una vela H1 + un ciclo), PA 5 min (la misma vela M5 de la confirmación),
      F2 1 h tras el cierre diario, legado 60 min tras el cierre de su vela H4.
   b) NO PERSECUCIÓN: el precio no se ha movido A FAVOR más de `max_mov_atr` ATR (0,25 por defecto)
      desde el precio de la señal. Moverse EN CONTRA no descarta nada.

Si al nacer no pudo entrar (cupo lleno, enfriamiento, spread, veto, pausa...), queda
DESCARTADA_TARDE y NO se reintenta cuando se libere el bloqueo: hace falta una señal NUEVA
(nacida después, es decir, de otra vela).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .mt5_client import TZ_SERVER      # el índice de las velas viene en hora de servidor

VIVA, EJECUTADA, DESCARTADA = "VIVA", "EJECUTADA", "DESCARTADA_TARDE"
MAX_REGISTRO = 400                     # señales guardadas en el estado (se recorta por hora de nacimiento)

# Duración (minutos) de la vela que pare cada señal, para calcular su cierre = hora de nacimiento.
VELA_MIN = {"CONSENSO": 60, "F2": 1440, "PA": 5}
VELA_MIN_LEGADO = 240


@dataclass(frozen=True)
class Senal:
    """Identidad de una señal. Dos señales son LA MISMA si coinciden los cuatro campos."""
    estrategia: str
    simbolo: str
    lado: int                          # +1 compra, −1 venta
    vela: str                          # apertura de la vela que la parió (hora de servidor, texto)

    @property
    def clave(self) -> str:
        return f"{self.estrategia}|{self.simbolo}|{'COMPRA' if self.lado > 0 else 'VENTA'}|{self.vela}"


def nacimiento(vela_abre, minutos_vela: float) -> datetime:
    """Hora de nacimiento en UTC = cierre de la vela (su apertura viene en hora de servidor)."""
    t = vela_abre
    if t.tzinfo is None:
        t = datetime(t.year, t.month, t.day, t.hour, t.minute, t.second, tzinfo=TZ_SERVER)
    return datetime.fromtimestamp(t.timestamp(), tz=timezone.utc) + timedelta(minutes=minutos_vela)


def limite_min(s, estrategia: str) -> float:
    """Edad máxima admitida (minutos) para esa estrategia; sale de mesa/config.py."""
    if estrategia == "F2":
        return float(getattr(s, "frescura_f2_h", 1.0)) * 60.0
    if estrategia == "PA":
        return float(getattr(s, "frescura_pa_min", 5.0))
    if estrategia == "CONSENSO":
        return float(getattr(s, "frescura_consenso_min", 5.0))
    return float(getattr(s, "frescura_legado_min", 60.0))


# ------------------------------------------------------------------ registro en el estado
def ficha(est, sen: Senal) -> dict | None:
    return (est.d.get("senales") or {}).get(sen.clave)


def _guardar(est, sen: Senal, f: dict) -> dict:
    todas = dict(est.d.get("senales") or {})
    todas[sen.clave] = f
    if len(todas) > MAX_REGISTRO:      # se queda con las más recientes por hora de nacimiento
        todas = dict(sorted(todas.items(), key=lambda kv: kv[1].get("nacio", ""))[-MAX_REGISTRO:])
    est["senales"] = todas
    return f


def nacer(est, sen: Senal, nacio: datetime, precio: float, atr: float, persistir: bool = True) -> dict:
    """Partida de nacimiento. Si la señal ya estaba registrada se devuelve la original (no se re-sella)."""
    f = ficha(est, sen)
    if f is not None:
        return f
    f = {"estrategia": sen.estrategia, "simbolo": sen.simbolo, "lado": int(sen.lado), "vela": sen.vela,
         "nacio": nacio.isoformat(timespec="seconds"), "precio": float(precio), "atr": float(atr),
         "estado": VIVA, "motivo": ""}
    return _guardar(est, sen, f) if persistir else f


def marcar(est, sen: Senal, estado: str, motivo: str, persistir: bool = True) -> dict | None:
    f = ficha(est, sen)
    if f is None:
        return None
    f = {**f, "estado": estado, "motivo": motivo}
    return _guardar(est, sen, f) if persistir else f


# ------------------------------------------------------------------ la regla
def edad_min(f: dict, ahora: datetime) -> float:
    return (ahora - datetime.fromisoformat(f["nacio"])).total_seconds() / 60.0


def movimiento_atr(f: dict, precio: float) -> float:
    """Recorrido A FAVOR desde el precio de la señal, en ATRs (negativo = el precio fue en contra)."""
    atr = float(f.get("atr") or 0.0)
    if atr <= 0:
        return 0.0
    return (float(precio) - float(f["precio"])) * (1 if int(f["lado"]) > 0 else -1) / atr


def motivo_tarde(f: dict, ahora: datetime, precio: float) -> str:
    return (f"descartada: tarde (edad {edad_min(f, ahora):.1f} min / "
            f"movimiento {movimiento_atr(f, precio):+.2f} ATR)")


def motivo_bloqueada(motivo: str) -> str:
    return f"descartada: tarde (bloqueada al nacer por {motivo})"


def a_tiempo(f: dict, ahora: datetime, precio: float, max_edad_min: float, max_mov_atr: float) -> tuple[bool, str]:
    """¿Se puede ejecutar? Hay que cumplir LAS DOS: frescura y no persecución."""
    edad, mov = edad_min(f, ahora), movimiento_atr(f, precio)
    if edad > max_edad_min + 1e-9 or mov > max_mov_atr + 1e-9:
        return False, motivo_tarde(f, ahora, precio)
    return True, f"a tiempo (edad {edad:.1f} min / movimiento {mov:+.2f} ATR)"
