"""Rol 3: Sentimiento. Fear & Greed (alternative.me) y funding rate perpetuo BTCUSDT (Binance > OKX > Bybit)."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import requests

log = logging.getLogger("mesa.sentiment")
UA = {"User-Agent": "mesa-trading-btc/0.1"}


@dataclass
class InformeSentimiento:
    fng: int | None = None
    fng_texto: str = ""
    funding: float | None = None          # por periodo de 8h, fracción (0.0001 = 0.01%)
    funding_fuente: str = ""
    resumen: str = ""


def _get(url: str) -> dict:
    r = requests.get(url, timeout=10, headers=UA)
    r.raise_for_status()
    return r.json()


def fear_greed() -> tuple[int | None, str]:
    try:
        d = _get("https://api.alternative.me/fng/?limit=1")["data"][0]
        return int(d["value"]), d.get("value_classification", "")
    except Exception as e:
        log.warning("F&G falló: %s", str(e)[:120])
        return None, ""


def funding() -> tuple[float | None, str]:
    fuentes = [
        ("Binance", "https://fapi.binance.com/fapi/v1/premiumIndex?symbol=BTCUSDT", lambda j: j["lastFundingRate"]),
        ("OKX", "https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP", lambda j: j["data"][0]["fundingRate"]),
        ("Bybit", "https://api.bybit.com/v5/market/tickers?category=linear&symbol=BTCUSDT",
         lambda j: j["result"]["list"][0]["fundingRate"]),
    ]
    for nombre, url, f in fuentes:
        try:
            return float(f(_get(url))), nombre
        except Exception as e:
            log.warning("funding %s falló: %s", nombre, str(e)[:120])
    return None, ""


def ajuste_confianza(lado: int, fng: int | None, fund: float | None) -> tuple[int, list[str]]:
    """Penalizaciones deterministas (nunca suman): evita entrar con la multitud en extremos."""
    pen, mot = 0, []
    if fng is not None:
        if lado > 0 and fng >= 80:
            pen -= 10
            mot.append(f"F&G {fng} codicia extrema contra la compra")
        if lado < 0 and fng <= 20:
            pen -= 10
            mot.append(f"F&G {fng} miedo extremo contra la venta")
    if fund is not None:
        if lado > 0 and fund >= 0.0005:
            pen -= 5
            mot.append(f"funding {fund*100:.3f}% largos saturados")
        if lado < 0 and fund <= -0.0005:
            pen -= 5
            mot.append(f"funding {fund*100:.3f}% cortos saturados")
    return pen, mot


def analizar(settings=None) -> InformeSentimiento:
    v, t = fear_greed()
    f, src = funding()
    partes = []
    if v is not None:
        partes.append(f"F&G {v} ({t})")
    if f is not None:
        partes.append(f"funding {f*100:.4f}% ({src})")
    return InformeSentimiento(v, t, f, src, ", ".join(partes) or "sin datos de sentimiento")
