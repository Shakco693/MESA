"""Rol 6: Jefe. Combina la propuesta determinista (ya filtrada por el Escéptico) con noticias y sentimiento.

Regla de oro: el LLM solo puede BAJAR la confianza o pasar a ESPERAR. Nunca cambia lado, SL ni TP, ni sube
la confianza. Así lo que se opera en vivo es siempre un subconjunto de lo validado en el backtest.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .llm import pedir_json
from .news import InformeNoticias
from .sentiment import InformeSentimiento, ajuste_confianza
from .strategy import Propuesta, esceptico


@dataclass
class Decision:
    accion: str
    entrada: float
    sl: float
    tp: float
    confianza: int
    confianza_det: int
    rr: float
    motivo: str
    vetos: list[str] = field(default_factory=list)
    llm: str = "off"            # off | ok | veto | error


SISTEMA = (
    "Eres el jefe de una mesa de trading. Recibes (con el instrumento indicado en \"simbolo\") una propuesta YA calculada por reglas (lado, entrada, SL, TP) "
    "y el contexto de noticias y sentimiento. No puedes cambiar lado, SL ni TP. Decide si CONFIRMAR o ESPERAR y da tu "
    "confianza 0-100. Responde SOLO JSON: {\"decision\": \"CONFIRMAR\"|\"ESPERAR\", \"confianza\": int, "
    "\"motivo\": str (máx 160 caracteres, español)}."
)


def decidir(prop: Propuesta, noticias: InformeNoticias, sent: InformeSentimiento, spread_usd: float,
            settings=None, max_spread: float | None = None, simbolo: str = "BTCUSD") -> Decision:
    # El Escéptico vuelve a mirar con la información de noticias (veto duro por alto impacto).
    if prop.accion != "ESPERAR" and noticias.alto_impacto:
        tope = max_spread if max_spread is not None else (settings.max_spread_usd if settings else 80.0)
        prop = esceptico(prop, spread_usd, tope,
                         settings.min_rr if settings else 1.5, noticia_alto_impacto=True)
    if prop.accion == "ESPERAR":
        return Decision("ESPERAR", prop.entrada, prop.sl, prop.tp, 0, prop.confianza, prop.rr,
                        "; ".join(prop.motivos)[:300], list(prop.vetos))

    lado = 1 if prop.accion == "COMPRA" else -1
    pen, mot_s = ajuste_confianza(lado, sent.fng, sent.funding)
    conf_det = max(0, prop.confianza + pen)
    motivos = list(prop.motivos) + mot_s
    conf, estado_llm, accion = conf_det, "off", prop.accion

    if settings is not None and settings.llm_on:
        ctx = {
            "simbolo": simbolo,
            "propuesta": {"accion": prop.accion, "entrada": round(prop.entrada, 2), "sl": round(prop.sl, 2),
                          "tp": round(prop.tp, 2), "rr_efectivo": prop.rr, "confianza_reglas": conf_det,
                          "motivos": motivos},
            "noticias": {"resumen": noticias.resumen, "sesgo": noticias.sesgo,
                         "titulares": [t.titulo for t in noticias.titulares[:12]]},
            "sentimiento": sent.resumen,
            "spread_usd": spread_usd,
        }
        j = pedir_json(settings, SISTEMA, json.dumps(ctx, ensure_ascii=False))
        if j is None:
            estado_llm = "error"
        else:
            estado_llm = "ok"
            try:
                conf = min(conf_det, int(j.get("confianza", conf_det)))
            except (TypeError, ValueError):
                pass
            if str(j.get("decision", "")).upper() == "ESPERAR":
                accion, estado_llm = "ESPERAR", "veto"
            if j.get("motivo"):
                motivos.append("Jefe: " + str(j["motivo"])[:160])
    return Decision(accion, prop.entrada, prop.sl, prop.tp, int(max(0, min(100, conf))), conf_det, prop.rr,
                    "; ".join(motivos)[:400], list(prop.vetos), estado_llm)
