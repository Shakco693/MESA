"""Familia DON — ruptura Donchian 200 H1, solo compras, con trailing ATR.

Es la única familia del proyecto que llega a operar con la prueba contra el azar superada: en 400 carteras
de compras aleatorias dentro del mismo régimen alcista, la ruptura de 200 velas queda en el percentil 100
tanto en Oro (22,5 años) como en Nasdaq (12,6). Con Donchian 50 el Oro salía en el 48 % —indistinguible—,
así que el 200 no es un parámetro cualquiera: es lo que separa la señal de la deriva del mercado.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from mesa import estrategia_don as don
from mesa.journal import Estado

P = don.ParamsDON()


def h1(cierres, alto=None, bajo=None):
    n = len(cierres)
    c = np.array(cierres, dtype=float)
    return pd.DataFrame({"open": c, "high": c if alto is None else np.array(alto, dtype=float),
                         "low": c if bajo is None else np.array(bajo, dtype=float), "close": c},
                        index=pd.date_range("2026-01-01", periods=n, freq="h"))


def serie_alcista(n=500, base=100.0, pend=0.1, ruido=0.0):
    """Tendencia alcista limpia: el cierre queda por encima de la EMA200."""
    x = base + pend * np.arange(n)
    if ruido:
        x = x + np.sin(np.arange(n) / 7.0) * ruido
    return list(x)


# ---------------------------------------------------------------- detector
def test_no_hay_senal_sin_ruptura():
    c = serie_alcista(500)
    c[-1] = c[-2] - 1                                        # última vela sin romper nada
    s, mot = don.evaluar(h1(c), P)
    assert s is None and "sin ruptura" in mot


def test_no_se_compra_por_debajo_de_la_ema():
    """El filtro de régimen es la mitad de la estrategia: sin él la ruptura no bate al azar."""
    c = list(np.linspace(200.0, 100.0, 500))                 # cae todo el tramo
    s, mot = don.evaluar(h1(c), P)
    assert s is None and "régimen bajista" in mot


def test_el_regimen_se_mira_antes_que_la_ruptura():
    """Orden deliberado: en un mercado bajista no se evalúan rupturas, se descarta y punto."""
    import inspect
    f = inspect.getsource(don.evaluar)
    assert f.index("régimen bajista") < f.index("sin ruptura")


def test_la_ruptura_con_regimen_alcista_da_senal():
    c = serie_alcista(500)
    c[-1] = max(c[-(P.donchian_n + 1):-1]) + 2
    s, mot = don.evaluar(h1(c), P)
    assert s is not None
    assert s.lado == 1                                        # solo compras
    assert s.stop < s.entrada < s.tp
    assert f"máximo de {P.donchian_n} velas" in s.motivo


def test_el_maximo_no_incluye_la_vela_que_rompe():
    """Si se incluyera, nunca podría romperse a sí misma."""
    c = serie_alcista(500)
    c[-1] = max(c[-(P.donchian_n + 1):-1]) + 2
    s, _ = don.evaluar(h1(c), P)
    assert s.maximo < s.entrada


def test_el_stop_esta_a_1_5_atr():
    c = serie_alcista(500)
    c[-1] = max(c[-(P.donchian_n + 1):-1]) + 2
    s, _ = don.evaluar(h1(c), P)
    assert s.entrada - s.stop == pytest.approx(P.sl_atr * s.atr)
    assert s.tp - s.entrada == pytest.approx(P.tp_atr * s.atr)


def test_la_misma_vela_no_se_evalua_dos_veces():
    c = serie_alcista(500)
    c[-1] = max(c[-(P.donchian_n + 1):-1]) + 2
    d = h1(c)
    s, _ = don.evaluar(d, P)
    assert s is not None
    _, mot = don.evaluar(d, P, usadas={str(d.index[-1])})
    assert "ya se evaluó" in mot


def test_sin_velas_suficientes_no_decide():
    s, mot = don.evaluar(h1(serie_alcista(100)), P)
    assert s is None and "faltan velas" in mot


def test_nunca_propone_ventas():
    """Las ventas dan PF 0,96 en Nasdaq y 1,02 en Oro: no aportan nada y se excluyen por diseño."""
    assert P.solo_compras
    for serie in (serie_alcista(500), list(np.linspace(200.0, 100.0, 500))):
        s, _ = don.evaluar(h1(serie), P)
        assert s is None or s.lado == 1


# ---------------------------------------------------------------- trailing
def test_el_trailing_sube_con_el_maximo():
    ent, a = 100.0, 2.0
    p = don.ParamsDON(sl_atr=1.5, trail_atr=6.0)
    assert don.trailing(ent, a, ent, p) == pytest.approx(97.0)            # al principio manda el SL inicial
    assert don.trailing(ent, a, 110.0, p) == pytest.approx(98.0)          # 110 − 12
    assert don.trailing(ent, a, 120.0, p) == pytest.approx(108.0)


def test_el_trailing_nunca_baja_del_stop_inicial():
    ent, a = 100.0, 2.0
    p = don.ParamsDON(sl_atr=1.5, trail_atr=6.0)
    assert don.trailing(ent, a, 100.5, p) == pytest.approx(97.0)          # no afloja el stop


def test_el_trailing_usa_el_atr_de_la_entrada():
    """Si usara el ATR actual, un repunte de volatilidad alejaría el stop de golpe y agrandaría la pérdida."""
    import inspect
    assert "atr_entrada" in inspect.signature(don.trailing).parameters
    assert "ATR es el de la ENTRADA" in don.trailing.__doc__


# ---------------------------------------------------------------- despliegue
def test_el_despliegue_pasa_a_activa_con_el_protocolo_completo():
    """Nació EXPERIMENTAL porque le faltaban walk-forward, deslizamiento y una medida honesta del riesgo.
    El 8-dic se completaron los tres. El riesgo NO sube: la promoción es de confianza en la medida,
    no de tamaño de apuesta."""
    d = don.despliegue()
    assert d["estado"] == "ACTIVA"
    assert d["estado"] in don.ESTADOS_OPERA
    assert d["riesgo_pct"] == 0.10
    assert sorted(d["simbolos"]) == ["BTCUSD", "ETHUSD", "GOLD", "US100Cash"]


def test_ethereum_es_la_validacion_cruzada_de_la_familia():
    """La MISMA regla, nunca ajustada sobre Ethereum, da PF 1,81 y percentil 100 contra 400 carteras
    aleatorias en 10 años. Es la prueba fuera de muestra más limpia que tiene la familia: datos nuevos.
    Y además es el mejor perfil de riesgo de los seis instrumentos probados."""
    ev = don.despliegue()["evidencia"]["ETHUSD"]
    assert ev["pf"] >= 1.75 and ev["t"] >= 3.0 and ev["percentil_azar"] >= 99
    assert ev["dd_r"] < ev_de("BTCUSD")["dd_r"]          # menos caída que Bitcoin
    assert ev["racha"] < ev_de("BTCUSD")["racha"]        # y rachas más cortas


def ev_de(sym):
    return don.despliegue()["evidencia"][sym]


def test_plata_y_sp500_se_quedaron_fuera():
    """Se probaron y no entran: SILVER t +1,58 con caída 58,8 R; US500 percentil 85, no bate al azar.
    Que estén documentados evita volver a probarlos a ciegas."""
    nota = don.despliegue()["nota_eth"]
    assert "SILVER" in nota and "US500" in nota and "ninguno de los dos entra" in nota


def test_el_despliegue_guarda_la_evidencia():
    """Que no se pueda desplegar nada sin dejar escrito por qué, y que la evidencia sea la del canal
    QUE SE OPERA: si el bloque describiera otro canal, el despliegue mentiría sobre sí mismo."""
    d = don.despliegue()
    ev = d["evidencia"]
    for sym in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash"):
        assert ev[sym]["canal"] == don.params_desplegados(sym).donchian_n   # la de SU canal, no otra
        assert ev[sym]["t"] >= 2.0
        assert ev[sym]["n"] >= 300
        assert ev[sym]["pf"] >= 1.25
        assert ev[sym]["percentil_azar"] >= 90          # bate a las 400 carteras aleatorias
        assert "percentil_medido" in ev[sym], "el percentil tiene que venir de una medición fechada"


def test_el_canal_150_deja_constancia_de_lo_que_cuesta():
    """Aplicado el 8-dic a petición del usuario para abrir más operaciones. Da +13 % de operaciones y
    +44 R de total, pero por instrumento GOLD baja al percentil 91 y BTCUSD al 93, cuando a canal 200
    los cuatro estaban en 98-100. El listón del proyecto es 95: el agregado de 96 % era una media que
    lo tapaba. Esta prueba existe para que ese coste no se pierda de vista."""
    c = don.despliegue()["canal_150"]
    assert c["canal_anterior"] == 200
    assert "95" in c["aviso"] and "91" in c["aviso"]
    bajos = [k for k, v in c["evidencia"].items() if v["percentil_azar"] < 95]
    assert sorted(bajos) == ["BTCUSD", "GOLD"]
    assert all(v["t"] >= 2.5 for v in c["evidencia"].values())      # la ventaja sigue siendo probable
    # y el canal 200, con el que se hizo el protocolo de confirmación, se conserva
    e200 = don.despliegue()["evidencia_canal_200"]
    assert all(e200[s]["percentil_azar"] >= 99 for s in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash"))


def test_bitcoin_entro_en_la_familia_el_8_dic():
    """Bitcoin pasó de PA a DON. PA tenía ventaja NEGATIVA medida sobre 5.221 operaciones
    (PF 0,67 · R medio −0,195 · t −12,53); con el canal 200 DON daba percentil 100 contra el azar, y
    con el 150 que se opera desde el 8-dic da 93 con t +3,32."""
    d = don.despliegue()
    assert "BTCUSD" in d["simbolos"]
    assert d["evidencia_canal_200"]["BTCUSD"]["percentil_azar"] == 100
    ev = d["evidencia"]["BTCUSD"]
    assert ev["t"] >= 3.0 and ev["pf"] >= 1.75


def test_pa_apagada_el_9_dic_tras_la_validacion():
    """Bitcoin perdía todas las operaciones y el usuario pidió validar por qué. No había fallo de
    código: PA filtra por signo(EMA50−EMA200) en H1 y solo opera a favor de esa tendencia. Con la
    EMA50 bajo la EMA200 la tendencia marcó bajista en 400 de las últimas 400 velas M15, así que PA
    solo podía vender: 20 de 20 operaciones fueron ventas mientras Bitcoin subía un 3,8 %.

    No es un error corregible, es una estrategia sin ventaja: PF 0,67 y t −12,53 sobre 5.221
    operaciones de backtest, y −182,82 USD en las 20 en vivo."""
    import json
    from mesa import estrategia_pa as pa
    crudo = json.loads(pa.DESPLIEGUE.read_text(encoding="utf-8"))   # despliegue() recorta a 4 claves
    assert "20 de 20" in crudo["corte"] and "t -12,53" in crudo["corte"]
    # Reactivada el 9-dic por la política de «nada en sombra» (otra sesión) y el usuario pidió
    # varias operaciones al día. El diagnóstico NO cambia: sigue sin ventaja. Lo que se ajustó es
    # quitarle el peor patrón, EP. Ver test_pa_sin_ep_el_patron_que_se_comia_el_resultado.
    assert crudo["patrones"] == ["RR", "BL", "IB"]


def test_pa_sin_ep_el_patron_que_se_comia_el_resultado():
    """De los cuatro patrones de PA, EP es el peor en backtest Y en vivo, y además el que más opera.

        backtest OOS_B_M5   PF 0,57 · exp −0,273 R · t −6,91 · 2,30 ops/día
        en vivo (5 días)    8 operaciones · −413,01 USD · 12 % de acierto

    Sin EP, las otras 14 operaciones en vivo suman +109,09 USD; con EP el total es −303,92. Un solo
    patrón se comía todo el resultado. Quitarlo no hace rentable a PA —los tres que quedan siguen con
    PF 0,69-0,82— pero reduce el daño a la mitad conservando ~5,25 operaciones al día."""
    import json
    from mesa import estrategia_pa as pa
    crudo = json.loads(pa.DESPLIEGUE.read_text(encoding="utf-8"))
    assert "EP" not in crudo["patrones"]
    a = crudo["ajuste_patrones"]
    assert a["quitado"] == "EP"
    assert "-413,01" in a["motivo"] and "+109,09" in a["motivo"]
    assert "NEGATIVA" in a["aviso"]                 # no se vende como una solución
    assert sum(v["ops_dia"] for v in a["se_mantienen"].values()) >= 5.0


def test_el_despliegue_conserva_la_historia_de_pa():
    """Estuvo reactivada del 6 al 9-dic por la política de «nada en sombra, todo a demo». Ese aviso
    se conserva pase lo que pase con el estado: la historia de por qué se operó algo no se borra.

    El 9-dic PA se apagó (ADR-0006) y se reactivó el mismo día (ADR-0011), así que `estado_anterior`
    va cambiando. Lo que NO puede desaparecer es el aviso de que su ventaja medida es negativa."""
    import json
    from mesa import estrategia_pa as pa
    crudo = json.loads(pa.DESPLIEGUE.read_text(encoding="utf-8"))
    assert "t -12,53" in crudo["reactivada"]["aviso"]
    assert "negativa" in crudo["reactivada"]["aviso"]
    assert "t -12,53" in crudo["corte"]                  # el diagnóstico sigue escrito
    assert crudo["estado_anterior"] in ("EXPERIMENTAL", "SOLO_ANALIZA")


def test_un_despliegue_roto_no_tumba_nada(monkeypatch, tmp_path):
    malo = tmp_path / "roto.json"
    malo.write_text("{ no es json", encoding="utf-8")
    monkeypatch.setattr(don, "DESPLIEGUE", malo)
    assert don.despliegue()["estado"] == "SOMBRA"          # ante la duda, no opera
    assert don.params_desplegados() == don.ParamsDON()


# ---------------------------------------------------------------- enganche en el ciclo
def test_el_runner_sabe_de_que_instrumentos_es():
    from mesa.runner import don_despliegue
    for sym in ("BTCUSD", "ETHUSD", "GOLD", "US100Cash"):
        assert don_despliegue(sym)["estado"] == "ACTIVA"
    for sym in ("EURUSD",):
        assert don_despliegue(sym)["estado"] == "SOMBRA"   # y SOMBRA no opera


def test_f2_no_toca_las_posiciones_de_don():
    """Cada familia gestiona lo suyo: el chandelier de F2 pisaría el trailing de DON."""
    import inspect
    from mesa import runner
    fuente = inspect.getsource(runner._gestionar_f2)
    assert "mesa_don" in fuente


def test_la_orden_lleva_su_comentario():
    """Sin comentario propio, la vigilancia no puede medir la familia por separado."""
    import inspect
    from mesa import runner
    assert '"mesa_don"' in inspect.getsource(runner.ciclo)


# ---------------------------------------------------------------- confirmación (8-dic-2026)
def conf():
    return don.despliegue()["confirmacion"]


def test_la_ventaja_sigue_viva_en_la_epoca_actual():
    """La prueba que mata estrategias: partir la historia en bloques de 3 años. Una que solo funcionaba
    «antes» se delata aquí. DON da positivo en los seis bloques, 2026 incluido."""
    wf = conf()["walk_forward"]
    assert wf["positivos"] == "6 de 6"
    assert all(v > 0 for v in wf["detalle_R_medio_cartera"].values())
    assert wf["detalle_R_medio_cartera"]["2026"] > 0


def test_se_sabe_cuanto_se_puede_perder():
    """PF 1,80 no dice eso. El bootstrap POR BLOQUES sí: conserva las rachas, que es lo que se sufre."""
    mc = conf()["montecarlo"]
    assert "bloques" in mc["metodo"]
    dd = mc["cartera_dd_r"]
    assert dd["p50"] < dd["p95"] < dd["p99"]
    assert dd["observada"] < dd["p99"]                  # lo visto no fue el peor caso posible
    assert mc["en_dinero_riesgo_0_10"]["muy_mal_anio_p99_pct"] < 10.0


def test_la_diversificacion_esta_medida_no_supuesta():
    c = conf()["cartera"]
    assert c["dd_r"] < c["suma_dd_individuales_r"] / 2   # 39,7 frente a 108,8
    assert c["t"] > 5.0 and c["n"] > 1000


def test_el_trailing_no_se_ensancha_aunque_el_R_bruto_suba():
    """trail 10 da más R que trail 6. Pero contra carteras aleatorias CON EL MISMO trailing la ventaja neta
    es plana y la caída crece: el R extra es deriva de mercado, no estrategia. Es el mismo error que costó
    118 USD el 6-dic al aflojar el filtro de persecución sin pasarlo por el azar."""
    assert don.ParamsDON().trail_atr == 6.0
    t = conf()["trailing_no_se_toca"]
    assert t["caida_media_r"]["6"] < t["caida_media_r"]["14"]
    ventajas = list(t["ventaja_sobre_azar"].values())
    assert max(ventajas) - min(ventajas) < 0.10         # plana: la diferencia cabe en el ruido


def test_el_lado_corto_quedo_cerrado():
    """El espejo exacto de DON en ventas: t +0,90 sobre 999 operaciones y casi el doble de caída que las
    compras. Documentarlo evita volver a probarlo."""
    c = conf()["lado_corto_descartado"]
    assert c["t"] < 2.0
    assert c["dd_r"] > conf()["cartera"]["dd_r"]
    assert don.ParamsDON().solo_compras


def test_h4_es_mejor_pero_no_es_una_segunda_familia():
    """La ventaja crece cuanto más lenta es la temporalidad. Pero el 91 % de las señales H4 caen dentro de
    una posición H1 ya abierta: añadirla doblaría la apuesta sobre el mismo movimiento, no la repartiría."""
    tf = conf()["temporalidad"]
    assert tf["h4"]["r_medio"] > tf["h1_desplegada"]["r_medio"] > tf["m30"]["r_medio"]
    assert tf["solapamiento_h4_con_h1_pct"] >= 85


def test_la_meseta_de_parametros_descarta_el_sobreajuste():
    """Un sobreajuste se ve como una celda buena rodeada de celdas malas."""
    s = conf()["superficie_parametros"]
    assert s["celdas_positivas"] == s["celdas_probadas"] == 25


def test_el_deslizamiento_no_la_tumba():
    d = conf()["deslizamiento"]["r_medio_cartera_por_deslizamiento_pct_atr"]
    assert d["20"] > 0                                   # 4x lo que desliza el bróker, sigue positivo
    assert d["0"] - d["20"] < 0.20


def test_activa_no_pierde_el_respaldo_del_lote_minimo():
    """Al promover DON a ACTIVA, el respaldo del lote mínimo —que solo cubría INCUBACION, EXPERIMENTAL y
    PA_ACTIVA— la habría dejado fuera: la familia con MÁS evidencia tendría MENOS margen que las que tienen
    menos. Si el lote calculado redondea a cero, DON dejaría de abrir en silencio."""
    import inspect
    from mesa import runner
    fuente = inspect.getsource(runner.ciclo)
    i = fuente.index('if vol <= 0 and dep["estado"] in')
    linea = fuente[i:fuente.index("\n", i)]
    for estado in ("ACTIVA", "INCUBACION", "EXPERIMENTAL", "PA_ACTIVA"):
        assert estado in linea, f"{estado} se quedó sin respaldo de lote mínimo"


def test_batir_al_azar_no_basta_hace_falta_ganar_dinero():
    """La prueba más cara de aprender del 8-dic. LTCUSD queda en el percentil 98 contra 300 carteras
    aleatorias y pierde 1,195 R por operación con 422 R de caída; BCHUSD, percentil 100 con R −0,006.

    No es contradicción: el percentil pregunta «¿bate a entradas al azar EN ESTE activo?», y en uno que
    cae sin parar las compras al azar pierden aún más (−1,913 R en LTCUSD). Batir una referencia peor no
    es tener ventaja — es el mismo error de research.db de BRAIN.

    Por eso el filtro de admisión exige las tres cosas a la vez, no solo el percentil."""
    u = conf()["universo"]
    assert u["filtro"]["percentil_azar_min"] >= 95
    assert u["filtro"]["r_medio_min"] >= 0.0          # el absoluto, que es el que salva de LTCUSD
    assert u["filtro"]["t_min"] >= 2.0
    trampa = u["trampa_del_percentil"]
    assert trampa["LTCUSD"]["percentil"] >= 95 and trampa["LTCUSD"]["r_medio"] < 0
    assert trampa["BCHUSD"]["percentil"] >= 95 and trampa["BCHUSD"]["r_medio"] < 0


def test_ningun_instrumento_nuevo_entra_y_consta_por_que():
    """14 candidatos con 15-24 años de historia. Solo JP225Cash pasó el filtro absoluto, y no sobrevive
    al control de falsos positivos: con 14 pruebas al 5 % se esperan 0,7 aciertos por azar."""
    u = conf()["universo"]
    assert u["probados"] == 14 and u["admitidos"] == []
    assert sorted(don.despliegue()["simbolos"]) == ["BTCUSD", "ETHUSD", "GOLD", "US100Cash"]
    jp = u["jp225_el_unico_candidato"]
    assert jp["t"] >= 2.0 and jp["percentil"] >= 95           # pasa el filtro absoluto...
    assert not jp["sobrevive_benjamini_hochberg"]             # ...pero no el de comparaciones múltiples
    assert jp["diluye_la_cartera"]["r_medio_despues"] < jp["diluye_la_cartera"]["r_medio_antes"]


def test_proteger_la_ganancia_destruye_la_estrategia():
    """«Llegan a positivo y cierran en negativo» es cierto: el mejor momento medio de una perdedora es
    +1,08 R y el 40 % de ellas alcanza +1,00 R. Pero el 100 % de las GANADORAS pasa por ahí camino de su
    +4,98 R medio, y en ese instante son indistinguibles. Las catorce variantes probadas (stop a la
    entrada y cierre parcial, a cinco y cuatro umbrales) pierden dinero.

    Esta prueba existe para que nadie vuelva a añadir «proteger en +1 R» creyendo que es dinero gratis."""
    d = conf()["devolucion"]
    assert d["mfe_medio_perdedora_r"] >= 1.0            # la observación es real
    assert d["r_medio_ganadora"] > 4.0                  # y por eso no se puede proteger
    for v in d["stop_a_entrada"].values():
        assert v < 0, "alguna variante de stop a la entrada salió positiva: revisar"
    for v in d["cierre_parcial"].values():
        assert v < 0, "algún cierre parcial salió positivo: revisar"
    # el daño decrece al alejar el umbral: el límite de la serie es no hacerlo
    be = d["stop_a_entrada"]
    assert be["0.5"] < be["1.0"] < be["1.5"] < be["2.0"] < be["3.0"] < 0


def test_el_cierre_parcial_sube_el_acierto_y_baja_la_ganancia():
    """La trampa psicológica: cerrar media posición en +1,5 R sube el acierto del 28 % al 45 % y gana
    415 R menos. Que esté escrito evita confundir «se siente mejor» con «gana más»."""
    d = conf()["devolucion"]
    assert d["acierto_sin_regla_pct"] < d["acierto_parcial_1_5_pct"]
    assert d["cierre_parcial"]["1.5"] < 0


# ---------------------------------------------------------------- canal por instrumento
def test_cada_instrumento_usa_el_canal_donde_mantiene_la_ventaja():
    """Aplicado el 8-dic. Acortar el canal a 150 da +13 % de operaciones, pero no le sienta igual a todos:
    GOLD cae al percentil 91 contra 400 carteras aleatorias y BTCUSD al 93, por debajo del listón de 95
    del proyecto. US100Cash (98) y ETHUSD (99) lo mantienen, así que acortan solo esos dos."""
    assert don.params_desplegados("US100Cash").donchian_n == 150
    assert don.params_desplegados("ETHUSD").donchian_n == 150
    assert don.params_desplegados("GOLD").donchian_n == 200
    assert don.params_desplegados("BTCUSD").donchian_n == 200


def test_el_override_solo_toca_el_canal():
    """Trailing, stop y salida por tiempo son comunes: solo el canal se midió por instrumento."""
    base = don.params_desplegados()
    for sym in ("GOLD", "BTCUSD", "US100Cash", "ETHUSD"):
        p = don.params_desplegados(sym)
        assert (p.sl_atr, p.trail_atr, p.tp_atr, p.max_velas, p.ema_regimen) == \
               (base.sl_atr, base.trail_atr, base.tp_atr, base.max_velas, base.ema_regimen)
        assert p.solo_compras


def test_un_instrumento_sin_ajuste_usa_el_global():
    assert don.params_desplegados("EURUSD").donchian_n == don.params_desplegados().donchian_n == 150


def test_la_evidencia_viene_de_una_medicion_no_de_una_herencia():
    """Ningún percentil del despliegue puede ser un número heredado: tiene que llevar su fecha.

    El 9-dic se descubrió que BTCUSD y GOLD guardaban un 100 % heredado de ejecuciones viejas;
    remedidos daban 95,8 y 91,9. Esa corrección se conserva como registro histórico.

    GOLD cambió el 14-dic: al medir su régimen en días en vez de en horas pasó de 93,0 % a 96,2 % y
    cruzó el listón por primera vez. Por eso la prueba ya NO fija el valor de GOLD —eso volvería a
    congelar un número—, sino la regla: cada percentil viene fechado y el de GOLD corresponde a la
    configuración que de verdad está desplegada."""
    d = don.despliegue()
    c = d["correccion_percentiles"]                  # el registro del 9-dic no se borra
    assert c["antes"]["GOLD"] == 100 and c["despues"]["GOLD"] < 95
    assert c["antes"]["BTCUSD"] == 100 and c["despues"]["BTCUSD"] < 100
    for sym, ev in d["evidencia"].items():
        if not isinstance(ev, dict) or "percentil_azar" not in ev:
            continue
        assert (ev.get("percentil_medido") or {}).get("fecha"), f"{sym}: percentil sin fechar"
    # GOLD usa el régimen diario, y su percentil tiene que ser el medido CON él
    assert don.params_desplegados("GOLD").regimen_dias == 200
    g = d["evidencia"]["GOLD"]
    assert g["percentil_azar"] == d["regimen_diario_en_oro"]["despues_EMA200_diaria"]["percentil_azar"]
    assert g["n"] == d["regimen_diario_en_oro"]["despues_EMA200_diaria"]["n"]


def test_el_ciclo_pide_los_params_del_instrumento():
    """Sin el símbolo, Oro y Bitcoin operarían con el canal 150 que no les corresponde."""
    import inspect
    from mesa import runner
    assert "don.params_desplegados(mt.symbol)" in inspect.getsource(runner._don_en_esceptico)


def test_la_gestion_usa_el_canal_de_cada_posicion():
    """gestionar_don recorre posiciones de VARIOS instrumentos: pedir los params una sola vez fuera del
    bucle le aplicaría a todas el canal del primero."""
    import inspect
    from mesa import runner
    f = inspect.getsource(runner.gestionar_don)
    assert 'don.params_desplegados(getattr(x, "symbol", None))' in f
    assert f.index("for tk, x in vivas.items()") < f.index("params_desplegados")
