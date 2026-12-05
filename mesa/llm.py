"""Cliente LLM mínimo para APIs compatibles con OpenAI (DeepSeek por defecto). Siempre devuelve JSON o None.

El LLM nunca es imprescindible: si falla o no hay clave, los roles usan su versión determinista.
"""
from __future__ import annotations

import json
import logging
import re

import requests

log = logging.getLogger("mesa.llm")


def pedir_json(settings, sistema: str, usuario: str, max_tokens: int = 400) -> dict | None:
    if not settings.llm_on:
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
        r.raise_for_status()
        txt = r.json()["choices"][0]["message"]["content"]
        return parse_json(txt)
    except Exception as e:  # red, cuota, formato...
        log.warning("LLM no disponible: %s", str(e)[:200])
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
