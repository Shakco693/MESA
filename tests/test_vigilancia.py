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


# ---------------------------------------------------------------- el umbral de corte de DON
#
# Hallazgo de la auditoría del 15-dic-2026. `revisar_familia` leía la evidencia del instrumento
# (`ev`) para el informe y acto seguido llamaba a `regla_corte(m, 0.0)`, tirando la caída de
# referencia que tenía en la mano. Con dd_is=0 el límite se queda en el suelo de 6 R.
#
# 6 R está MUY por debajo de lo que la propia estrategia espera: el despliegue mide caídas de 19,5 R
# (US100Cash), 19,6 (ETHUSD), 27,1 (GOLD) y 35,8 (BTCUSD), y el Monte Carlo por bloques da p50 de
# cartera en 35,3 R. Es decir: la alarma saltaba en operativa perfectamente sana, y en los cuatro
# instrumentos. Una alarma que suena siempre enseña al operador a ignorarla.
#
# `regla_corte` ya estaba bien escrita —`limite_dd = max(2*dd_is, 6.0)`, que es lo que F2 usa con su
# `referencia_is`—. Lo roto era pasarle un cero.

def test_el_limite_de_caida_de_don_sale_de_su_evidencia_no_de_un_cero():
    """Una caída normal para el instrumento NO puede disparar la regla de corte."""
    from mesa import vigilancia as vg
    esperadas = {"BTCUSD": 35.8, "GOLD": 27.1, "US100Cash": 19.5, "ETHUSD": 19.6}
    for sym, dd_is in esperadas.items():
        # una caída igual a la medida en backtest: es lo esperado, no una anomalía
        m = {"n": 20, "total_r": 1.0, "r_medio": 0.05, "t": 0.3, "dd_r": dd_is, "racha": 3}
        assert vg.regla_corte(m, dd_is) is None, (
            f"{sym}: corta con una caída de {dd_is} R, que es justo la que su backtest predice")
        # el doble de la medida sí es anomalía
        m2 = {**m, "dd_r": 2 * dd_is + 0.1}
        assert vg.regla_corte(m2, dd_is) is not None, f"{sym}: no corta ni al doble de su caída"


def test_revisar_familia_pasa_la_caida_de_la_evidencia(monkeypatch, tmp_path):
    """Ejecutado de verdad: con 30 R de caída en BTCUSD (dd_is 35,8) NO debe avisar."""
    import json
    from types import SimpleNamespace
    from mesa import vigilancia as vg, estrategia_don as don

    dep = {"estado": "ACTIVA", "simbolos": ["BTCUSD"],
           "evidencia": {"BTCUSD": {"r_medio": 0.723, "dd_r": 35.8, "racha": 21}}}
    f = tmp_path / "despliegue.json"
    f.write_text(json.dumps(dep), encoding="utf-8")
    monkeypatch.setattr(don, "DESPLIEGUE", f)

    # El perfil REAL de DON: acierta el 28 %, la ganadora vale ~+5 R y la perdedora es el stop (-1 R).
    # Gana 50 R y devuelve 28,5 en una racha de 20. Para BTCUSD eso es duro pero previsto: su backtest
    # mide 35,8 R de caída y 21 de racha. Nada de esto debe disparar la alarma.
    rs = [5.0] * 10 + [-1.0] * 20 + [0.5] + [-1.0] * 9
    monkeypatch.setattr(vg, "operaciones_vivo", lambda *a, **k: rs)
    avisos = []
    tg = SimpleNamespace(enviar=lambda m: avisos.append(m))
    s = SimpleNamespace(simbolos=["BTCUSD"])
    mt = SimpleNamespace(para=lambda sym: None)

    out = vg.revisar_familia(s, mt, tg, "DON", "mesa_don")
    assert out["DON_BTCUSD"]["ref"]["dd_r"] == 35.8, "la referencia del informe sigue en 0"
    assert out["DON_BTCUSD"]["ref"]["racha"] == 21, "la racha de referencia sigue en 0"
    assert avisos == [], f"avisó por una caída normal del instrumento: {avisos}"


def test_la_racha_limite_de_don_tambien_sale_de_su_evidencia():
    """DON acierta el 28 %: vive en rachas largas. Su backtest mide 12 (ETHUSD) a 21 (BTCUSD).

    Un tope fijo de 8 avisaba en operativa normal en los cuatro instrumentos."""
    from mesa import vigilancia as vg
    for sym, racha_is in {"BTCUSD": 21, "GOLD": 14, "US100Cash": 13, "ETHUSD": 12}.items():
        sano = {"n": 30, "total_r": 1.0, "r_medio": 0.03, "t": 0.2, "dd_r": 1.0, "racha": racha_is}
        assert vg.regla_corte(sano, 35.8, racha_is) is None, (
            f"{sym}: avisa con una racha de {racha_is}, que es la que su backtest ya vio")
        malo = {**sano, "racha": racha_is + 1}
        assert vg.regla_corte(malo, 35.8, racha_is) is not None, (
            f"{sym}: no avisa al superar su peor racha histórica")


def test_sin_referencia_siguen_los_suelos_de_siempre():
    """Consenso y PA llaman sin referencia: su comportamiento no cambia."""
    from mesa import vigilancia as vg
    assert vg.regla_corte({"n": 5, "r_medio": 0.0, "t": 0.0, "dd_r": 6.1, "racha": 0}, 0.0)
    assert vg.regla_corte({"n": 5, "r_medio": 0.0, "t": 0.0, "dd_r": 1.0, "racha": 9}, 0.0)
    assert vg.regla_corte({"n": 5, "r_medio": 0.0, "t": 0.0, "dd_r": 1.0, "racha": 8}, 0.0) is None


# ---------------------------------------------------------------- DIA sin vigilancia
#
# Hallazgo de la auditoría del 15-dic-2026. `revisar` vigila F2, PA, DON y LH. DIA no está en la
# lista, y DIA ES una familia desplegada: EXPERIMENTAL en BTCUSD y ETHUSD al 0,10 %. Estaba operando
# sin regla de corte, sin informe semanal y sin aviso de ningún tipo.
#
# Su despliegue trae caída de referencia (17,0 R en BTCUSD, 18,4 en ETHUSD) pero no racha, así que
# esa cae al suelo de 8 hasta que se mida: sin referencia, el criterio conservador de siempre.

def test_revisar_familia_acepta_DIA(monkeypatch):
    """Antes esto era un KeyError: DIA no estaba en el mapa de módulos.

    Corre contra el despliegue REAL de DIA, así que también vigila que siga teniendo la forma que
    `revisar_familia` espera (estado, simbolos, evidencia)."""
    from types import SimpleNamespace
    from mesa import vigilancia as vg
    monkeypatch.setattr(vg, "operaciones_vivo", lambda *a, **k: [])
    s = SimpleNamespace(simbolos=["BTCUSD", "ETHUSD"])
    out = vg.revisar_familia(s, SimpleNamespace(para=lambda x: None), SimpleNamespace(enviar=lambda m: None),
                             "DIA", "mesa_dia")
    assert out, "revisar_familia no devuelve nada para DIA"
    assert any(k.startswith("DIA_") for k in out), f"DIA no vigila ningún instrumento: {list(out)}"


def test_dia_entra_en_la_vigilancia_y_avisa(monkeypatch, tmp_path):
    """Ejecutado de verdad: una racha mala en DIA tiene que llegar al operador."""
    import json
    from types import SimpleNamespace
    from mesa import vigilancia as vg, estrategia_dia as diaria

    f = tmp_path / "dia.json"
    f.write_text(json.dumps({"estado": "EXPERIMENTAL", "simbolos": ["BTCUSD"],
                             "evidencia": {"BTCUSD": {"r_medio": 1.187, "dd_r": 17.0}}}), encoding="utf-8")
    monkeypatch.setattr(diaria, "DESPLIEGUE", f)
    monkeypatch.setattr(vg, "operaciones_vivo", lambda *a, **k: [-1.0] * 12)   # racha de 12 > suelo 8
    avisos = []
    out = vg.revisar_familia(SimpleNamespace(simbolos=["BTCUSD"]),
                             SimpleNamespace(para=lambda x: None),
                             SimpleNamespace(enviar=lambda m: avisos.append(m)), "DIA", "mesa_dia")
    assert "DIA_BTCUSD" in out, "DIA no aparece en el estado de la vigilancia"
    assert avisos and "DIA" in avisos[0] and "BTCUSD" in avisos[0], f"no avisó: {avisos}"


def test_revisar_incluye_a_dia_en_el_informe(monkeypatch, tmp_path):
    """El parte semanal tiene que nombrar a todo lo que opera. Antes DIA no salía."""
    import json
    from types import SimpleNamespace
    from mesa import vigilancia as vg, estrategia_dia as diaria, estrategia_pa, estrategia_don as don
    from mesa import estrategia_lh as lh

    f2dep = tmp_path / "f2.json"
    f2dep.write_text(json.dumps({"BTCUSD": {"estado": "SOLO_ANALIZA", "familia": None}}), encoding="utf-8")
    monkeypatch.setattr(vg.f2, "DESPLIEGUE", f2dep)
    monkeypatch.setattr(estrategia_pa, "DESPLIEGUE", tmp_path / "no_existe.json")
    monkeypatch.setattr(lh, "DESPLIEGUE", tmp_path / "no_existe_lh.json")
    monkeypatch.setattr(don, "DESPLIEGUE", tmp_path / "no_existe_don.json")
    fd = tmp_path / "dia.json"
    fd.write_text(json.dumps({"estado": "EXPERIMENTAL", "simbolos": ["BTCUSD"],
                              "evidencia": {"BTCUSD": {"r_medio": 1.187, "dd_r": 17.0}}}), encoding="utf-8")
    monkeypatch.setattr(diaria, "DESPLIEGUE", fd)
    monkeypatch.setattr(vg, "operaciones_vivo", lambda *a, **k: [1.0, -1.0, 2.0])

    est = vg.revisar(SimpleNamespace(simbolos=["BTCUSD"], vigilancia_corta=False),
                     SimpleNamespace(para=lambda x: None), SimpleNamespace(enviar=lambda m: None))
    assert any("DIA" in k for k in est), f"DIA no está en el estado: {list(est)}"
    assert "DIA" in vg.informe(est), "el informe semanal no menciona a DIA"
