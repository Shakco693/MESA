"""Guardian: relanza la Mesa si el servicio se ha caido.

El 10-dic el servicio murio dos veces sin dejar rastro en el log —corta limpio, sin excepcion— y en
las dos solo se detecto porque alguien miro. Un sistema que opera dinero no puede depender de eso.

Comprueba dos cosas, porque un proceso vivo no garantiza un servicio sano:
  1. que exista un proceso `python -m mesa servicio`
  2. que el log haya avanzado en los ultimos MAX_SILENCIO_MIN minutos

Se ejecuta a mano o desde el Programador de tareas. No cierra ni abre posiciones: solo arranca.
"""
import datetime as dt
import pathlib
import subprocess
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
LOG = RAIZ / "logs" / "mesa.log"
MAX_SILENCIO_MIN = 5
PY = sys.executable

PS_LISTAR = ("Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
             "Where-Object { $_.CommandLine -like '*mesa servicio*' } | "
             "Select-Object -ExpandProperty ProcessId")


def pids() -> list[str]:
    r = subprocess.run(["powershell", "-NoProfile", "-Command", PS_LISTAR],
                       capture_output=True, text=True)
    return [x for x in r.stdout.split() if x.strip().isdigit()]


def minutos_de_silencio() -> float | None:
    """Minutos desde el último renglón del log. None si no se puede leer."""
    try:
        ult = LOG.read_text(encoding="utf-8", errors="replace").rstrip().rsplit("\n", 1)[-1]
        t = dt.datetime.strptime(ult[:19], "%Y-%m-%d %H:%M:%S")
        return (dt.datetime.now() - t).total_seconds() / 60
    except Exception:
        return None


def arrancar() -> None:
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Start-Process -FilePath '{PY}' -ArgumentList '-m','mesa','servicio' "
                    f"-WorkingDirectory '{RAIZ}' -WindowStyle Hidden"], capture_output=True)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ahora = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}"
    vivos, silencio = pids(), minutos_de_silencio()
    if not vivos:
        print(f"{ahora}  *** sin proceso: arrancando la Mesa")
        arrancar()
        return 1
    if silencio is not None and silencio > MAX_SILENCIO_MIN:
        # el proceso existe pero no cicla: se reemplaza
        print(f"{ahora}  *** proceso {vivos} vivo pero el log lleva {silencio:.0f} min parado: relanzando")
        for p in vivos:
            subprocess.run(["powershell", "-NoProfile", "-Command", f"Stop-Process -Id {p} -Force"],
                           capture_output=True)
        arrancar()
        return 1
    print(f"{ahora}  OK  PID {vivos[0]} · último ciclo hace {silencio:.1f} min" if silencio is not None
          else f"{ahora}  OK  PID {vivos[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
