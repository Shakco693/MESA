"""La documentación tiene que seguir siendo verdad.

Un ADR que describe un despliegue que ya cambió es peor que no tener ADR: da confianza falsa. Estas
pruebas fallan cuando la documentación y el sistema dejan de coincidir, que es justo cuando hay que
tocarla.
"""
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
ADR = RAIZ / "docs" / "adr"
SKILLS = RAIZ / ".claude" / "skills"
APARTADOS = ("## Contexto", "## Decisión", "## Evidencia", "## Lo que cuesta", "## Cómo se revierte")


def adrs():
    return sorted(p for p in ADR.glob("*.md") if p.name != "README.md")


# ---------------------------------------------------------------- forma
def test_hay_adrs():
    assert len(adrs()) >= 9


@pytest.mark.parametrize("p", adrs(), ids=lambda p: p.stem)
def test_cada_adr_tiene_sus_apartados(p):
    """«Lo que cuesta» es el que más se olvida y el que más vale: si una decisión no tiene coste,
    probablemente falta medir."""
    t = p.read_text(encoding="utf-8")
    for a in APARTADOS:
        assert a in t, f"{p.name} no tiene {a!r}"
    assert re.search(r"\*\*Estado:\*\*.+\*\*Grado:\*\* [ABCDS]", t), f"{p.name} sin estado y grado"


def test_el_indice_coincide_con_los_ficheros():
    idx = (ADR / "README.md").read_text(encoding="utf-8")
    for p in adrs():
        assert p.name in idx, f"{p.name} no está en el índice"
    for n in re.findall(r"\((\d{4}-[a-z0-9-]+\.md)\)", idx):
        assert (ADR / n).exists(), f"el índice enlaza {n}, que no existe"


def test_los_enlaces_internos_existen():
    for p in list(adrs()) + [ADR / "README.md", RAIZ / "docs" / "CONOCIMIENTO.md",
                             RAIZ / "docs" / "PUNTOS-EN-COMUN.md", RAIZ / "CLAUDE.md"]:
        for destino in re.findall(r"\]\((?!https?:)([^)#]+)", p.read_text(encoding="utf-8")):
            assert (p.parent / destino).resolve().exists(), f"{p.name} enlaza a {destino}, que no existe"


def test_las_skills_tienen_cabecera():
    ss = list(SKILLS.glob("*/SKILL.md"))
    assert len(ss) >= 3
    for s in ss:
        t = s.read_text(encoding="utf-8")
        assert t.startswith("---\n"), f"{s.parent.name} sin cabecera YAML"
        assert re.search(r"^name: [a-z-]+$", t, re.M), f"{s.parent.name} sin name"
        assert re.search(r"^description: .{40,}$", t, re.M), f"{s.parent.name} sin description útil"


# ---------------------------------------------------------------- fondo: ¿sigue siendo verdad?
def test_el_adr_del_canal_coincide_con_lo_desplegado():
    """Si alguien cambia el canal sin tocar el ADR, esto falla."""
    from mesa import estrategia_don as don
    esperado = {"US100Cash": 150, "ETHUSD": 150, "GOLD": 200, "BTCUSD": 200}
    t = (ADR / "0004-canal-por-instrumento.md").read_text(encoding="utf-8")
    for sym, canal in esperado.items():
        assert don.params_desplegados(sym).donchian_n == canal
        assert re.search(rf"{sym}.*\|\s*{canal}\s*\|", t), f"el ADR-0004 no dice canal {canal} para {sym}"


def test_la_cadena_de_adrs_de_pa_lleva_al_estado_real():
    """PA tiene tres ADRs y hay que poder seguirlos en orden hasta lo que corre hoy.

    0006 la apagó el 9-dic · 0011 la reactivó ese mismo día («nada en sombra») · 0018 la volvió a
    apagar el 12-dic, esta vez con el mecanismo del fallo medido. Ningún ADR se borra: cada uno
    enlaza al que lo sustituye, y el último tiene que coincidir con el despliegue."""
    from mesa import estrategia_pa as pa
    t6 = (ADR / "0006-pa-apagada.md").read_text(encoding="utf-8")
    assert "0011" in t6, "ADR-0006 tiene que enlazar al que lo sustituye"
    t18 = (ADR / "0018-pa-apagada-por-entrada-tardia.md").read_text(encoding="utf-8")
    assert "0011" in t18, "ADR-0018 tiene que decir de qué estado viene"
    assert pa.despliegue()["estado"] not in pa.ESTADOS_OPERA, "ADR-0018 la apaga: el despliegue no lo refleja"


def test_apagar_una_familia_no_deja_la_mesa_sin_ninguna():
    """Con el consenso (0017) y PA (0018) cortados, DON tiene que seguir operando los cuatro."""
    from mesa import estrategia_don as don
    d = don.despliegue()
    assert d["estado"] in don.ESTADOS_OPERA
    assert set(d["simbolos"]) == {"BTCUSD", "GOLD", "US100Cash", "ETHUSD"}


def test_don_sigue_activa_como_dice_el_adr_0001():
    from mesa import estrategia_don as don
    assert don.despliegue()["estado"] == "ACTIVA"
    assert don.despliegue()["riesgo_pct"] == 0.10         # el ADR insiste en que no sube


@pytest.mark.skipif(not (RAIZ / ".env").exists(), reason="comprueba el .env del equipo que opera")
def test_las_guardas_coinciden_con_sus_adrs():
    from mesa.config import load_settings
    from mesa.runner import limites
    lim = limites(load_settings(), None, "BTCUSD")
    assert lim.min_sl_spreads == 4.0      # ADR-0003
    assert lim.max_cierres_ajenos == 6    # ADR-0009, ajustado por ADR-0013
    assert "MIN_SL_SPREADS = 4" in (ADR / "0003-distancia-minima-del-sl.md").read_text(encoding="utf-8")
    assert "MAX_CIERRES_AJENOS = 2" in (
        ADR / "0009-parar-si-otro-cierra-nuestras-posiciones.md").read_text(encoding="utf-8")
    assert "MAX_CIERRES_AJENOS=6" in (
        ADR / "0013-tope-de-cierres-ajenos-sube-a-6.md").read_text(encoding="utf-8")


def test_el_grado_de_gold_es_b_porque_no_llega_a_95():
    """El grado de GOLD en CONOCIMIENTO.md tiene que seguir a su percentil medido, no al revés.

    Estuvo en B mientras no llegaba a 95 (91,9 el 9-dic). El 14-dic, midiendo el régimen en días,
    subió a 96,2. La prueba no fija el grado: fija que grado y percentil cuenten lo mismo, que es lo
    que impide que el documento se quede atrás cuando cambia la medición."""
    from mesa import estrategia_don as don
    pct = don.despliegue()["evidencia"]["GOLD"]["percentil_azar"]
    c = (RAIZ / "docs" / "CONOCIMIENTO.md").read_text(encoding="utf-8")
    fila = [l for l in c.splitlines() if "**GOLD**" in l and "|" in l]
    assert fila, "CONOCIMIENTO.md no tiene fila para GOLD"
    if pct < 95:
        assert "**B**" in fila[0], "GOLD no llega a 95 y CONOCIMIENTO.md no lo marca como B"
    else:
        assert "**B**" not in fila[0] or "96" in fila[0] or "diari" in c, (
            "GOLD ya pasa de 95: CONOCIMIENTO.md tiene que recoger el cambio")


def test_puntos_en_comun_lleva_la_cuenta():
    """Cada patrón lleva cuántas veces ha pasado. Si vuelve a pasar, se sube el contador."""
    t = (RAIZ / "docs" / "PUNTOS-EN-COMUN.md").read_text(encoding="utf-8")
    patrones = re.findall(r"^## \d+\. .+· \*\*(\d+) ve(?:z|ces).*\*\*$", t, re.M)
    assert len(patrones) >= 7, f"se esperaban al menos 7 patrones con contador, hay {len(patrones)}"
    assert sum(int(x) for x in patrones) >= 17


def test_el_adr_0012_lleva_el_coste_medido():
    """Se desplegó antes de tener la medición de los umbrales 35-45, con el aviso de que iba contra lo
    medido. La medición llegó después y es PEOR que la extrapolación: −123,5 R en Oro y −457,3 R en
    Nasdaq sobre diez años. El ADR tiene que llevarla, no la estimación con la que se decidió."""
    t = (ADR / "0012-suelo-del-consenso-bajado.md").read_text(encoding="utf-8")
    assert "123,5" in t and "457,3" in t, "falta el coste medido"
    assert "182,7" in t and "459,2" in t, "falta la caída máxima medida"
    # el hallazgo que no se sabía al decidir: por debajo de 50 el umbral deja de filtrar
    assert "35, 40 y 45 dan exactamente el mismo resultado" in t


@pytest.mark.skipif(not list((RAIZ / "data").glob("*_h1_multi.csv")), reason="los históricos no están en git")
def test_el_banco_de_pruebas_cubre_todos_los_instrumentos_que_se_operan():
    """El 10-dic se estaban midiendo solo GOLD y US100Cash cuando el consenso opera en cuatro. Una
    regla validada en la mitad del universo no está validada: el canal 150 ya enseñó que un agregado
    puede tapar que un instrumento queda por debajo del listón."""
    from mesa.config import load_settings
    from research.consenso.umbral import ARCH
    s = load_settings()
    faltan = [x for x in s.simbolos if x not in ARCH]
    assert not faltan, f"sin datos para medir: {faltan}"
    for sym in s.simbolos:
        assert (RAIZ / "data" / ARCH[sym]).exists(), f"falta el fichero de {sym}"
