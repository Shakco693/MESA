"""Familia LH — H4–M1 Liquidity Hunter. Las 7 fases, una a una, con velas construidas a mano.

Lo que estas pruebas garantizan es sobre todo lo que la estrategia NO debe hacer: no entrar sin barrido, no
entrar si el barrido no se recuperó, no entrar en el primer retroceso y no perseguir una confirmación vieja.
Es donde fracasó el CONSENSO el 7-dic-2026 (3 de 10 entradas en el suelo del movimiento) y es la razón de
ser de esta familia.
"""
import pandas as pd
import pytest

from mesa import estrategia_lh as lh

P = lh.ParamsLH()


def h4(velas):
    """velas = [(open, high, low, close)]; índice H4 a partir de las 00:00."""
    i = pd.date_range("2026-12-01", periods=len(velas), freq="4h")
    return pd.DataFrame(velas, columns=["open", "high", "low", "close"], index=i)


def m1(velas, inicio="2026-12-01 00:00"):
    i = pd.date_range(inicio, periods=len(velas), freq="min")
    return pd.DataFrame(velas, columns=["open", "high", "low", "close"], index=i)


def vela(c, rango=1.0, cuerpo=None):
    """Vela M1 sencilla centrada en `c`."""
    o = c - (cuerpo if cuerpo is not None else 0.2)
    return (o, max(o, c) + rango / 4, min(o, c) - rango / 4, c)


# ---------------------------------------------------------------- fase 1: contexto H4
def test_contexto_compra_necesita_vela_alcista_con_mecha_inferior():
    lado, nivel, mot = lh.contexto_h4(h4([(100, 101, 99, 100.5), (100, 104, 96, 103)]), P)
    assert lado == 1 and nivel == 96                      # mecha inferior 50 % del rango
    assert "mecha inferior" in mot


def test_contexto_venta_es_el_espejo():
    lado, nivel, mot = lh.contexto_h4(h4([(100, 101, 99, 100), (100, 104, 96, 97)]), P)
    assert lado == -1 and nivel == 104 and "mecha superior" in mot


def test_un_doji_no_es_contexto():
    """Vela sin cuerpo: el mercado está indeciso, no hay dirección que seguir."""
    lado, _, mot = lh.contexto_h4(h4([(100, 101, 99, 100), (100, 104, 96, 100.2)]), P)
    assert lado == 0 and "sin cuerpo" in mot


def test_sin_mecha_suficiente_no_hay_liquidez_que_barrer():
    lado, _, mot = lh.contexto_h4(h4([(100, 101, 99, 100), (100, 104, 99.5, 103.5)]), P)
    assert lado == 0 and "sin mecha suficiente" in mot


# ---------------------------------------------------------------- fases 2 y 3: barrido
P0 = lh.ParamsLH(rango_velas=0)      # sin rango previo, para probar el barrido aislado


def test_el_barrido_tiene_que_recuperarse():
    """Romper el nivel no basta: si el precio se queda fuera fue ruptura, no manipulación."""
    rompe_y_sigue = m1([vela(100), vela(99), vela(97), vela(95), vela(93), vela(92)])
    assert lh.barrido(rompe_y_sigue, 1, 98.0, P0) is None

    rompe_y_vuelve = m1([vela(100), vela(99), vela(97), vela(97.5), vela(99.5), vela(100)])
    r = lh.barrido(rompe_y_vuelve, 1, 98.0, P0)
    assert r is not None
    _, ext, nivel, mot = r
    assert ext < 98.0 and nivel == 98.0 and "recuperado" in mot


def test_sin_romper_el_nivel_no_hay_barrido():
    assert lh.barrido(m1([vela(100), vela(99.5), vela(99.2), vela(100)]), 1, 98.0, P0) is None


def test_el_extremo_del_barrido_es_el_minimo_alcanzado():
    """Detrás de ese extremo irá el stop, así que tiene que ser el peor punto, no el primero."""
    v = m1([vela(100), vela(97.8), vela(96.5), vela(97.2), vela(99.0)])
    _, ext, _, _ = lh.barrido(v, 1, 98.0, P0)
    assert ext == pytest.approx(min(x[2] for x in [vela(97.8), vela(96.5), vela(97.2)]))


def test_el_barrido_no_cuenta_dentro_del_rango_inicial():
    """El rango es la fase 1: romper su extremo MIENTRAS se forma no es barrido, es el propio rango."""
    v = m1([vela(97.0), vela(96.0), vela(99.0), vela(100.0), vela(100.0)])
    assert lh.barrido(v, 1, 98.0, lh.ParamsLH(rango_velas=4)) is None
    assert lh.barrido(v, 1, 98.0, lh.ParamsLH(rango_velas=0)) is not None


def test_vale_el_minimo_del_rango_o_el_de_la_h4():
    """El encargo admite los dos niveles. Gana el que se barra antes."""
    v = m1([vela(100)] * 3 + [(99.0, 99.1, 97.4, 97.6), (97.6, 99.2, 97.5, 99.0)])
    r = lh.barrido(v, 1, [98.0, 95.0], lh.ParamsLH(rango_velas=3))
    assert r is not None and r[2] == 98.0            # el de 95 no llegó a romperse
    assert lh.barrido(v, 1, [95.0], lh.ParamsLH(rango_velas=3)) is None


def test_rango_inicial():
    v = m1([vela(100), vela(103), vela(97), vela(101), vela(500)])
    lo, hi = lh.rango_inicial(v, lh.ParamsLH(rango_velas=4))
    assert lo < 97 and hi < 104                      # la quinta vela queda fuera del rango


# ---------------------------------------------------------------- fase 4: desplazamiento
def test_romper_por_un_tick_no_es_desplazamiento():
    """Pide tamaño: sin ≥1 ATR de recorrido, no es un cambio de control."""
    plano = [vela(100, rango=0.2) for _ in range(30)]
    v = m1(plano + [vela(100.05, rango=0.2)])
    assert lh.desplazamiento(v, 20, 1, lh.ParamsLH(desplaza_atr=1.0, atr_n=14)) is None


def test_un_desplazamiento_de_verdad_si_cuenta():
    sube = [vela(100, rango=0.5) for _ in range(25)] + [vela(100 + i * 0.8, rango=0.5) for i in range(1, 8)]
    d = lh.desplazamiento(m1(sube), 20, 1, lh.ParamsLH(desplaza_atr=1.0, atr_n=14, estructura_n=12))
    assert d is not None and "BOS alcista" in d[2]


# ---------------------------------------------------------------- fases 5 y 6: los dos retrocesos
def test_el_primer_retroceso_no_se_opera():
    """El corazón de la estrategia. Un solo retroceso no demuestra que los compradores manden."""
    base, techo = 100.0, 110.0
    uno = [vela(110), vela(106), vela(104), vela(108), vela(111), vela(112)]     # un retroceso y sigue
    assert lh.retrocesos(m1(uno), 0, 1, base, techo, P) is None


def test_el_segundo_retroceso_si_da_entrada():
    base, techo = 100.0, 110.0
    dos = [vela(110), vela(105), vela(109), vela(111),      # primer retroceso y recuperación
           vela(105), vela(109.5), vela(111.5)]             # segundo retroceso y confirmación
    r = lh.retrocesos(m1(dos), 0, 1, base, techo, P)
    assert r is not None and "segundo retroceso" in r[1]


def test_si_se_pierde_la_estructura_no_hay_operacion():
    base, techo = 100.0, 110.0
    rompe = [vela(110), vela(105), vela(109), vela(104), vela(99)]
    assert lh.retrocesos(m1(rompe), 0, 1, base, techo, P) is None


def test_un_retroceso_demasiado_profundo_invalida():
    base, techo = 100.0, 110.0
    hondo = [vela(110), vela(101), vela(102)]               # 90 % del tramo devuelto
    assert lh.retrocesos(m1(hondo), 0, 1, base, techo, P) is None


def test_el_desplazamiento_tiene_que_llegar_pronto():
    """Sin tope, la búsqueda recorría las 4 h y SIEMPRE encontraba algo: el 100 % de los barridos daban BOS
    en la primera medición sobre velas reales. Si tarda, ya no es consecuencia del barrido."""
    tarde = ([vela(100, rango=0.5) for _ in range(60)] + [vela(100 + i * 0.8, rango=0.5) for i in range(1, 8)])
    p_corto = lh.ParamsLH(desplaza_atr=1.0, atr_n=14, estructura_n=12, desplaza_max=10)
    p_largo = lh.ParamsLH(desplaza_atr=1.0, atr_n=14, estructura_n=12, desplaza_max=90)
    assert lh.desplazamiento(m1(tarde), 20, 1, p_corto) is None
    assert lh.desplazamiento(m1(tarde), 20, 1, p_largo) is not None


def test_no_se_entra_con_el_stop_pegado_a_la_entrada():
    """Seguridad: con entrada ≈ stop, 1 R vale casi nada y el lote que sale del sizing es enorme.
    Ocurrió en velas reales (EURUSD 16-nov: entrada 1,1006 y stop 1,1006)."""
    c = h4([(100, 101, 99, 100), (100, 104, 96, 103)])
    v = m1([vela(99, rango=0.6) for _ in range(20)] +
           [(97.5, 97.8, 95.5, 95.8), (95.8, 96.2, 95.6, 95.9), (95.9, 96.8, 95.8, 96.6)] +
           [vela(96.6 + i * 0.4, rango=0.6) for i in range(1, 6)] +
           [(98.6, 98.7, 95.9, 96.0), (96.0, 98.8, 95.95, 98.7)], inicio="2026-12-01 04:00")
    s, mot = lh.evaluar(c, v, lh.ParamsLH(desplaza_atr=0.6, rango_velas=20, sl_min_atr=5.0))
    assert s is None and ("pegada al stop" in mot or mot.startswith("fase"))


# ---------------------------------------------------------------- stop y objetivo
def test_el_stop_va_detras_de_la_mecha_del_barrido():
    """No a N ATR de la entrada: detrás de la estructura que originó el movimiento."""
    s = lh.SenalLH(1, pd.Timestamp("2026-12-01"), 98.0, 96.5, pd.Timestamp("2026-12-01 01:00"),
                   100.0, 96.5 - 0.15 * 2.0, 2.0, "", [])
    assert s.stop < s.extremo_barrido < s.entrada


def test_el_objetivo_esta_cerca_no_lejos():
    """0,5-1R, como pide la especificación. Con 2R el consenso no tocó el objetivo ni una vez en 10."""
    assert lh.objetivo(100.0, 98.0, 1, lh.ParamsLH(tp_r=1.0)) == 102.0
    assert lh.objetivo(100.0, 98.0, 1, lh.ParamsLH(tp_r=0.5)) == 101.0
    assert lh.objetivo(100.0, 102.0, -1, lh.ParamsLH(tp_r=1.0)) == 98.0


# ---------------------------------------------------------------- detector completo
def _escenario_compra():
    """Las 7 fases encadenadas: barrido del mínimo H4, recuperación, desplazamiento, PRIMER retroceso
    (que no se opera), recuperación, SEGUNDO retroceso y vela de confirmación."""
    contexto = h4([(100, 101, 99, 100), (100, 104, 96, 103)])        # mínimo 96 = la liquidez a barrer
    v = ([vela(99, rango=0.6) for _ in range(20)] +                   # 1 rango inicial
         [(97.5, 97.8, 95.5, 95.8), (95.8, 96.2, 95.2, 95.9),         # 2 barrido por debajo de 96
          (95.9, 96.8, 95.8, 96.6), (96.6, 97.4, 96.4, 97.2)] +       # 3 recuperación del nivel
         [vela(97.2 + i * 0.5, rango=0.6) for i in range(1, 5)] +     # 4 desplazamiento alcista (BOS)
         [(99.2, 99.3, 97.8, 98.9),                                   # 5 primer retroceso  (41 % del tramo)
          (98.9, 99.5, 98.7, 99.4),                                   #   recuperación: aquí NO se entra
          (99.4, 99.5, 97.9, 98.8),                                   # 6 segundo retroceso (38 %)
          (98.8, 99.6, 98.6, 99.5)])                                  # 7 confirmación: entrada
    return contexto, m1(v, inicio="2026-12-01 04:00")


def test_el_detector_encadena_las_siete_fases():
    c, v = _escenario_compra()
    s, mot = lh.evaluar(c, v, lh.ParamsLH(desplaza_atr=0.8, rango_velas=20))
    assert s is not None, f"el escenario completo debería dar señal y dio: {mot}"
    assert s.lado == 1
    assert s.nivel == 96.0                                  # el mínimo H4 que se barrió
    assert s.extremo_barrido < 96.0                         # la mecha fue más abajo
    assert s.stop < s.extremo_barrido < s.entrada           # el stop queda detrás de esa mecha
    assert [f[0] for f in s.fases] == ["1", "2", "4", "5"]  # las cuatro trazas, en orden
    assert "segundo retroceso" in s.motivo


def test_el_escenario_sin_el_segundo_retroceso_no_entra():
    """Mismo caso, cortando antes del segundo retroceso: la estrategia espera, no entra."""
    c, v = _escenario_compra()
    s, mot = lh.evaluar(c, v.iloc[:-2], lh.ParamsLH(desplaza_atr=0.8, rango_velas=20))
    assert s is None and "SEGUNDO retroceso" in mot


def test_sin_contexto_h4_el_detector_para_en_la_fase_1():
    plano = h4([(100, 101, 99, 100), (100, 100.5, 99.5, 100.1)])
    s, mot = lh.evaluar(plano, m1([vela(100) for _ in range(40)]), P)
    assert s is None and mot.startswith("fase 1")


def test_la_misma_vela_h4_no_se_opera_dos_veces():
    c, v = _escenario_compra()
    _, mot = lh.evaluar(c, v, P, usadas={str(c.index[-1])})
    assert "ya se operó" in mot


def test_sin_velas_m1_suficientes_no_decide():
    c = h4([(100, 101, 99, 100), (100, 104, 96, 103)])
    s, mot = lh.evaluar(c, m1([vela(99)] * 3, inicio="2026-12-01 04:00"), P)
    assert s is None and "fase 2" in mot


# ---------------------------------------------------------------- despliegue
def test_la_familia_opera_en_demo_con_su_aviso():
    """Política del usuario desde el 8-dic-2026: nada en SOMBRA, todo se prueba en demo. Pero el despliegue
    tiene que dejar escrito que la medición es preliminar (61 señales, un solo régimen, todo in-sample)."""
    d = lh.despliegue()
    assert d["estado"] == "EXPERIMENTAL" and d["estado"] in lh.ESTADOS_OPERA
    assert d["riesgo_pct"] == 0.10
    assert "preliminar" in d["nota"] and "PROTOCOLO" in d["nota"]


def test_los_parametros_del_despliegue_se_leen():
    p = lh.params_desplegados()
    assert p.tp_r == 1.0 and p.retro_min_pct == 0.2 and p.una_por_vela_h4 is True


def test_un_despliegue_roto_no_tumba_nada(monkeypatch, tmp_path):
    malo = tmp_path / "roto.json"
    malo.write_text("{ esto no es json", encoding="utf-8")
    monkeypatch.setattr(lh, "DESPLIEGUE", malo)
    assert lh.despliegue()["estado"] == "SOMBRA"
    assert lh.params_desplegados() == lh.ParamsLH()
