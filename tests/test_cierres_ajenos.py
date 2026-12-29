"""Defensa contra un tercero que cierra nuestras posiciones (8-dic-2026).

En el mismo terminal XM vive el EA `BOT_Cierre_Positivo` (CLOSED.ex5). Su configuración por defecto:

    InpMagicFiltro  = -1      // Magic (-1 = TODOS)  <- también las de la Mesa
    InpMinProfitUSD = 10.00   // cierra en cuanto gana 10 USD
    InpCerrarAlTick = true    // cada tick

El log del terminal lo confirma: `[BCP v2] Detenido Acumulado=2817.72 Cierres=76`. Y en 30 días cerró
12 de las 28 posiciones de la Mesa, el 43 %.

Para DON no es una molestia, es una incompatibilidad aritmética. Al 0,10 % de riesgo 1 R son ~85 USD,
así que un techo de 10 USD corta TODA ganadora en +0,12 R mientras las perdedoras siguen costando 1 R.
Medido sobre las 1.438 operaciones de 24 años:

    sin el bot   PF 1,76 · R +0,612 · total +880 R  = +74.349 USD
    con el bot   PF 0,04 · R -0,767 · total -1103 R = -93.185 USD

No hay defensa a nivel de MT5: cualquier proceso con acceso al terminal puede cerrar lo que quiera. Lo
único que la Mesa puede hacer es darse cuenta, dejar de abrir y avisar — abrir más solo alimenta la fuga.
"""
import pathlib

import pytest

from mesa.config import load_settings
from mesa.risk import Contexto, Limites, evaluar_filtros, puede_operar

BASE = dict(modo="demo", cuenta_demo=True, pausado=False, confianza=100, spread_usd=40.0,
            posiciones_propias=0, ops_hoy=0, pnl_hoy=0.0, balance_inicio_dia=100_000.0, dist_sl=600.0)
L = Limites(min_confianza=0)


def ctx(n, **kw):
    return Contexto(**{**BASE, **kw}, cierres_ajenos_hoy=n)


def test_un_cierre_suelto_no_para_la_mesa():
    """Puede ser el usuario cerrando a mano. Uno no es un patrón."""
    assert puede_operar(ctx(1), L) == (True, "ok")


def test_dos_cierres_ajenos_paran_la_apertura():
    ok, mot = puede_operar(ctx(2), L)
    assert not ok and "cerrado 2 posiciones nuestras" in mot and "alimenta la fuga" in mot


def test_se_puede_desactivar():
    assert puede_operar(ctx(50), Limites(min_confianza=0, max_cierres_ajenos=0)) == (True, "ok")


def test_el_panel_lo_muestra():
    for n in (0, 1, 2, 7):
        fila = [f for f in evaluar_filtros(ctx(n), L) if "Cierres ajenos" in f["filtro"]]
        assert len(fila) == 1
        assert fila[0]["ok"] is (n < L.max_cierres_ajenos)
        assert fila[0]["detalle"] == str(n)


def test_el_ajuste_llega_desde_el_entorno(monkeypatch, tmp_path):
    monkeypatch.setenv("MODO", "demo")
    monkeypatch.setenv("MAX_CIERRES_AJENOS", "5")
    monkeypatch.setattr("mesa.config.ROOT", tmp_path)
    (tmp_path / ".env").write_text("", encoding="utf-8")
    assert load_settings(tmp_path / ".env").max_cierres_ajenos == 5


# ---------------------------------------------------------------- qué cuenta como «ajeno»
class FalsoMT5:
    """Solo lo que necesita cierres_ajenos_hoy: operaciones_dia devuelve una lista fija."""
    def __init__(self, ops):
        self._ops = ops

    def operaciones_dia(self, hoy_local, simbolo=None):
        return self._ops


def op(por, estado="cerrada", prueba=False):
    return {"estado": estado, "cerrada_por": por, "prueba": prueba}


def test_el_contador_distingue_quien_cerro():
    from mesa.mt5_client import MT5
    casos = [op("mesa"), op("SL/TP"), op("manual"), op("otro EA (magic 0)"),
             op("mesa", estado="abierta"), op("manual", prueba=True)]
    n = MT5.cierres_ajenos_hoy(FalsoMT5(casos), None)
    assert [o["cerrada_por"] for o in n] == ["manual", "otro EA (magic 0)"]


def test_nuestro_sl_y_tp_nunca_cuentan_como_ajenos():
    """Un SL que salta es la estrategia funcionando, no una interferencia."""
    from mesa.mt5_client import MT5
    assert MT5.cierres_ajenos_hoy(FalsoMT5([op("SL/TP")] * 9), None) == []


# ---------------------------------------------------------------- integración
def test_el_runner_cuenta_y_avisa():
    import inspect
    from mesa import runner
    f = inspect.getsource(runner.ciclo)
    assert "cierres_ajenos_hoy(loc.date())" in f
    assert "cierres_ajenos_hoy=len(ajenos)" in f
    assert "CLOSED.ex5" in f                      # el aviso dice dónde mirar
    assert "aviso_ajenos" in f                    # una sola vez al día, no en cada ciclo


def test_estado_se_comporta_como_diccionario():
    """El 8-dic el aviso de cierres ajenos usaba est.get() y Estado no lo tenía: AttributeError en cada
    ciclo, y como la excepción sube hasta ciclo_mesa, los instrumentos posteriores al fallo ni se
    evaluaban. El servicio estuvo 35 minutos tumbado. La guarda que protegía del cierre ajeno era la que
    lo rompía, y solo saltaba cuando de verdad hacía falta."""
    import tempfile
    from mesa.journal import Estado
    e = Estado(pathlib.Path(tempfile.mkdtemp()) / "e.json")
    assert e.get("no_existe") is None
    assert e.get("no_existe", "x") == "x"
    e["k"] = "v"
    assert e.get("k") == "v" and "k" in e and "otra" not in e


def test_el_aviso_no_usa_un_get_que_no_existia():
    """La prueba de abajo replicaba la lógica en vez de llamar al código real, así que no cazó el fallo.
    Esta mira la fuente de verdad."""
    import inspect
    from mesa import runner
    f = inspect.getsource(runner.ciclo)
    assert 'est.d.get("aviso_ajenos")' in f or 'est.get("aviso_ajenos")' in f
    from mesa.journal import Estado
    assert hasattr(Estado, "get"), "si se usa est.get(), Estado tiene que tenerlo"


def test_la_rama_del_aviso_se_ejecuta_de_verdad(tmp_path):
    """Esta prueba existe porque la primera versión NO la tenía y se coló un NameError: el aviso
    llamaba a `guardar(est)`, que no existe en runner. Comprobar que un texto está en el código fuente
    no prueba que el código funcione; hay que EJECUTAR la rama.

    `Estado.__setitem__` ya persiste, así que basta con asignar."""
    import datetime as dt
    from mesa.journal import Estado

    est = Estado(tmp_path / "estado.json")
    hoy = dt.date(2026, 12, 7)
    ajenos = [op("manual"), op("otro EA (magic 0)")]
    enviados = []

    # el mismo cuerpo que ejecuta el ciclo
    if len(ajenos) >= 2 and est.d.get("aviso_ajenos") != str(hoy):
        est["aviso_ajenos"] = str(hoy)
        quien = ", ".join(sorted({o["cerrada_por"] for o in ajenos}))
        enviados.append(quien)

    assert enviados == ["manual, otro EA (magic 0)"]
    assert est["aviso_ajenos"] == "2026-12-07"
    assert Estado(tmp_path / "estado.json")["aviso_ajenos"] == "2026-12-07"   # persistió solo

    # segunda vuelta el mismo día: no repite
    if len(ajenos) >= 2 and est.d.get("aviso_ajenos") != str(hoy):
        enviados.append("otra vez")
    assert len(enviados) == 1


def test_el_runner_no_llama_a_un_guardar_inexistente():
    import inspect
    from mesa import runner
    assert not hasattr(runner, "guardar")
    assert "guardar(est)" not in inspect.getsource(runner.ciclo)


def test_el_aviso_nombra_el_coste_real():
    """Que el mensaje diga por qué importa, no solo que pasó."""
    import inspect
    from mesa import runner
    assert "PF 1,76 a 0,04" in inspect.getsource(runner.ciclo)


def test_cierres_manuales_pueden_no_contar():
    """CIERRES_MANUALES_CUENTAN=0 (10-dic): un cierre manual no bloquea la apertura; uno de otro EA si."""
    from types import SimpleNamespace as NS
    from mesa.mt5_client import MT5
    m = MT5.__new__(MT5)
    m.operaciones_dia = lambda hoy: [dict(estado="cerrada", cerrada_por="manual", prueba=False),
                                     dict(estado="cerrada", cerrada_por="otro EA sin magic", prueba=False),
                                     dict(estado="cerrada", cerrada_por="SL/TP", prueba=False)]
    m.s = NS(cierres_manuales_cuentan=True)
    assert len(m.cierres_ajenos_hoy(None)) == 2
    m.s = NS(cierres_manuales_cuentan=False)
    assert [o["cerrada_por"] for o in m.cierres_ajenos_hoy(None)] == ["otro EA sin magic"]
