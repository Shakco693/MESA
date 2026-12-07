"""El disyuntor del LLM: una clave rechazada no se reintenta en cada ciclo."""
from types import SimpleNamespace

from mesa import llm


class _Resp:
    def __init__(self, code):
        self.status_code = code

    def raise_for_status(self):
        raise RuntimeError(f"HTTP {self.status_code}")


def _settings():
    return SimpleNamespace(llm_on=True, llm_base_url="https://x", llm_model="m", llm_timeout=1, llm_api_key="k")


def test_401_pausa_y_no_reintenta(monkeypatch):
    llamadas = []
    monkeypatch.setattr(llm.requests, "post", lambda *a, **k: llamadas.append(1) or _Resp(401))
    llm._estado.update(hasta=0.0, motivo="")
    assert llm.pedir_json(_settings(), "s", "u") is None
    assert llm.pedir_json(_settings(), "s", "u") is None
    assert len(llamadas) == 1
    e = llm.estado()
    assert not e["disponible"] and "401" in e["motivo"] and e["reintento_en_s"] > 3600
    llm._estado.update(hasta=0.0, motivo="")


def test_fallo_de_red_pausa_corta(monkeypatch):
    def boom(*a, **k):
        raise ConnectionError("sin red")
    monkeypatch.setattr(llm.requests, "post", boom)
    llm._estado.update(hasta=0.0, motivo="")
    assert llm.pedir_json(_settings(), "s", "u") is None
    assert 0 < llm.estado()["reintento_en_s"] <= llm.PAUSA_FALLO_S
    llm._estado.update(hasta=0.0, motivo="")
