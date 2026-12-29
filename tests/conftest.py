"""Aislamiento del entorno entre pruebas.

`mesa.config.load_settings` llama a `load_dotenv(..., override=False)`, que **escribe el .env dentro de
os.environ**. Cualquier prueba que lo invoque sin un .env temporal deja MODO=demo, HORA_INICIO=0 y el
resto metidos en el proceso, y a partir de ahí contamina a todas las que vengan después.

Se destapó el 9-dic-2026: al añadir tests/test_documentacion.py —que ordena antes que test_multi.py y
llama a load_settings()— `test_limites_siguen_topados` empezó a ver los topes de demo (0, 0, 0.0) en
lugar de los de real (1, 3, 0.75). La prueba pasaba sola y fallaba en la suite completa, que es la
firma del problema.

No se toca `load_dotenv`: que el .env entre en el entorno es lo que se quiere en producción. Lo que no
vale es que eso sobreviva de una prueba a la siguiente.
"""
import os

import pytest


@pytest.fixture(autouse=True)
def entorno_aislado():
    """Cada prueba arranca con el os.environ que había y lo devuelve tal cual al terminar."""
    copia = dict(os.environ)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(copia)
