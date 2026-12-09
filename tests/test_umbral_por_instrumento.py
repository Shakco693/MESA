"""Umbral y margen del CONSENSO por instrumento (UMBRAL_CONSENSO_<SIMBOLO> / MARGEN_CONSENSO_<SIMBOLO>).

Lo que garantizan estas pruebas:
- sin claves en el entorno, todo el mundo sigue con 70/45 (lo de siempre);
- Oro, Nasdaq y EURUSD pueden bajar el listón SOLO en MODO=demo, con suelo duro 50/25;
- BTCUSD no tiene ajuste: aunque el .env traiga UMBRAL_CONSENSO_BTCUSD=50, Bitcoin va con 70/45 y con la
  MIN_CONFIANZA global. Su comportamiento no cambia.

El entorno se aísla con monkeypatch y se carga un .env vacío (tmp_path), así que el .env real del usuario
nunca se lee ni se toca.
"""
from types import SimpleNamespace

import pytest

from mesa import consenso
from mesa.config import (MARGEN_CONSENSO, SUELO_MARGEN_CONSENSO, SUELO_UMBRAL_CONSENSO, UMBRAL_CONSENSO,
                         Settings, load_settings)
from mesa.risk import Contexto, puede_operar
from mesa.runner import limites, margen_consenso, texto_umbrales_consenso, umbral_consenso
from mesa.strategy import Graficos, Radar

CLAVES = [f"{p}_CONSENSO_{s}" for p in ("UMBRAL", "MARGEN")
          for s in ("GOLD", "US100CASH", "EURUSD", "BTCUSD")]


@pytest.fixture
def cargar(monkeypatch, tmp_path):
    """Carga Settings con un entorno limpio: solo lo que pida la prueba, nunca el .env real."""
    def _cargar(**env):
        for k in list(CLAVES) + ["MODO", "MIN_CONFIANZA", "SIMBOLOS", "CONSENSO"]:
            monkeypatch.delenv(k, raising=False)
        for k, v in env.items():
            monkeypatch.setenv(k, str(v))
        monkeypatch.setattr("mesa.config.ROOT", tmp_path)
        vacio = tmp_path / ".env"
        vacio.write_text("", encoding="utf-8")
        return load_settings(vacio)
    return _cargar


# ------------------------------------------------------------------ config
def test_sin_claves_todo_el_mundo_sigue_en_70_45(cargar):
    s = cargar(MODO="demo")
    for sym in s.simbolos:
        assert (s.umbral_consenso(sym), s.margen_consenso(sym)) == (70, 45)
        assert s.min_confianza_de(sym) == 70
    assert (UMBRAL_CONSENSO, MARGEN_CONSENSO) == (70, 45)


def test_el_global_del_consenso_y_el_de_config_son_el_mismo():
    """Si se separan, el panel enseñaría un umbral y el Jefe usaría otro."""
    assert (consenso.UMBRAL, consenso.MARGEN) == (UMBRAL_CONSENSO, MARGEN_CONSENSO)


def test_oro_baja_a_60_40_en_demo(cargar):
    s = cargar(MODO="demo", UMBRAL_CONSENSO_GOLD=60, MARGEN_CONSENSO_GOLD=40)
    assert (s.umbral_consenso("GOLD"), s.margen_consenso("GOLD")) == (60, 40)
    assert s.min_confianza_de("GOLD") == 60          # el umbral ES la confianza mínima del instrumento
    # y no se contagia a nadie más
    assert (s.umbral_consenso("BTCUSD"), s.margen_consenso("BTCUSD")) == (70, 45)
    assert (s.umbral_consenso("EURUSD"), s.margen_consenso("US100Cash")) == (70, 45)
    assert s.min_confianza == 70                      # la global no se toca


def test_nasdaq_y_eurusd_tambien(cargar):
    s = cargar(MODO="demo", UMBRAL_CONSENSO_US100CASH=60, MARGEN_CONSENSO_US100CASH=40,
               UMBRAL_CONSENSO_EURUSD=60, MARGEN_CONSENSO_EURUSD=40)
    assert (s.umbral_consenso("US100Cash"), s.margen_consenso("US100Cash")) == (60, 40)
    assert (s.umbral_consenso("EURUSD"), s.margen_consenso("EURUSD")) == (60, 40)


def test_suelo_duro(cargar):
    """Por debajo del suelo el .env no manda, pase lo que pase.

    El suelo bajó de 50/25 a 35/15 el 9-dic a petición del usuario, que quería ver a los agentes abrir
    operaciones (ADR-0012). Sigue existiendo un suelo: lo que cambió es dónde está, no que lo haya."""
    s = cargar(MODO="demo", UMBRAL_CONSENSO_GOLD=10, MARGEN_CONSENSO_GOLD=0,
               UMBRAL_CONSENSO_EURUSD=-99, MARGEN_CONSENSO_EURUSD=-99)
    assert (s.umbral_consenso("GOLD"), s.margen_consenso("GOLD")) == (SUELO_UMBRAL_CONSENSO,
                                                                      SUELO_MARGEN_CONSENSO) == (35, 15)
    assert (s.umbral_consenso("EURUSD"), s.margen_consenso("EURUSD")) == (35, 15)
    assert s.min_confianza_de("GOLD") == 35
    assert SUELO_UMBRAL_CONSENSO > 0 and SUELO_MARGEN_CONSENSO > 0, "el suelo no puede desaparecer"


def test_subirlo_si_se_puede_porque_aprieta(cargar):
    s = cargar(MODO="demo", UMBRAL_CONSENSO_GOLD=85, MARGEN_CONSENSO_GOLD=60)
    assert (s.umbral_consenso("GOLD"), s.margen_consenso("GOLD")) == (85, 60)
    assert s.min_confianza_de("GOLD") == 85


def test_en_modo_real_se_ignoran(cargar):
    """El ajuste vive en demo. En real todos los instrumentos van con 70/45, como siempre."""
    s = cargar(MODO="real", UMBRAL_CONSENSO_GOLD=60, MARGEN_CONSENSO_GOLD=40,
               UMBRAL_CONSENSO_US100CASH=50, UMBRAL_CONSENSO_EURUSD=50)
    assert s.consenso_por_simbolo == {}
    for sym in s.simbolos:
        assert (s.umbral_consenso(sym), s.margen_consenso(sym)) == (70, 45)
        assert s.min_confianza_de(sym) == 70


def test_en_solo_senales_tambien_se_ignoran(cargar):
    s = cargar(MODO="solo_senales", UMBRAL_CONSENSO_GOLD=60)
    assert s.umbral_consenso("GOLD") == 70


def test_bitcoin_ya_admite_ajuste_como_los_demas(cargar):
    """BTCUSD estuvo congelado en 70/45 mientras duró su estrategia PA. El 9-dic-2026 el usuario
    autorizó bajar umbrales en TODOS los instrumentos y `SIN_AJUSTE_CONSENSO` quedó vacío.

    Esta prueba no celebra el cambio: lo fija. Si alguien vuelve a excluir a Bitcoin, falla y obliga a
    decidirlo a propósito. Y conste que a Bitcoin el umbral no le sirve de nada cuando sus agentes
    empatan —el 9-dic puntuaba 10 a favor y 10 en contra, y un empate no tiene lado ganador."""
    from mesa.config import SIN_AJUSTE_CONSENSO
    s = cargar(MODO="demo", UMBRAL_CONSENSO_BTCUSD=50, MARGEN_CONSENSO_BTCUSD=25,
               UMBRAL_CONSENSO_GOLD=60, MARGEN_CONSENSO_GOLD=40)
    if "BTCUSD" in SIN_AJUSTE_CONSENSO:
        assert "BTCUSD" not in s.consenso_por_simbolo
        assert (s.umbral_consenso("BTCUSD"), s.margen_consenso("BTCUSD")) == (70, 45)
    else:
        assert s.consenso_por_simbolo["BTCUSD"] == (50, 25)
        assert s.min_confianza_de("BTCUSD") == 50


def test_una_sola_clave_deja_la_otra_en_su_global(cargar):
    s = cargar(MODO="demo", UMBRAL_CONSENSO_GOLD=60)
    assert (s.umbral_consenso("GOLD"), s.margen_consenso("GOLD")) == (60, 45)


def test_la_linea_del_log_lista_los_cuatro(cargar):
    s = cargar(MODO="demo", UMBRAL_CONSENSO_GOLD=60, MARGEN_CONSENSO_GOLD=40)
    txt = texto_umbrales_consenso(s)
    assert "BTCUSD 70/45" in txt and "GOLD 60/40" in txt
    assert "US100Cash 70/45" in txt and "EURUSD 70/45" in txt
    assert txt == s.texto_umbrales_consenso()


def test_settings_por_defecto_sin_cargar_nada():
    """Settings() a secas (lo que usan panel y pruebas) no se cae ni inventa umbrales."""
    s = Settings()
    assert (s.umbral_consenso("GOLD"), s.margen_consenso("GOLD")) == (70, 45)
    assert s.min_confianza_de("GOLD") == 70


# ------------------------------------------------------------------ consenso
def R(t=1, ext=0.5):
    return Radar(precio=100.0, atr=2.0, tend_h1=t, tend_h4=t, tend_d1=t, ext_atr=ext)


def G(e=1, rup=1, exp=True):
    return Graficos(110, 90, rup, 105, 95, exp, e, 95, 105)


def votos_de(favor: int, contra: int = 0):
    """Votos a medida: `favor` puntos a COMPRA y `contra` a VENTA. Así la prueba mide el umbral, no los pesos."""
    return [consenso.Voto("Radar", 1, favor, "alcista (prueba)"),
            consenso.Voto("Gráficos", -1, contra, "bajista (prueba)"),
            consenso.Voto("Noticias", 0, 100 - favor - contra, "sin sesgo (prueba)")]


def votos_60_a_0():
    """60 a favor y 0 en contra: por debajo del 70 global, justo en el 60 de Oro."""
    return votos_de(60)


def test_puntuar_con_60_a_favor_pasa_en_oro_y_no_en_bitcoin(cargar):
    s = cargar(MODO="demo", UMBRAL_CONSENSO_GOLD=60, MARGEN_CONSENSO_GOLD=40)
    vs = votos_60_a_0()
    oro = consenso.puntuar(vs, s.umbral_consenso("GOLD"), s.margen_consenso("GOLD"))
    btc = consenso.puntuar(vs, s.umbral_consenso("BTCUSD"), s.margen_consenso("BTCUSD"))
    assert oro == (1, 60, 0)        # lado COMPRA
    assert btc == (0, 60, 0)        # Bitcoin sigue sin consenso, exactamente como antes
    assert consenso.puntuar(vs) == (0, 60, 0)        # sin argumentos, los globales de siempre


def test_proponer_con_60_a_favor_compra_en_oro_y_espera_en_bitcoin(cargar):
    s = cargar(MODO="demo", UMBRAL_CONSENSO_GOLD=60, MARGEN_CONSENSO_GOLD=40)
    vs = votos_60_a_0()
    oro = consenso.proponer(R(1), G(1, 0, False), vs, None, sym="GOLD",
                            umbral=s.umbral_consenso("GOLD"), margen=s.margen_consenso("GOLD"))
    btc = consenso.proponer(R(1), G(1, 0, False), vs, None, sym="BTCUSD",
                            umbral=s.umbral_consenso("BTCUSD"), margen=s.margen_consenso("BTCUSD"))
    assert oro.accion == "COMPRA" and oro.confianza == 60
    assert btc.accion == "ESPERAR"


def test_el_mensaje_de_consenso_insuficiente_dice_el_umbral_del_instrumento():
    vs = votos_60_a_0()
    p = consenso.proponer(R(1), G(1, 0, False), vs, None, sym="GOLD", umbral=70, margen=45)
    assert "necesita ≥ 70 y margen ≥ 45" in p.motivos[0] and "faltan 10" in p.motivos[0]
    p60 = consenso.proponer(R(1), G(1, 0, False), vs, None, sym="EURUSD", umbral=65, margen=40)
    assert "necesita ≥ 65 y margen ≥ 40" in p60.motivos[0] and "faltan 5" in p60.motivos[0]


def test_sin_argumentos_el_consenso_se_comporta_igual_que_siempre():
    """Compatibilidad: puntuar/proponer sin umbral ni margen = 70/45 de toda la vida."""
    vs = consenso.votos(R(1), G(1, 1), None, None, None)
    assert consenso.puntuar(vs) == consenso.puntuar(vs, consenso.UMBRAL, consenso.MARGEN)
    assert consenso.proponer(R(1), G(1, 1), vs, 5.0).accion == "COMPRA"


# ------------------------------------------------------------------ riesgo
def ctx(confianza):
    return Contexto(modo="demo", cuenta_demo=True, pausado=False, confianza=confianza, spread_usd=1.0,
                    posiciones_propias=0, ops_hoy=0, pnl_hoy=0.0, balance_inicio_dia=10000.0)


def test_riesgo_acepta_confianza_60_en_oro_y_la_rechaza_en_bitcoin(cargar):
    """El bug que esto evita: el consenso propone con 60 en GOLD y el filtro duro lo tumba «60 < 70»."""
    s = cargar(MODO="demo", UMBRAL_CONSENSO_GOLD=60, MARGEN_CONSENSO_GOLD=40)
    ok_oro, _ = puede_operar(ctx(60), limites(s, 1.0, "GOLD"))
    ok_btc, mot_btc = puede_operar(ctx(60), limites(s, 80.0, "BTCUSD"))
    assert ok_oro
    assert not ok_btc and mot_btc == "confianza 60 < 70"


def test_sin_simbolo_el_limite_es_el_global(cargar):
    s = cargar(MODO="demo", UMBRAL_CONSENSO_GOLD=60)
    assert limites(s, 1.0).min_confianza == 70
    assert limites(s, 1.0, "GOLD").min_confianza == 60
    assert limites(s, 1.0, "US100Cash").min_confianza == 70


def test_en_real_el_filtro_de_riesgo_sigue_pidiendo_70(cargar):
    s = cargar(MODO="real", UMBRAL_CONSENSO_GOLD=60)
    assert limites(s, 1.0, "GOLD").min_confianza == 70


def test_runner_sabe_leer_settings_viejos():
    """runner.umbral_consenso/limites trabajan con objetos sin los ayudantes nuevos (pruebas, backtest)."""
    viejo = SimpleNamespace(min_confianza=70, max_spread_usd=80.0, max_posiciones=1, max_ops_dia=3,
                            stop_diario_pct=0.75, modo="demo", simbolos=["BTCUSD"])
    assert umbral_consenso(viejo, "GOLD") == 70 and margen_consenso(viejo, "GOLD") == 45
    assert limites(viejo, 1.0, "GOLD").min_confianza == 70
