"""Bitácora en vivo de los 6 agentes para el panel web.

Cada ciclo escribe `data/vivo.json` (estado actual de cada rol, sobrescrito de forma atómica) y añade
eventos a `data/eventos.jsonl`. El panel solo LEE estos archivos: no toca MT5 ni la lógica de trading.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("mesa.bitacora")
_IO_LOCK = threading.Lock()

ROLES = [
    ("radar", "Radar", "Precio, ATR y tendencias H1/H4/D1"),
    ("noticias", "Noticias", "Titulares por instrumento, calendario económico y alertas de alto impacto"),
    ("sentimiento", "Sentimiento", "F&G y funding (BTC), VIX (Nasdaq/oro), índice dólar (oro/EURUSD)"),
    ("graficos", "Gráficos", "Donchian, Bollinger, estructura y niveles"),
    ("esceptico", "Escéptico", "Busca razones para NO operar"),
    ("jefe", "Jefe", "Decide y pasa los filtros duros"),
]
ESTADOS_FINALES = ("listo", "alerta", "veto", "error")


def _iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def escribir_json(path: Path, data, intentos: int = 20) -> None:
    """Escritura atómica. En Windows os.replace falla con PermissionError (WinError 5/32) si otro proceso o el
    hilo del panel tiene el destino abierto en ese instante: se reintenta unos milisegundos."""
    with _IO_LOCK:
        tmp = path.with_suffix(f"{path.suffix}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
        for i in range(intentos):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if i == intentos - 1:
                    raise
                time.sleep(0.05)


class Bitacora:
    def __init__(self, data_dir: Path, simulacro: bool = False, pausa_visual: float = 0.0, simbolo: str = "BTCUSD"):
        self.vivo = data_dir / "vivo.json"
        self.eventos = data_dir / "eventos.jsonl"
        self.pausa = pausa_visual
        self.d = {
            "ciclo_id": datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S"),
            "inicio": _iso(), "fin": None, "estado": "en_curso", "simulacro": simulacro, "simbolo": simbolo,
            "roles": {k: {"nombre": n, "funcion": f, "estado": "en_espera", "resumen": "", "lineas": [],
                          "datos": {}}
                      for k, n, f in ROLES},
            "decision": None, "error": None,
        }
        self._guardar()

    # La bitácora es solo visual: un fallo al escribirla nunca debe abortar un ciclo de trading.
    def _guardar(self) -> None:
        try:
            escribir_json(self.vivo, self.d)
        except OSError as e:
            log.warning("Bitácora: vivo.json no actualizado: %s", e)

    def _evento(self, **kw) -> None:
        try:
            with _IO_LOCK, self.eventos.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"t": _iso(), "ciclo": self.d["ciclo_id"], **kw}, ensure_ascii=False, default=str) + "\n")
        except OSError as e:
            log.warning("Bitácora: evento no registrado: %s", e)

    @contextmanager
    def rol(self, clave: str):
        """Uso: `with bit.rol("radar") as r: r["resumen"] = ...; r["lineas"].append(...)`.
        `r["datos"]` (dict) lleva los mismos valores en forma estructurada, solo para el panel.
        Para marcar alerta/veto: r["estado_final"] = "alerta" | "veto"."""
        r = self.d["roles"][clave]
        r.update(estado="trabajando", inicio=_iso(), resumen="", lineas=[], datos={}, ms=None, causa="", tipo_alerta="")
        self._guardar()
        self._evento(rol=clave, estado="trabajando", simbolo=self.d["simbolo"])
        t0 = time.perf_counter()
        try:
            yield r
        except Exception as e:
            r["estado"], r["resumen"] = "error", f"Error: {str(e)[:200]}"
            raise
        else:
            fin = r.pop("estado_final", None)
            r["estado"] = fin if fin in ESTADOS_FINALES else "listo"
        finally:
            r["ms"] = int((time.perf_counter() - t0) * 1000)
            r["fin"] = _iso()
            self._guardar()
            self._evento(rol=clave, estado=r["estado"], resumen=r["resumen"], ms=r["ms"], simbolo=self.d["simbolo"])
            if self.pausa and r["estado"] != "error":
                time.sleep(self.pausa)      # solo para que el ojo humano vea el relevo entre agentes

    def terminar(self, decision: dict | None = None, error: str | None = None) -> None:
        self.d.update(fin=_iso(), estado="error" if error else "terminado", decision=decision, error=error)
        for r in self.d["roles"].values():
            if r["estado"] in ("en_espera", "trabajando"):
                r["estado"] = "omitido" if error else r["estado"]
        self._guardar()
        self._evento(fin=True, estado=self.d["estado"], error=error, simbolo=self.d["simbolo"])


def recortar_eventos(path: Path, max_lineas: int = 5000) -> None:
    """Evita que eventos.jsonl crezca sin límite."""
    if not path.exists():
        return
    lineas = path.read_text(encoding="utf-8").splitlines()
    if len(lineas) > max_lineas:
        path.write_text("\n".join(lineas[-max_lineas // 2:]) + "\n", encoding="utf-8")
