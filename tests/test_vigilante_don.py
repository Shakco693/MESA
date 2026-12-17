"""El vigilante tiene que avisar justo cuando hay que avisar, y callarse el resto del tiempo.

Es una rama que solo corre cuando algo va mal, que es exactamente la clase de código que en este
proyecto ha fallado cuatro veces sin que ninguna prueba se enterara (patrón nº5 de PUNTOS-EN-COMUN).
Así que estas pruebas EJECUTAN las funciones del vigilante con un MT5 falso, no leen su fuente.

Los dos fallos que se vigilan aquí son silenciosos, y por eso son los peligrosos:

  * que `hay_ruptura` le pase las velas ya evaluadas a `don.evaluar`. El servicio sí se las pasa
    —necesita no repetir— pero el vigilante no: si lo hiciera, en cuanto la Mesa mirase una ruptura
    y no la abriera, `evaluar` devolvería «ya se evaluó» y el vigilante se callaría. Se callaría
    JUSTO en el caso que existe para vigilar;
  * que avise de la ruptura que ya estaba cerrada al arrancar. Eso convierte cada arranque en una
    falsa alarma, y una alarma que salta siempre deja de leerse.
"""
import datetime as dt
import importlib.util
import pathlib
import re
import sys

import numpy as np
import pandas as pd
import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def _cargar():
    """`scripts/` no es un paquete, así que el módulo se carga por ruta."""
    spec = importlib.util.spec_from_file_location("vigilante_don", RAIZ / "scripts" / "vigilante_don.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vig = _cargar()


# ------------------------------------------------------------------ MT5 de mentira
def _velas(n, cierre_final=None, techo=100.0):
    """Velas H1 planas bajo `techo`, con el último cierre a elección. Plano a propósito: así la
    única variable es si el último cierre rompe o no."""
    idx = pd.date_range("2026-01-01", periods=n, freq="h")
    c = np.full(n, techo - 10.0)
    h = c + 1.0
    if cierre_final is not None:
        c = c.copy()
        c[-1] = cierre_final
        h = np.maximum(h, c)
    return pd.DataFrame({"open": c, "high": h, "low": c - 1.0, "close": c,
                         "tick_volume": np.ones(n)}, index=idx)


class _MT5Falso:
    def __init__(self, h1, posiciones=()):
        self._h1, self.posiciones = h1, list(posiciones)
        self.usadas_recibidas = "no se llamó"

    def para(self, sym):
        return self

    def velas(self, tf, n, incluir_actual=False):
        return self._h1 if tf == "H1" else self._h1.resample("1D").last().dropna()

    def posiciones_propias_todas(self):
        return self.posiciones


@pytest.fixture
def espia_evaluar(monkeypatch):
    """Captura el argumento `usadas` con el que el vigilante llama a `don.evaluar`."""
    visto = {}
    real = vig.don.evaluar

    def espia(h1, p, usadas=None, d1=None):
        visto["usadas"] = usadas
        return real(h1, p, usadas, d1)

    monkeypatch.setattr(vig.don, "evaluar", espia)
    return visto


# ------------------------------------------------------------------ hay_ruptura
def test_no_le_pasa_las_velas_ya_evaluadas(espia_evaluar):
    """El fallo silencioso nº1. Si esto se rompe, el vigilante enmudece justo cuando hace falta."""
    mt = _MT5Falso(_velas(1500))
    vig.hay_ruptura(mt, "US100Cash")
    assert espia_evaluar["usadas"] is None, (
        "el vigilante le pasó las velas usadas a don.evaluar: se callará en cuanto la Mesa haya "
        "mirado la ruptura, que es el caso que tiene que denunciar")


def test_sin_ruptura_no_avisa():
    mt = _MT5Falso(_velas(1500))
    rompe, vela, _ = vig.hay_ruptura(mt, "US100Cash")
    assert rompe is False and vela == mt._h1.index[-1]


def test_con_ruptura_avisa():
    """Cierre muy por encima del canal y de la EMA200: ruptura inequívoca."""
    mt = _MT5Falso(_velas(1500, cierre_final=500.0))
    rompe, vela, motivo = vig.hay_ruptura(mt, "US100Cash")
    assert rompe is True
    assert "ruptura" in motivo and vela == mt._h1.index[-1]


def test_devuelve_siempre_la_vela_aunque_no_rompa():
    """El bucle usa la vela para saber si ya avisó de ella. Si viniera None cuando no hay ruptura,
    cada vuelta la trataría como nueva."""
    for cierre in (None, 500.0):
        _, vela, _ = vig.hay_ruptura(_MT5Falso(_velas(1500, cierre_final=cierre)), "US100Cash")
        assert isinstance(vela, pd.Timestamp)


# ------------------------------------------------------------------ motivo_de
def test_motivo_de_transcribe_lo_que_escribio_la_mesa(tmp_path, monkeypatch):
    """La razón del rechazo se copia del CSV, no se deduce. Deducirla es cómo se inventan causas."""
    datos = tmp_path / "data"
    datos.mkdir()
    pd.DataFrame([
        {"ts_utc": "2026-12-17T16:00:20+00:00", "simbolo": "US100Cash",
         "don": "ACTIVA: COMPRA · ruptura del máximo de 150 velas",
         "motivo_ejecucion": "vetada al nacer: contra tendencia (H4/D1)"},
        {"ts_utc": "2026-12-17T16:05:00+00:00", "simbolo": "US100Cash",
         "don": "ACTIVA: la vela H1 ya se evaluó", "motivo_ejecucion": "ESPERAR"},
    ]).to_csv(datos / "decisiones.csv", index=False, encoding="utf-8")
    monkeypatch.setattr(vig, "RAIZ", tmp_path)
    out = vig.motivo_de("US100Cash", dt.datetime(2026, 12, 17, tzinfo=dt.timezone.utc))
    assert "contra tendencia" in out


def test_motivo_de_sin_senal_cuenta_que_no_la_hubo(tmp_path, monkeypatch):
    datos = tmp_path / "data"
    datos.mkdir()
    pd.DataFrame([{"ts_utc": "2026-12-17T16:00:20+00:00", "simbolo": "US100Cash",
                   "don": "ACTIVA: régimen bajista", "motivo_ejecucion": "ESPERAR"}]
                 ).to_csv(datos / "decisiones.csv", index=False, encoding="utf-8")
    monkeypatch.setattr(vig, "RAIZ", tmp_path)
    out = vig.motivo_de("US100Cash", dt.datetime(2026, 12, 17, tzinfo=dt.timezone.utc))
    assert "no llegó a proponerla" in out and "régimen bajista" in out


def test_motivo_de_no_revienta_sin_csv(tmp_path, monkeypatch):
    """Si el CSV no está o está roto, el vigilante informa igual: el aviso vale más que la causa."""
    monkeypatch.setattr(vig, "RAIZ", tmp_path)
    assert "no se pudo leer" in vig.motivo_de("US100Cash", dt.datetime(2026, 12, 17, tzinfo=dt.timezone.utc))


# ------------------------------------------------------------------ códigos de salida
def test_los_codigos_de_salida_son_distintos():
    """Un agente o el Programador de tareas deciden con esto, no leyendo el texto."""
    assert len({vig.APERTURA, vig.RUPTURA_SIN_ORDEN, vig.SIN_NADA}) == 3
    assert vig.APERTURA == 0, "una apertura es el caso bueno y tiene que salir con 0"


# ------------------------------------------------------------------ el camino del aviso
#
# Esta sección existe porque faltaba y costó un fallo. La primera versión del vigilante llamaba a
# `tg.activo()`, y `Telegram.activo` es una PROPIEDAD: habría lanzado un TypeError en el único
# instante en que ese código se ejecuta, que es cuando hay algo que avisar. Las pruebas pasaban
# porque todas corrían con `--sin-telegram`.
#
# Moraleja, ya conocida en este proyecto: una prueba que siempre desactiva el camino crítico no
# prueba el camino crítico.


class _TelegramFalso:
    def __init__(self, revienta=False):
        self.enviados, self.revienta = [], revienta

    @property
    def activo(self):
        return True

    def enviar(self, texto):
        if self.revienta:
            raise RuntimeError("la red se cayó")
        self.enviados.append(texto)
        return 1


def test_anotar_manda_el_aviso_a_telegram(tmp_path, monkeypatch):
    monkeypatch.setattr(vig, "BITACORA", tmp_path / "vigilante.log")
    tg = _TelegramFalso()
    vig.anotar("🟢 LA MESA ABRIÓ · US100Cash", tg, a_telegram=True)
    assert tg.enviados == ["🟢 LA MESA ABRIÓ · US100Cash"]


def test_anotar_no_manda_lo_que_no_es_aviso(tmp_path, monkeypatch):
    """Los renglones de rutina van a la bitácora, no al teléfono. Si no, se vuelve ruido."""
    monkeypatch.setattr(vig, "BITACORA", tmp_path / "vigilante.log")
    tg = _TelegramFalso()
    vig.anotar("vigilante en marcha", tg)
    assert tg.enviados == []


def test_si_telegram_falla_el_vigilante_sigue(tmp_path, monkeypatch):
    """Perder el aviso es malo; perder el vigilante entero por un 429 es peor."""
    monkeypatch.setattr(vig, "BITACORA", tmp_path / "vigilante.log")
    vig.anotar("🟢 algo", _TelegramFalso(revienta=True), a_telegram=True)   # no debe propagar
    assert "algo" in (tmp_path / "vigilante.log").read_text(encoding="utf-8")


def test_anotar_sin_telegram_no_revienta(tmp_path, monkeypatch):
    monkeypatch.setattr(vig, "BITACORA", tmp_path / "vigilante.log")
    vig.anotar("🟢 algo", None, a_telegram=True)
    assert "algo" in (tmp_path / "vigilante.log").read_text(encoding="utf-8")


def test_todo_queda_en_la_bitacora_con_su_hora(tmp_path, monkeypatch):
    """La bitácora es lo que se lee al día siguiente para reconstruir qué pasó y cuándo."""
    monkeypatch.setattr(vig, "BITACORA", tmp_path / "sub" / "vigilante.log")
    vig.anotar("primero")
    vig.anotar("segundo")
    lineas = (tmp_path / "sub" / "vigilante.log").read_text(encoding="utf-8").strip().splitlines()
    assert len(lineas) == 2 and lineas[0].endswith("primero")
    assert re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}  ", lineas[0]), lineas[0]


# ------------------------------------------------------------------ la carrera con la Mesa
#
# El 17-dic-2026, a las 13:00:21, este vigilante gritó «RUPTURA SIN ORDEN» en US100Cash. La Mesa
# había colocado esa orden a las 13:00:20 — un segundo antes. La espera era un `sleep(20)` fijo y no
# alcanzó para cubrir el ciclo.
#
# Es el peor fallo posible en un vigilante: la falsa alarma cayó justo sobre el único suceso bueno
# que había que celebrar, la primera operación de DON. Una alarma que salta cuando todo ha ido bien
# enseña a no creerla, y entonces ya no sirve ni cuando acierta.


class _MT5Tardon:
    """La posición aparece a la N-ésima consulta, no a la primera."""

    def __init__(self, aparece_en, sym="US100Cash"):
        self.aparece_en, self.sym, self.consultas = aparece_en, sym, 0

    def posiciones_propias_todas(self):
        self.consultas += 1
        if self.consultas >= self.aparece_en:
            p = type("P", (), {"ticket": 1, "symbol": self.sym, "type": 0, "volume": 0.4,
                               "price_open": 27315.57, "sl": 27135.78, "tp": 28757.30,
                               "comment": "mesa_don"})()
            return [p]
        return []


def test_espera_a_que_la_mesa_coloque_la_orden(monkeypatch):
    """Si la orden llega con retraso, el vigilante la ve y NO denuncia."""
    monkeypatch.setattr(vig.time, "sleep", lambda s: None)
    mt = _MT5Tardon(aparece_en=4)
    assert vig.espera_a_la_mesa(mt, "US100Cash", segundos=120) is True


def test_si_la_orden_no_llega_acaba_denunciando(monkeypatch):
    """Pero la paciencia tiene límite: si no aparece, hay que avisar igual."""
    monkeypatch.setattr(vig.time, "sleep", lambda s: None)
    reloj = iter([0.0] + [i * 10.0 for i in range(1, 60)])
    monkeypatch.setattr(vig.time, "monotonic", lambda: next(reloj))
    assert vig.espera_a_la_mesa(_MT5Tardon(aparece_en=10**9), "US100Cash", segundos=120) is False


def test_no_espera_si_la_posicion_ya_esta(monkeypatch):
    """Sin dormir ni una vez: el aviso bueno no se retrasa."""
    dormido = []
    monkeypatch.setattr(vig.time, "sleep", lambda s: dormido.append(s))
    assert vig.espera_a_la_mesa(_MT5Tardon(aparece_en=1), "US100Cash", segundos=120) is True
    assert dormido == []


def test_una_posicion_de_otro_instrumento_no_vale(monkeypatch):
    """Que la Mesa abriera GOLD no justifica callarse una ruptura de US100Cash."""
    monkeypatch.setattr(vig.time, "sleep", lambda s: None)
    reloj = iter([0.0] + [i * 10.0 for i in range(1, 60)])
    monkeypatch.setattr(vig.time, "monotonic", lambda: next(reloj))
    assert vig.espera_a_la_mesa(_MT5Tardon(aparece_en=1, sym="GOLD"), "US100Cash", 120) is False


def test_reportar_aperturas_avisa_una_sola_vez(tmp_path, monkeypatch):
    """La apertura se cuenta al verla y nunca más: si no, cada vuelta repetiría la misma alarma."""
    monkeypatch.setattr(vig, "BITACORA", tmp_path / "vigilante.log")
    mt, vistos, tg = _MT5Tardon(aparece_en=1), set(), _TelegramFalso()
    assert len(vig.reportar_aperturas(mt, vistos, tg)) == 1
    assert vig.reportar_aperturas(mt, vistos, tg) == []
    assert len(tg.enviados) == 1 and "LA MESA ABRIÓ" in tg.enviados[0]


def test_el_aviso_de_apertura_lleva_los_datos_de_la_orden(tmp_path, monkeypatch):
    monkeypatch.setattr(vig, "BITACORA", tmp_path / "vigilante.log")
    tg = _TelegramFalso()
    vig.reportar_aperturas(_MT5Tardon(aparece_en=1), set(), tg)
    t = tg.enviados[0]
    for trozo in ("US100Cash", "COMPRA", "0.4", "27,315.57", "27,135.78", "ticket 1", "mesa_don"):
        assert trozo in t, f"falta {trozo!r} en el aviso: {t}"
