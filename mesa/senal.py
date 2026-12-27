"""Regla global anti-entrada tardía. Vale para TODAS las estrategias: CONSENSO, F2 y PA.

Una señal nace UNA vez y tiene UNA oportunidad de ejecutarse: la del ciclo en que nace. Si en ese momento
no se puede abrir —cupo de cartera lleno, enfriamiento, spread, veto, lote— la señal queda DESCARTADA_TARDE
y NO se reintenta cuando el cupo se libere; hace falta una señal nueva.

Y si SÍ se pudo abrir, su firma (estrategia|instrumento|lado|vela) queda registrada como EJECUTADA: una señal =
una operación. Esto es lo que impide duplicar la posición cuando no hay topes de cantidad (demo).

Sin esto, el ciclo volvía a proponer lo mismo cada 30 s y la orden entraba cuando se liberaba el cupo, a otro
precio y con el movimiento ya hecho. Caso real: EURUSD 2026-12-07, consenso VENTA 75 bloqueado por «cartera:
2 posiciones abiertas» desde antes de las 00:28, ejecutado a las 00:31 al cerrarse las dos de BTCUSD.

Dos condiciones, las dos obligatorias:
  · EDAD — cada familia tiene su ventana (minutos, en config.py):
      CONSENSO: un ciclo de su vela (nunca menos que la duración del ciclo, para que le dé tiempo a mirarla);
      PA:       la misma vela M5 de confirmación;
      F2:       la primera hora tras el cierre diario (la edad se cuenta desde ese cierre, no desde que se vio).
  · MOVIMIENTO — el precio no puede haberse movido A FAVOR más de `max_mov_atr` ATR desde el precio de la señal.
    «A favor» es el movimiento que la operación predecía: si ya ocurrió, se entraría tarde y se persigue.

El ATR es el del marco temporal de cada estrategia: H1 en consenso, ATR22 D1 en F2, ATR14 M15 en PA.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

log = logging.getLogger("mesa.senal")

CLAVE = "senales"                 # dónde vive el registro dentro del state.json
CLAVE_EJEC = "senales_ejecutadas"  # firmas que YA abrieron una orden: una señal = una operación
ESTADO_TARDE = "DESCARTADA_TARDE"
ESTADO_EJECUTADA = "EJECUTADA"
MAX_REG = 40                      # el registro se recorta: una entrada por instrumento, nunca crece
MAX_EJEC = 200                    # firmas ejecutadas que se recuerdan (varios días de operativa)


@dataclass(frozen=True)
class Senal:
    """Lo que identifica a una señal y lo que hace falta para fecharla."""
    sym: str
    origen: str                        # CONSENSO | F2 | PA | legado
    accion: str                        # COMPRA | VENTA
    marca: str                         # lo que la distingue dentro de su familia (vela, día, patrón…)
    atr: float                         # ATR del marco de la estrategia
    nace_en: datetime | None = None    # si la familia fija el instante (F2: el cierre diario); si no, el primer avistamiento
    precio_nace: float | None = None   # idem para el precio de referencia (F2: el cierre del día)
    vela_seg: float = 0.0              # duración de SU vela: de aquí sale la ventana de edad

    @property
    def lado(self) -> int:
        return 1 if self.accion == "COMPRA" else -1

    @property
    def firma(self) -> str:
        return f"{self.origen}|{self.sym}|{self.accion}|{self.marca}"


@dataclass(frozen=True)
class Veredicto:
    ok: bool
    motivo: str
    edad_min: float
    mov_atr: float
    nueva: bool        # True si esta señal nació en este mismo ciclo


def edad_maxima_seg(s, origen: str, segundos_ciclo: int = 0, vela_seg: float = 0.0) -> float:
    """Ventana de la familia, en segundos: la VIDA DE SU PROPIA VELA.

    Corregido el 8-dic-2026. La intención estaba escrita desde el principio —«CONSENSO: un ciclo de su
    vela»— pero el código ponía 5 minutos fijos para una señal que nace del cierre de una vela H1, y 60
    para una que nace del cierre diario. Resultado: la de consenso solo era ejecutable el 8 % de su vela
    y la de F2 el 4 % de su día. El 8-dic las 177 evaluaciones rechazadas lo fueron TODAS por edad y
    NINGUNA por movimiento: media +0,00 ATR en consenso y +0,04 en F2, con un tope de persecución de
    0,25. Es decir, se descartaban señales que no perseguían nada.

    El que protege de entrar tarde es el filtro de MOVIMIENTO, no el reloj. El reloj solo debe impedir
    que una señal sobreviva a la vela que la creó: pasada esa vela, o hay señal nueva o no hay nada."""
    tope = {
        "PA": "max_edad_pa_min",
        "F2": "max_edad_f2_min",
        "AGIL": "max_edad_agil_min",
        "MOM_H1": "max_edad_mom_min",
        "ORB_LON_GOLD": "max_edad_orb_min",
        "SQUEEZE_H1": "max_edad_sqz_min",
    }.get(origen, "max_edad_consenso_min")
    default_min = 15.0 if origen in ("MOM_H1", "ORB_LON_GOLD", "SQUEEZE_H1") else (1.5 if origen == "AGIL" else 0.0)
    cfg = float(getattr(s, tope, default_min)) * 60.0
    vela = float(vela_seg or 0.0)
    base = min(cfg, vela) if (cfg > 0 and vela > 0) else (cfg or vela)
    return max(base, float(segundos_ciclo or 0))


def movimiento_maximo_atr(s, origen: str) -> float:
    """Tope de movimiento a favor (en ATR del marco de la señal) antes de descartarla como tarde.

    AGIL M15 usa su propio límite (agil_max_mov_atr, por defecto 0.75 ATR M15, igual a agil.MAX_MOV_ATR)
    porque en cripto M15 0.25 ATR equivale casi al spread del broker; las demás familias mantienen 0.25 ATR.
    """
    if origen == "AGIL":
        return float(getattr(s, "agil_max_mov_atr", 0.75))
    return float(getattr(s, "max_mov_atr", 0.25))


def movimiento_atr(lado: int, precio_senal: float, precio: float, atr: float) -> float:
    """Movimiento YA HECHO a favor de la operación, medido en ATR.

    >0 significa que el precio ya fue adonde la señal decía: llegamos tarde y entraríamos persiguiendo.
    <0 significa que el precio fue en contra: la entrada es mejor que la de la señal, no es tarde."""
    if not atr or atr <= 0:
        return 0.0
    v = lado * (precio - precio_senal) / atr
    return v if v else 0.0            # sin movimiento: 0.0, no -0.0 (se imprimiría «-0.00 ATR»)


def _detalle(edad_min: float, mov: float) -> str:
    return f"edad {edad_min:.1f} min / movimiento {mov:+.2f} ATR"


def _guardar(est, sym: str, reg: dict) -> None:
    regs = dict(est.d.get(CLAVE) or {})
    regs[sym] = reg
    est[CLAVE] = dict(list(regs.items())[-MAX_REG:])


def registro(est, sym: str) -> dict | None:
    return (est.d.get(CLAVE) or {}).get(sym)


def ejecutada(est, sen: Senal) -> bool:
    """¿Esta misma señal ya abrió una orden? Una señal = una operación, para siempre."""
    return sen.firma in (est.d.get(CLAVE_EJEC) or [])


def marcar_ejecutada(est, sen: Senal, ticket=None, anotar: bool = True) -> None:
    """Se abrió la orden de esta señal: su firma queda guardada y NUNCA abrirá otra posición.

    Sin esto, al quitar los topes de cantidad en demo la misma señal (misma estrategia, instrumento y vela)
    volvería a pasar los filtros en el ciclo siguiente —ya no hay cupo que la frene— y duplicaría la posición."""
    if not anotar:
        return
    firmas = [f for f in (est.d.get(CLAVE_EJEC) or []) if f != sen.firma]
    est[CLAVE_EJEC] = (firmas + [sen.firma])[-MAX_EJEC:]
    reg = registro(est, sen.sym)
    if reg and reg.get("firma") == sen.firma:
        _guardar(est, sen.sym, {**reg, "quemada": True, "estado": ESTADO_EJECUTADA, "ticket": ticket,
                                "motivo": f"ya ejecutada (ticket {ticket})" if ticket else "ya ejecutada"})
    log.info("Señal %s %s: %s (ticket %s)", sen.sym, sen.firma, ESTADO_EJECUTADA, ticket)


def _edad_mov(reg: dict | None, sen: Senal, precio: float, ahora: datetime) -> tuple[float, float]:
    """Edad (minutos) y movimiento ya hecho a favor (ATR) de la señal, según su registro."""
    if not reg:
        return 0.0, 0.0
    try:
        t0 = datetime.fromisoformat(reg["t"])
    except Exception:
        t0 = ahora
    return (max(0.0, (ahora - t0).total_seconds()) / 60.0,
            movimiento_atr(sen.lado, float(reg.get("precio") or precio), precio,
                           float(reg.get("atr") or sen.atr or 0.0)))


def revisar(est, s, sen: Senal, precio: float, ahora: datetime, segundos_ciclo: int = 0,
            anotar: bool = True) -> Veredicto:
    """Decide si la señal puede ejecutarse AHORA. `anotar=False` (simulacro) no toca el state.json."""
    reg = registro(est, sen.sym)
    misma = bool(reg) and reg.get("firma") == sen.firma
    if ejecutada(est, sen):
        edad_min, mov = _edad_mov(reg if misma else None, sen, precio, ahora)
        return Veredicto(False, f"ya ejecutada: una señal = una operación ({_detalle(edad_min, mov)})",
                         edad_min, mov, False)
    nueva = not misma
    if nueva:
        reg = {"firma": sen.firma, "origen": sen.origen, "accion": sen.accion,
               "t": (sen.nace_en or ahora).isoformat(),
               "precio": float(sen.precio_nace if sen.precio_nace is not None else precio),
               "atr": float(sen.atr or 0.0), "quemada": False, "motivo": ""}
        if anotar:
            _guardar(est, sen.sym, reg)

    edad_min, mov = _edad_mov(reg, sen, precio, ahora)
    det = _detalle(edad_min, mov)

    if reg.get("quemada"):
        # NO se dice "tarde" aquí: una señal se quema por lo que sea que la tumbó al nacer —un veto,
        # el cupo de cartera, el lote mínimo—, y casi nunca por el reloj. Llamarlo "tarde" en todos
        # los casos hacía ilegible el registro: la única señal DON de diez días figura como
        # «descartada: tarde (edad 0.3 min / movimiento +0.00 ATR)», que es una contradicción —0,3
        # minutos no es tarde— y esconde lo que de verdad pasó, que la vetó una noticia. El motivo
        # real va en `extra`; las dos ramas de abajo, que sí son tardanza, sí lo dicen.
        extra = reg.get("motivo") or "no pudo entrar al nacer"
        return Veredicto(False, f"descartada ({det}) — {extra}", edad_min, mov, nueva)

    tope_min = edad_maxima_seg(s, sen.origen, segundos_ciclo, sen.vela_seg) / 60.0
    if edad_min > tope_min:
        quemar(est, sen.sym, f"edad {edad_min:.1f} min > {tope_min:.0f} min de {sen.origen}", anotar)
        return Veredicto(False, f"descartada: tarde ({det})", edad_min, mov, nueva)

    tope_mov = movimiento_maximo_atr(s, sen.origen)
    if mov > tope_mov:
        quemar(est, sen.sym, f"movimiento {mov:+.2f} ATR > {tope_mov:g} ATR desde la señal", anotar)
        return Veredicto(False, f"descartada: tarde ({det})", edad_min, mov, nueva)

    return Veredicto(True, "ok", edad_min, mov, nueva)


def quemar(est, sym: str, motivo: str, anotar: bool = True) -> None:
    """Marca la señal viva del instrumento como DESCARTADA_TARDE: no se reintenta aunque se libere el cupo."""
    reg = registro(est, sym)
    if not reg or reg.get("quemada"):
        return
    reg = {**reg, "quemada": True, "estado": ESTADO_TARDE, "motivo": motivo}
    if anotar:
        _guardar(est, sym, reg)
        log.info("Señal %s %s: %s (%s)", sym, reg.get("firma"), ESTADO_TARDE, motivo)
