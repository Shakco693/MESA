"""Rol 3: Sentimiento por instrumento (datos reales; si una fuente falla se dice, nunca se inventa):
- BTCUSD y ETHUSD: Fear & Greed cripto (alternative.me) y funding del perpetuo del propio activo
  (BTCUSDT / ETHUSDT, Binance > OKX > Bybit).
- US100Cash: VIX (futuro en MT5): miedo extremo / complacencia como contexto contrario y, fuera de esos
  extremos, la TENDENCIA del VIX (miedo creciente pesa sobre las acciones).
- GOLD: VIX (miedo = demanda de refugio) e índice dólar USDX (MT5; dólar fuerte pesa sobre el oro).
- EURUSD: índice dólar USDX (MT5; dólar fuerte = EURUSD bajista).
El voto es CONTEXTO (10 puntos en el consenso); no tiene validación histórica."""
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
    simbolo: str = "BTCUSD"
    voto: int = 0                         # +1 compra / −1 venta / 0 neutral (contexto)
    voto_razon: str = ""
    indicadores: list = None              # [(nombre, valor texto)] para el panel
    extremo: bool = False


VIX_MIEDO, VIX_CALMA = 30.0, 13.0


def _voto_cripto(fng, fund) -> tuple[int, str]:
    if fng is not None and fng <= 25:
        return 1, f"miedo extremo (F&G {fng}): contexto contrario favorece compras"
    if fng is not None and fng >= 75:
        return -1, f"codicia extrema (F&G {fng}): contexto contrario favorece ventas"
    if fund is not None and abs(fund) >= 0.0005:
        return (-1 if fund > 0 else 1), f"funding {fund*100:.3f}% saturado"
    return 0, "sentimiento neutral"


def _futuro_mt5(mt, prefijo: str) -> str | None:
    """Contrato vigente más próximo (p. ej. USDX-DEC26) entre los símbolos del broker."""
    import time
    m5 = mt.mt5
    ss = [s for s in (m5.symbols_get(prefijo + "-*") or []) if not s.expiration_time or s.expiration_time > time.time()]
    if not ss:
        return None
    s = sorted(ss, key=lambda x: x.expiration_time or 1e12)[0].name
    m5.symbol_select(s, True)
    return s


def tendencia_vix(mt) -> tuple[int | None, str]:
    """Tendencia H4 del VIX (misma regla que el Radar: cierre vs EMA50/EMA200).

    El NIVEL del VIX solo dice algo en los extremos (≥30 o ≤13), y ahí pasa poco tiempo. Su DIRECCIÓN sí
    informa siempre: el miedo creciente pesa sobre las acciones. Sin esto el voto de Sentimiento del Nasdaq
    era 0 casi siempre y su consenso no podía pasar de 65 sobre un mínimo de 70 (ver QUANT_MASTER_RISK_REPORT.md)."""
    from .strategy import _tendencia
    try:
        s = _futuro_mt5(mt, "VIX")
        if not s:
            return None, "VIX no disponible en el broker"
        h4 = mt.para(s).velas("H4", 400)
        t = _tendencia(h4, 50, 200)
        return t, f"{s} tendencia H4 {'alcista' if t > 0 else 'bajista' if t < 0 else 'neutral'}"
    except Exception as e:
        log.warning("Tendencia del VIX falló: %s", str(e)[:120])
        return None, "VIX H4 sin datos"


def tendencia_dolar(mt) -> tuple[int | None, str]:
    """Tendencia H4 del índice dólar (misma regla que el Radar: cierre vs EMA50/EMA200)."""
    from .strategy import _tendencia
    try:
        s = _futuro_mt5(mt, "USDX")
        if not s:
            return None, "USDX no disponible en el broker"
        h4 = mt.para(s).velas("H4", 400)
        t = _tendencia(h4, 50, 200)
        return t, f"{s} {float(h4.close.iloc[-1]):.2f} · tendencia H4 {'alcista' if t > 0 else 'bajista' if t < 0 else 'neutral'}"
    except Exception as e:
        log.warning("USDX falló: %s", str(e)[:120])
        return None, "USDX sin datos"


def vix(mt) -> tuple[float | None, str]:
    try:
        s = _futuro_mt5(mt, "VIX")
        if not s:
            return None, "VIX no disponible en el broker"
        v = float(mt.para(s).velas("D1", 5).close.iloc[-1])
        return v, f"{s} {v:.2f}" + (" (estrés)" if v >= 25 else " (calma)" if v < 16 else "")
    except Exception as e:
        log.warning("VIX falló: %s", str(e)[:120])
        return None, "VIX sin datos"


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


PERPETUO = {"BTCUSD": ("BTCUSDT", "BTC-USDT-SWAP"), "ETHUSD": ("ETHUSDT", "ETH-USDT-SWAP")}


def funding(simbolo: str = "BTCUSD") -> tuple[float | None, str]:
    """Funding del perpetuo del instrumento. Cada cripto tiene el suyo: usar el de BTC para medir el
    apalancamiento de ETH daba una lectura prestada, no la del activo que se opera."""
    par, swap = PERPETUO.get(simbolo, PERPETUO["BTCUSD"])
    fuentes = [
        ("Binance", f"https://fapi.binance.com/fapi/v1/premiumIndex?symbol={par}", lambda j: j["lastFundingRate"]),
        ("OKX", f"https://www.okx.com/api/v5/public/funding-rate?instId={swap}", lambda j: j["data"][0]["fundingRate"]),
        ("Bybit", f"https://api.bybit.com/v5/market/tickers?category=linear&symbol={par}",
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


def analizar(settings=None, simbolo: str = "BTCUSD", mt=None) -> InformeSentimiento:
    if simbolo in PERPETUO:
        v, tx = fear_greed()
        f, src = funding(simbolo)          # cada cripto, el funding de SU perpetuo
        partes = []
        if v is not None:
            partes.append(f"F&G {v} ({tx})")
        if f is not None:
            partes.append(f"funding {f*100:.4f}% ({src})")
        voto, razon = _voto_cripto(v, f)
        return InformeSentimiento(v, tx, f, src, ", ".join(partes) or "sin datos de sentimiento", simbolo, voto, razon,
                                  [("Fear & Greed cripto", f"{v} {tx}" if v is not None else "sin datos"),
                                   (f"Funding {PERPETUO.get(simbolo, PERPETUO['BTCUSD'])[0]}",
                                    f"{f*100:.4f}% ({src})" if f is not None else "sin datos")],
                                  v is not None and (v <= 20 or v >= 80))
    inf = InformeSentimiento(simbolo=simbolo, indicadores=[])
    vv = td = tv = None
    if simbolo in ("US100Cash", "GOLD") and mt is not None:
        vv, vtx = vix(mt)
        inf.indicadores.append(("VIX", vtx))
    if simbolo == "US100Cash" and mt is not None:
        tv, tv_tx = tendencia_vix(mt)
        inf.indicadores.append(("VIX H4", tv_tx))
    if simbolo in ("GOLD", "EURUSD") and mt is not None:
        td, td_tx = tendencia_dolar(mt)
        inf.indicadores.append(("Índice dólar", td_tx))
    if mt is None:
        inf.indicadores.append(("MT5", "sin conexión: sin VIX ni USDX"))
    if simbolo == "US100Cash":
        if vv is not None and vv >= VIX_MIEDO:
            inf.voto, inf.voto_razon = 1, f"miedo extremo (VIX {vv:.1f} ≥ {VIX_MIEDO}): contexto contrario favorece compras"
        elif vv is not None and vv <= VIX_CALMA:
            inf.voto, inf.voto_razon = -1, f"complacencia (VIX {vv:.1f} ≤ {VIX_CALMA}): contexto contrario favorece ventas"
        elif tv:
            inf.voto = -tv                 # VIX al alza = miedo creciente = pesa sobre el Nasdaq
            inf.voto_razon = (f"miedo {'creciente' if tv > 0 else 'a la baja'} (VIX H4 "
                              f"{'alcista' if tv > 0 else 'bajista'}): "
                              f"{'pesa sobre' if tv > 0 else 'favorece'} el Nasdaq")
        else:
            inf.voto_razon = (f"VIX {vv:.1f} sin extremo ni tendencia clara" if vv is not None else "VIX sin datos")
    elif simbolo == "GOLD":
        if vv is not None and vv >= VIX_MIEDO:
            inf.voto, inf.voto_razon = 1, f"miedo extremo (VIX {vv:.1f}): demanda de refugio favorece al oro"
        elif td:
            inf.voto = -td
            inf.voto_razon = f"dólar {'fuerte' if td > 0 else 'débil'} (USDX H4 {'alcista' if td > 0 else 'bajista'}): "                              f"{'pesa sobre' if td > 0 else 'favorece'} el oro"
        else:
            inf.voto_razon = "dólar sin tendencia clara y sin miedo extremo"
    elif simbolo == "EURUSD":
        if td:
            inf.voto = -td
            inf.voto_razon = f"dólar {'fuerte' if td > 0 else 'débil'} (USDX H4 {'alcista' if td > 0 else 'bajista'}): "                              f"EURUSD {'bajista' if td > 0 else 'alcista'}"
        else:
            inf.voto_razon = "dólar sin tendencia clara"
    inf.extremo = vv is not None and (vv >= VIX_MIEDO or vv <= VIX_CALMA)
    inf.resumen = " · ".join(f"{a}: {b}" for a, b in inf.indicadores) or "sin datos de sentimiento"
    return inf
