import json
import os

from mesa import bitacora
from mesa.bitacora import Bitacora, escribir_json


def test_escribir_json_reintenta_si_windows_bloquea(tmp_path, monkeypatch):
    real, fallos = os.replace, {"n": 0}

    def replace_bloqueado(a, b):
        if fallos["n"] < 3:                       # como cuando el panel tiene el archivo abierto
            fallos["n"] += 1
            raise PermissionError(5, "Acceso denegado")
        return real(a, b)

    monkeypatch.setattr(bitacora.os, "replace", replace_bloqueado)
    monkeypatch.setattr(bitacora.time, "sleep", lambda s: None)
    p = tmp_path / "panel.json"
    escribir_json(p, {"ok": 1})
    assert json.loads(p.read_text(encoding="utf-8")) == {"ok": 1} and fallos["n"] == 3


def test_bitacora_no_aborta_el_ciclo_si_no_puede_escribir(tmp_path, monkeypatch):
    def siempre_bloqueado(a, b):
        raise PermissionError(5, "Acceso denegado")

    monkeypatch.setattr(bitacora.os, "replace", siempre_bloqueado)
    monkeypatch.setattr(bitacora.time, "sleep", lambda s: None)
    b = Bitacora(tmp_path)                        # no lanza
    with b.rol("radar") as r:
        r["resumen"] = "ok"
    b.terminar(decision={"accion": "ESPERAR"})
    assert b.d["roles"]["radar"]["estado"] == "listo" and b.d["estado"] == "terminado"
