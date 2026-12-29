"""Estado.guardar no debe tumbar el ciclo si Windows bloquea un instante state.json (WinError 5/32)."""
import os

import pytest

from mesa import journal
from mesa.journal import Estado


def test_guardar_reintenta_si_windows_bloquea(tmp_path, monkeypatch):
    est = Estado(tmp_path / "state.json")
    real = os.replace
    fallos = {"n": 0}

    def replace_flaky(a, b):
        if fallos["n"] < 3:
            fallos["n"] += 1
            raise PermissionError(5, "Acceso denegado")
        return real(a, b)

    monkeypatch.setattr(journal.os, "replace", replace_flaky)
    monkeypatch.setattr(journal.time, "sleep", lambda s: None)
    est["clave"] = "valor"
    assert fallos["n"] == 3
    assert Estado(tmp_path / "state.json")["clave"] == "valor"


def test_guardar_acaba_fallando_si_el_bloqueo_no_se_suelta(tmp_path, monkeypatch):
    est = Estado(tmp_path / "state.json")

    def siempre_falla(a, b):
        raise PermissionError(5, "Acceso denegado")

    monkeypatch.setattr(journal.os, "replace", siempre_falla)
    monkeypatch.setattr(journal.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        est["clave"] = "valor"
