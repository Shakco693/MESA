"""El guardián de Actions tiene que saltar cuando debe."""
import pytest

from scripts import ci_politica as cp

OK = {"GOLD": {"candidatos": {"F2": {"aprueba_IS": True, "aprueba_OOS": True}}}}
D = lambda estado, riesgo: {"GOLD": {"estado": estado, "familia": "F2", "riesgo_pct": riesgo}}  # noqa: E731


def test_repo_actual_cumple():
    assert cp.main() == 0


@pytest.mark.parametrize("dep,res,errores", [
    (D("VALIDADA", 0.25), OK, 0), (D("VALIDADA", 0.25), {}, 1), (D("VALIDADA", 0.5), OK, 1),
    (D("INCUBACION", 0.10), {}, 0), (D("INCUBACION", 0.25), {}, 1), (D("OTRO", 0), {}, 1), (D("SOLO_ANALIZA", 9), {}, 0)])
def test_despliegues(dep, res, errores):
    assert len(cp.despliegues(dep, res, {})[0]) == errores


def test_pa_activa_o_con_mas_riesgo_falla():
    assert cp.despliegues({}, {}, {"estado": "ACTIVA"})[0]
    assert cp.despliegues({}, {}, {"estado": "EXPERIMENTAL", "riesgo_pct": 0.25})[0]


def test_detecta_topes_aflojados(monkeypatch):
    assert cp.topes() == []
    monkeypatch.setitem(cp.TOPE_SPREAD, "GOLD", 5.0)
    monkeypatch.setattr(cp.consenso, "RIESGO_PCT", 0.5)
    assert len(cp.topes()) == 2
