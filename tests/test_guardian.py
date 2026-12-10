"""El guardián relanza la Mesa si se cae (10-dic-2026).

Ese día el servicio murió **dos veces sin dejar rastro**: el log corta limpio, sin excepción, y las dos
veces se descubrió solo porque alguien fue a mirar. Entre la segunda caída y su detección pasaron 35
minutos con el mercado abierto y la Mesa parada.

Comprueba dos cosas distintas, porque un proceso vivo no garantiza un servicio sano: que exista el
proceso Y que el log siga avanzando. Un proceso colgado —vivo pero sin ciclar— es igual de inútil que
uno muerto, y solo la segunda condición lo detecta.
"""
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import guardian  # noqa: E402


def test_detecta_que_no_hay_proceso(monkeypatch):
    arrancados = []
    monkeypatch.setattr(guardian, "pids", lambda: [])
    monkeypatch.setattr(guardian, "arrancar", lambda: arrancados.append(1))
    assert guardian.main() == 1
    assert arrancados == [1], "sin proceso tiene que arrancar"


def test_un_proceso_colgado_tambien_se_relanza(monkeypatch):
    """Vivo pero sin ciclar: el caso que un simple «¿existe el PID?» no detecta."""
    acciones = []
    monkeypatch.setattr(guardian, "pids", lambda: ["1234"])
    monkeypatch.setattr(guardian, "minutos_de_silencio", lambda: 30.0)
    monkeypatch.setattr(guardian, "arrancar", lambda: acciones.append("arranca"))
    monkeypatch.setattr(guardian.subprocess, "run", lambda *a, **k: acciones.append("mata"))
    assert guardian.main() == 1
    assert "mata" in acciones and "arranca" in acciones


def test_no_toca_nada_si_todo_va_bien(monkeypatch):
    acciones = []
    monkeypatch.setattr(guardian, "pids", lambda: ["1234"])
    monkeypatch.setattr(guardian, "minutos_de_silencio", lambda: 0.4)
    monkeypatch.setattr(guardian, "arrancar", lambda: acciones.append("arranca"))
    assert guardian.main() == 0
    assert acciones == []


def test_el_silencio_se_mide_del_log(tmp_path, monkeypatch):
    log = tmp_path / "mesa.log"
    hace10 = dt.datetime.now() - dt.timedelta(minutes=10)
    log.write_text(f"{hace10:%Y-%m-%d %H:%M:%S},000 INFO mesa.runner: Ciclo\n", encoding="utf-8")
    monkeypatch.setattr(guardian, "LOG", log)
    assert 9.5 < guardian.minutos_de_silencio() < 10.5


def test_un_log_ilegible_no_provoca_un_relanzamiento(tmp_path, monkeypatch):
    """Ante la duda, no se toca el servicio: relanzar por no poder leer un fichero sería peor."""
    log = tmp_path / "mesa.log"
    log.write_text("renglón sin fecha\n", encoding="utf-8")
    monkeypatch.setattr(guardian, "LOG", log)
    assert guardian.minutos_de_silencio() is None
    monkeypatch.setattr(guardian, "pids", lambda: ["1234"])
    acciones = []
    monkeypatch.setattr(guardian, "arrancar", lambda: acciones.append("arranca"))
    assert guardian.main() == 0 and acciones == []


def test_nunca_cierra_ni_abre_posiciones():
    """El guardián arranca procesos y nada más: no debe tocar MT5."""
    fuente = Path(guardian.__file__).read_text(encoding="utf-8")
    for prohibido in ("MetaTrader5", "order_send", "cerrar", "positions_get"):
        assert prohibido not in fuente, f"el guardián no debe usar {prohibido}"
