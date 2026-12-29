"""El guardián de Actions tiene que saltar cuando debe."""
import pytest

from scripts import ci_politica as cp

OK = {"GOLD": {"candidatos": {"F2": {"aprueba_IS": True, "aprueba_OOS": True}}}}


def _ficha(estado, riesgo):
    return {"GOLD": {"estado": estado, "familia": "F2", "riesgo_pct": riesgo}}


def test_repo_actual_cumple():
    assert cp.main() == 0
    assert {"don/DON", "pa/PA", "familias/DIA", "BTCUSD", "CONSENSO"} <= set(cp.fichas())


@pytest.mark.parametrize("ficha,res,errores", [
    (_ficha("VALIDADA", 0.25), OK, 0), (_ficha("VALIDADA", 0.25), {}, 1), (_ficha("VALIDADA", 0.5), OK, 1),
    (_ficha("ACTIVA", 0.10), {}, 0), (_ficha("ACTIVA", 0.25), {}, 1), (_ficha("INCUBACION", 0.25), {}, 1),
    (_ficha("OTRO", 0), {}, 1), (_ficha("CORTADA", 9), {}, 0)])
def test_despliegues(ficha, res, errores):
    assert len(cp.despliegues(ficha, res)[0]) == errores


def test_detecta_topes_aflojados(monkeypatch):
    assert cp.topes() == []
    monkeypatch.setitem(cp.TOPE_SPREAD, "GOLD", 5.0)
    monkeypatch.setitem(cp.SPREAD, "GOLD", 1.0)
    assert len(cp.topes()) == 2          # demo y real
    monkeypatch.setitem(cp.MAXIMOS, "riesgo_pct", 0.1)
    assert len(cp.topes()) == 4
