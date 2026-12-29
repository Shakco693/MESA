"""Toda clave que el ciclo escribe en `fila` tiene que existir en COLUMNAS.

El escritor del CSV usa `extrasaction="ignore"`: una clave que no esté en la lista se descarta SIN
avisar. El registro sigue pareciendo correcto y la información se pierde. Pasó el 13-dic-2026 al
nacer la familia DIA — su `fila["dia"]` no se guardaba y en el panel no salía nada.

Esta prueba lee el código fuente a propósito: lo que vigila es justamente que alguien añada un
`fila["algo"]` nuevo sin tocar COLUMNAS, y eso solo se ve en el texto.
"""
from __future__ import annotations

import re
from pathlib import Path

from mesa.journal import COLUMNAS

RUNNER = Path(__file__).resolve().parent.parent / "mesa" / "runner.py"


# `estado_panel` arma SU propio dict y lo llama `fila` tambien. No va al CSV, asi que sus claves no
# tienen que estar en COLUMNAS. Se listan a mano porque distinguir los dos `fila` por el texto no es
# fiable, y una lista explicita avisa si alguien mueve esas claves de sitio.
SOLO_DEL_PANEL = {"bid", "ask", "spread", "digitos", "abierto", "ops_hoy", "posiciones", "pnl",
                  "error", "nombre", "max_spread", "estado_estrategia", "ultimo", "votos", "simbolo"}


def _claves_escritas() -> set[str]:
    t = RUNNER.read_text(encoding="utf-8")
    claves = set(re.findall(r"""fila\[["']([a-z0-9_]+)["']\]\s*=""", t))
    for bloque in re.findall(r"fila\.update\(([^)]*)\)", t, re.S):
        claves |= set(re.findall(r"(?:^|[,(\s])([a-z][a-z0-9_]*)\s*=", bloque))
    return claves - SOLO_DEL_PANEL


def test_ninguna_clave_se_pierde_en_silencio():
    faltan = sorted(_claves_escritas() - set(COLUMNAS))
    assert not faltan, (
        f"el runner escribe estas claves y COLUMNAS no las tiene, así que el CSV las tira sin "
        f"avisar: {faltan}. Añádelas a mesa/journal.py::COLUMNAS."
    )


def test_la_familia_dia_tiene_su_columna():
    assert "dia" in COLUMNAS
    assert "don" in COLUMNAS


def test_no_hay_columnas_repetidas():
    assert len(COLUMNAS) == len(set(COLUMNAS))
