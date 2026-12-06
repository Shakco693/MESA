"""Rol 2: Noticias. Titulares cripto de RSS públicos + clasificación (LLM opcional, palabras clave siempre)."""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import requests

from .llm import pedir_json

log = logging.getLogger("mesa.news")

FUENTES = {
    "CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "Cointelegraph": "https://cointelegraph.com/rss",
    "Decrypt": "https://decrypt.co/feed",
}
UA = {"User-Agent": "mesa-trading-btc/0.1 (+rss reader)"}

# Alto impacto = eventos que mueven BTC de golpe. Lista corta a propósito (evitar vetos por ruido).
PATRONES_ALTO_IMPACTO = [
    r"\bhack(ed|ers?)?\b", r"\bexploit", r"\bsec\b.*\b(sues|charges|lawsuit|approv|reject|den(y|ies))",
    r"\betf\b.*\b(approv|reject|den(y|ies)|outflow|inflow)", r"\bfomc\b", r"\bfed\b.*\b(rate|hike|cut)",
    r"\brate (hike|cut|decision)\b", r"\bcpi\b", r"\bbankrupt", r"\binsolven", r"\bhalts? withdrawals?\b",
    r"\bban(s|ned)?\b.*\b(crypto|bitcoin)", r"\bemergency\b", r"\bliquidations?\b.*\b(billion|\$\d)",
]


@dataclass
class Titular:
    titulo: str
    fuente: str
    fecha: datetime
    link: str = ""


@dataclass
class InformeNoticias:
    titulares: list[Titular] = field(default_factory=list)
    alto_impacto: bool = False
    motivo_impacto: str = ""
    sesgo: float = 0.0                 # -1 bajista .. +1 alcista (solo informativo)
    recientes: list[Titular] = field(default_factory=list)   # últimos 48 h (contexto para el panel)
    resumen: str = ""
    fuente_clasificacion: str = "reglas"


def parse_rss(xml_text: str, fuente: str) -> list[Titular]:
    out = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    for it in root.iter("item"):
        t = (it.findtext("title") or "").strip()
        d = it.findtext("pubDate") or ""
        try:
            f = parsedate_to_datetime(d)
            f = f if f.tzinfo else f.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        if t:
            out.append(Titular(t, fuente, f.astimezone(timezone.utc), (it.findtext("link") or "").strip()))
    return out


def descargar(horas: float = 6.0, ahora: datetime | None = None) -> list[Titular]:
    ahora = ahora or datetime.now(timezone.utc)
    todos: list[Titular] = []
    for nombre, url in FUENTES.items():
        try:
            r = requests.get(url, timeout=12, headers=UA)
            r.raise_for_status()
            todos += parse_rss(r.text, nombre)
        except Exception as e:
            log.warning("RSS %s falló: %s", nombre, str(e)[:120])
    lim = ahora - timedelta(hours=horas)
    vistos, out = set(), []
    for t in sorted(todos, key=lambda x: x.fecha, reverse=True):
        k = t.titulo.lower()[:80]
        if t.fecha >= lim and k not in vistos:
            vistos.add(k)
            out.append(t)
    return out


def impacto_por_reglas(titulares: list[Titular], horas: float = 2.0, ahora: datetime | None = None) -> tuple[bool, str]:
    ahora = ahora or datetime.now(timezone.utc)
    lim = ahora - timedelta(hours=horas)
    for t in titulares:
        if t.fecha < lim:
            continue
        low = t.titulo.lower()
        for pat in PATRONES_ALTO_IMPACTO:
            if re.search(pat, low):
                return True, f"{t.fuente}: {t.titulo[:110]}"
    return False, ""


SISTEMA = (
    "Eres el analista de noticias de una mesa de trading de BTCUSD. Recibes titulares recientes con su antigüedad. "
    "Responde SOLO un JSON: {\"alto_impacto\": bool, \"motivo\": str, \"sesgo\": número entre -1 y 1, "
    "\"resumen\": str (máx 200 caracteres, español)}. alto_impacto=true solo si en las últimas 2 horas hay un evento "
    "capaz de mover BTC más de 2% de forma brusca (hackeo grande, decisión de tipos/FOMC, CPI, decisión SEC/ETF, "
    "quiebra de exchange, prohibición estatal). Opiniones, análisis de precio y predicciones NO son alto impacto."
)


def analizar(settings, ahora: datetime | None = None) -> InformeNoticias:
    ahora = ahora or datetime.now(timezone.utc)
    todos = descargar(48.0, ahora)
    tit = [t for t in todos if t.fecha >= ahora - timedelta(hours=6)]
    imp, mot = impacto_por_reglas(tit, 2.0, ahora)
    inf = InformeNoticias(titulares=tit, recientes=todos[:8], alto_impacto=imp, motivo_impacto=mot,
                          resumen=f"{len(tit)} titulares en 6h" + (f"; alerta: {mot}" if imp else ""))
    if tit and settings.llm_on:
        lineas = "\n".join(f"- hace {int((ahora - t.fecha).total_seconds() // 60)} min [{t.fuente}] {t.titulo}" for t in tit[:30])
        j = pedir_json(settings, SISTEMA, lineas)
        if j:
            inf.fuente_clasificacion = "llm+reglas"
            # El LLM puede AÑADIR una alerta, nunca quitar la de las reglas (más prudente).
            if bool(j.get("alto_impacto")):
                inf.alto_impacto = True
                inf.motivo_impacto = inf.motivo_impacto or str(j.get("motivo", ""))[:160]
            try:
                inf.sesgo = max(-1.0, min(1.0, float(j.get("sesgo", 0))))
            except (TypeError, ValueError):
                pass
            inf.resumen = str(j.get("resumen", inf.resumen))[:240]
    return inf
