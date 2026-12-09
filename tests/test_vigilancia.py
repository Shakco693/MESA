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


def test_operaciones_vivo_cuenta_cierre_hecho_por_otro_ea():
    """PA abierta por la Mesa y cerrada por un EA sin magic: debe contar para la regla de corte."""
    from datetime import timedelta
    from types import SimpleNamespace as NS
    from mesa import vigilancia as vg
    t0 = int(vg.INICIO_SERVIDOR.timestamp()) + 3600
    deals = [NS(magic=7700000, position_id=5, symbol="BTCUSD", time=t0, profit=0.0, swap=0.0, commission=0.0,
                entry=0, price=100.0, volume=1.0, comment="mesa_pa_BL"),
             NS(magic=0, position_id=5, symbol="BTCUSD", time=t0 + 60, profit=10.0, swap=0.0, commission=0.0,
                entry=1, price=99.0, volume=1.0, comment="")]

    class M5:
        DEAL_ENTRY_IN, DEAL_ENTRY_OUT, DEAL_ENTRY_OUT_BY = 0, 1, 3
        def history_deals_get(self, a, b): return deals
        def history_orders_get(self, position): return [NS(sl=110.0, time_setup=t0)]
        def symbol_info(self, s): return NS(trade_tick_size=1.0, trade_tick_value=1.0)

    mt = NS(mt5=M5(), s=NS(magic=7700000))
    r = vg.operaciones_vivo(mt, "BTCUSD", prefijo="mesa_pa_BL")
    assert len(r) == 1 and r[0] > 0


def test_vigilancia_corta_0_avisa_pero_no_apaga(monkeypatch, tmp_path):
    """VIGILANCIA_CORTA=0 (9-dic, "todo en ambiente real nada en sombra"): nada pasa a SOLO_ANALIZA ni a SOMBRA."""
    from mesa import estrategia_pa as pa
    dep = tmp_path / "despliegue.json"
    dep.write_text(json.dumps({"GOLD": {"estado": "INCUBACION", "familia": "F2", "riesgo_pct": 0.1},
                               "CONSENSO": {"estado": "EXPERIMENTAL", "familia": "CONSENSO", "riesgo_pct": 0.1}}))
    pa_dep = tmp_path / "pa.json"
    pa_dep.write_text(json.dumps({"estado": "EXPERIMENTAL", "simbolo": "BTCUSD", "patrones": ["RR"], "params": {}}))
    monkeypatch.setattr(v.f2, "DESPLIEGUE", dep)
    monkeypatch.setattr(pa, "DESPLIEGUE", pa_dep)
    monkeypatch.setattr(v, "operaciones_vivo", lambda mt, sym, **kw: [-1.0] * 12)
    monkeypatch.setattr(v, "referencia_is", lambda sym, fam: {"r_medio": 0.11, "dd_r": 5.5})
    monkeypatch.setattr(v, "revisar_familia", lambda *a, **k: {})
    enviados = []

    class S:
        simbolos = ["GOLD"]
        vigilancia_corta = False

    class MT:
        def para(self, sym):
            return self

    class TG:
        def enviar(self, t):
            enviados.append(t)
    v.revisar(S(), MT(), TG())
    d = json.loads(dep.read_text(encoding="utf-8"))
    assert d["GOLD"]["estado"] == "INCUBACION" and d["CONSENSO"]["estado"] == "EXPERIMENTAL"
    dp = json.loads(pa_dep.read_text(encoding="utf-8"))
    assert dp["estado"] == "EXPERIMENTAL" and dp["patrones"] == ["RR"]
    assert enviados == []


def test_vigilancia_corta_se_lee_del_env(monkeypatch, tmp_path):
    from mesa.config import load_settings
    env = tmp_path / ".env"
    env.write_text("MODO=demo\nVIGILANCIA_CORTA=0\n", encoding="utf-8")
    monkeypatch.setenv("VIGILANCIA_CORTA", "0")
    assert load_settings(env).vigilancia_corta is False
    monkeypatch.setenv("VIGILANCIA_CORTA", "1")
    assert load_settings(env).vigilancia_corta is True
