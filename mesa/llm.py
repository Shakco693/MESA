"""Cliente LLM mínimo para APIs compatibles con OpenAI (DeepSeek por defecto). Siempre devuelve JSON o None.

El LLM nunca es imprescindible: si falla o no hay clave, los roles usan su versión determinista.
"""
from __future__ import annotations

import json
import logging
import re
import time

import requests

log = logging.getLogger("mesa.llm")

# Disyuntor: si la API rechaza la clave (401/403) no se reintenta en cada ciclo (llenaba el log con 300+ avisos).
# Clave rechazada -> pausa larga y UN aviso; otros fallos (red, cuota) -> pausa corta. Sin LLM los roles siguen
# con su versión determinista (el LLM solo puede bajar la confianza, nunca abrir).
PAUSA_CLAVE_S = 6 * 3600
PAUSA_FALLO_S = 15 * 60
_estado = {"hasta": 0.0, "motivo": ""}


def estado() -> dict:
    """Para el panel/diagnóstico: {'disponible': bool, 'motivo': str, 'reintento_en_s': int}."""
    falta = max(0.0, _estado["hasta"] - time.monotonic())
    return {"disponible": falta == 0, "motivo": _estado["motivo"] if falta else "", "reintento_en_s": int(falta)}


def _pausar(segundos: float, motivo: str) -> None:
    nuevo = motivo != _estado["motivo"]
    _estado.update(hasta=time.monotonic() + segundos, motivo=motivo)
    (log.warning if nuevo else log.info)("LLM en pausa %d min: %s", segundos // 60, motivo)


def pedir_json(settings, sistema: str, usuario: str, max_tokens: int = 400) -> dict | None:
    if not settings.llm_on or time.monotonic() < _estado["hasta"]:
        return None
    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    body = {
        "model": settings.llm_model,
        "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    try:
        r = requests.post(url, json=body, timeout=settings.llm_timeout,
                          headers={"Authorization": f"Bearer {settings.llm_api_key}"})
        if r.status_code in (401, 403):
            _pausar(PAUSA_CLAVE_S, f"clave rechazada por la API (HTTP {r.status_code}): revisar LLM_API_KEY en .env")
            return None
        r.raise_for_status()
        txt = r.json()["choices"][0]["message"]["content"]
        _estado.update(hasta=0.0, motivo="")
        return parse_json(txt)
    except Exception as e:  # red, cuota, formato...
        _pausar(PAUSA_FALLO_S, f"no disponible: {str(e)[:160]}")
        return None


def parse_json(txt: str) -> dict | None:
    try:
        out = json.loads(txt)
        return out if isinstance(out, dict) else None
    except Exception:
        m = re.search(r"\{.*\}", txt or "", re.S)
        if m:
            try:
                out = json.loads(m.group(0))
                return out if isinstance(out, dict) else None
            except Exception:
                return None
    return None
