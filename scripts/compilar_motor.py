"""Compila motor/ y deja el binario donde research/montecarlo/base.py lo busca.

Sin argumentos hace lo de siempre. `--comprobar` solo dice si lo que hay compilado importa."""
import pathlib
import shutil
import subprocess
import sys
import sysconfig

RAIZ = pathlib.Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "research" / "montecarlo" / ("mesa_motor" + (".pyd" if sys.platform == "win32" else ".so"))
# cdylib: .dll en Windows, .so en Linux, .dylib en macOS (y ahí el nombre lleva "lib" delante)
NOMBRES = {"win32": "mesa_motor.dll", "darwin": "libmesa_motor.dylib"}


def comprobar() -> int:
    if not DESTINO.exists():
        print(f"no hay binario en {DESTINO}")
        return 1
    sys.path.insert(0, str(DESTINO.parent))
    import mesa_motor
    print(f"OK  {DESTINO.name} importa · {[f for f in dir(mesa_motor) if not f.startswith('_')]}")
    print(f"    Python {sysconfig.get_python_version()} · {DESTINO.stat().st_size:,} bytes")
    return 0


def main() -> int:
    if "--comprobar" in sys.argv:
        return comprobar()
    if not shutil.which("cargo"):
        print("no encuentro cargo. Instálalo con rustup y añade ~/.cargo/bin al PATH.")
        print("Sin él la Mesa funciona igual: base.py usa el motor de Python.")
        return 1
    r = subprocess.run(["cargo", "build", "--release"], cwd=RAIZ / "motor")
    if r.returncode:
        return r.returncode
    origen = RAIZ / "motor" / "target" / "release" / NOMBRES.get(sys.platform, "libmesa_motor.so")
    if not origen.exists():
        print(f"cargo terminó bien pero no está {origen}")
        return 1
    shutil.copy2(origen, DESTINO)
    print(f"copiado -> {DESTINO}")
    return comprobar()


if __name__ == "__main__":
    raise SystemExit(main())
