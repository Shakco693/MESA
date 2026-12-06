"""Reglas de corte de VIGILANCIA.md."""
import json

from mesa import vigilancia as v


def test_metricas_y_reglas():
    assert v.regla_corte(v.metricas([]), 5.5) is None
    m = v.metricas([2.0, -1, -1, 2.0, -1])
    assert m["n"] == 5 and m["racha"] == 2 and m["dd_r"] == 2.0
    assert "caída" in v.regla_corte(v.metricas([-1.0] * 7 + [0.5]), 1.7)          # dd 7 > máx(3.4, 6)
    assert v.regla_corte(v.metricas([-1.0] * 7 + [0.5]), 5.5) is None             # dd 7 < 11
    assert "racha" in v.regla_corte(v.metricas([3.0] * 5 + [-1.0] * 9), 20)
    rs = [-1.0, 0.2, -1.0, -1.0, 0.5, -1.0, -0.8, 0.3, -1.0, -0.9]
    assert "operaciones" in v.regla_corte(v.metricas(rs), 20)


def test_revisar_corta_y_avisa(monkeypatch, tmp_path):
    dep = tmp_path / "despliegue.json"
    dep.write_text(json.dumps({"GOLD": {"estado": "INCUBACION", "familia": "F2", "riesgo_pct": 0.1},
                               "EURUSD": {"estado": "SOLO_ANALIZA", "familia": None}}))
    monkeypatch.setattr(v.f2, "DESPLIEGUE", dep)
    monkeypatch.setattr(v, "operaciones_vivo", lambda mt, sym, **kw: [-1.0] * 9)
    from mesa import estrategia_pa
    monkeypatch.setattr(estrategia_pa, "DESPLIEGUE", tmp_path / "pa_no_existe.json")
    monkeypatch.setattr(v, "referencia_is", lambda sym, fam: {"r_medio": 0.11, "dd_r": 5.5})
    enviados = []

    class S:
        simbolos = ["GOLD", "EURUSD"]

    class MT:
        def para(self, sym):
            return self

    class TG:
        def enviar(self, t):
            enviados.append(t)
    est = v.revisar(S(), MT(), TG())
    d = json.loads(dep.read_text(encoding="utf-8"))
    assert d["GOLD"]["estado"] == "SOLO_ANALIZA" and "racha" in d["GOLD"]["corte"]
    assert enviados and "GOLD" in enviados[0]
    assert "GOLD" in v.informe(est) and "EURUSD" in v.informe(est)


def test_pa_experimental_corta_solo_el_patron_perdedor(monkeypatch, tmp_path):
    from mesa import estrategia_pa as pa
    dep = tmp_path / "pa.json"
    dep.write_text(json.dumps({"estado": "EXPERIMENTAL", "simbolo": "BTCUSD", "patrones": ["RR", "IB"], "params": {}}))
    monkeypatch.setattr(pa, "DESPLIEGUE", dep)
    vistos = []

    def ops(mt, sym, prefijo=None, **kw):
        vistos.append(prefijo)
        return [-1.0] * 9 if prefijo == "mesa_pa_RR" else [1.0, -1.0]
    monkeypatch.setattr(v, "operaciones_vivo", ops)
    enviados = []

    class MT:
        def para(self, sym):
            return self

    class TG:
        def enviar(self, t):
            enviados.append(t)
    est = v.revisar_pa(MT(), TG())
    d = json.loads(dep.read_text(encoding="utf-8"))
    assert vistos == ["mesa_pa_RR", "mesa_pa_IB"]
    assert d["patrones"] == ["IB"] and d["estado"] == "EXPERIMENTAL" and "caída" in d["cortados"]["RR"]["corte"]
    assert len(enviados) == 1 and "PA RR" in enviados[0] and "PA_IB" in est
    # si se corta el último, la familia vuelve a SOMBRA
    monkeypatch.setattr(v, "operaciones_vivo", lambda mt, sym, prefijo=None, **kw: [-1.0] * 9)
    v.revisar_pa(MT(), TG())
    d = json.loads(dep.read_text(encoding="utf-8"))
    assert d["patrones"] == [] and d["estado"] == "SOMBRA"
