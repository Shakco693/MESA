"""Aviso de doble instancia: otra Mesa operando la MISMA cuenta desde otra computadora.

El candado de `python -m mesa servicio` (data/servicio.lock) solo cubre ESTA computadora. Si la Mesa
sigue corriendo en otra (la laptop anterior, un VPS) contra la misma cuenta MT5, las dos abrirían
posiciones con el mismo magic y los límites de riesgo —1 posición por instrumento, 3 operaciones al
día, stop diario— dejarían de contar bien, porque cada proceso solo conoce lo que abrió él.

Aquí no se toca nada: solo se avisa. Dos señales, ambas con NUESTRO magic:
  · posiciones abiertas en MT5 cuyo ticket no está registrado en el state.json local, y
  · deals de apertura de las últimas 2 h que este proceso no registró.
"""
from __future__ import annotations

import logging

log = logging.getLogger("mesa.instancia")

VENTANA_HORAS = 2          # ventana de deals recientes que se revisa
MAX_TICKETS = 500          # el registro local se recorta a los últimos N tickets
CLAVE = "tickets_propios"
CLAVE_AVISADOS = "instancia_avisados"


def registrar(est, ticket) -> None:
    """Anota un ticket abierto por ESTE proceso. Sin esto, la revisión lo daría por ajeno."""
    reg = list(est.d.get(CLAVE) or [])
    if str(ticket) not in reg:
        reg.append(str(ticket))
    est[CLAVE] = reg[-MAX_TICKETS:]


def _conocidos(est) -> set:
    # pa_abiertas viene de versiones anteriores al registro: sus tickets también son nuestros
    return set(est.d.get(CLAVE) or []) | set(est.d.get("pa_abiertas", {}))


def _lado(tipo: int) -> str:
    return "COMPRA" if tipo == 0 else "VENTA"


def revisar(s, mt, est) -> str | None:
    """Devuelve el texto del aviso (y lo escribe en el log) si parece haber otra Mesa; si no, None."""
    posiciones = mt.posiciones_propias_todas()
    entradas = mt.entradas_recientes(VENTANA_HORAS * 3600)

    if est.d.get(CLAVE) is None:
        # Primer arranque con el registro ya creado (o state.json nuevo): se adopta lo que haya en la
        # cuenta en vez de dar un aviso falso por lo que abrió esta misma Mesa antes de la actualización.
        # A partir de aquí, cualquier movimiento que este proceso no abra sí se avisa.
        adoptados = sorted({str(p.ticket) for p in posiciones} | {str(d.position_id) for d in entradas})
        est[CLAVE] = adoptados[-MAX_TICKETS:]
        log.info("Registro de tickets propios iniciado con %d ya existentes en la cuenta", len(adoptados))
        return None

    conocidos = _conocidos(est)
    avisados = set(est.d.get(CLAVE_AVISADOS) or [])
    ajenas = [p for p in posiciones if str(p.ticket) not in conocidos]
    ajenos = [d for d in entradas if str(d.position_id) not in conocidos
              and not any(str(d.position_id) == str(p.ticket) for p in ajenas)]
    tickets = [str(p.ticket) for p in ajenas] + [str(d.position_id) for d in ajenos]
    if not tickets:
        return None

    est[CLAVE_AVISADOS] = sorted(avisados | set(tickets))[-MAX_TICKETS:]
    if all(t in avisados for t in tickets):
        return None            # ya se avisó de todos: no se repite el mensaje cada 10 min

    lineas = [f"⚠️ Mesa BTC: posible otra mesa corriendo en la misma cuenta (magic {s.magic}).",
              "Hay movimientos con nuestro magic que ESTE proceso no abrió:"]
    for p in ajenas:
        lineas.append(f" · posición abierta sin registrar: #{p.ticket} {p.symbol} {_lado(p.type)} {p.volume}")
    for d in ajenos:
        lineas.append(f" · entrada de las últimas {VENTANA_HORAS} h sin registrar: "
                      f"#{d.position_id} {d.symbol} {_lado(d.type)} {d.volume}")
    lineas.append("Revisa que la Mesa no siga encendida en otra computadora: con dos, los límites "
                  "(posiciones, operaciones al día y stop diario) dejan de contar bien.")
    aviso = "\n".join(lineas)
    log.warning("Posible doble instancia: %s", " | ".join(lineas[2:-1]))
    return aviso
