"""Log a archivo, CSV de TODAS las decisiones (incluido ESPERAR) y estado persistente."""
from __future__ import annotations

import csv
import json
import logging
import threading
import os
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

COLUMNAS = [
    "ts_utc", "ts_local", "simbolo", "modo", "cuenta_demo", "precio", "spread_usd", "atr_h1", "atr_h4",
    "tend_h1", "tend_h4", "tend_d1", "ema_h4", "cruce_h4", "accion", "entrada", "sl", "tp", "rr",
    "confianza", "confianza_det", "llm", "vetos", "noticias_alto_impacto", "fng", "funding",
    "ejecutada", "motivo_ejecucion", "ticket", "volumen", "riesgo_usd", "motivo", "estrategia", "pa",
    "senal_edad_min", "senal_mov_atr", "lh", "don", "dia", "f2_cede", "consenso",
    "pa_patron", "pa_t", "pa_confirm", "pa_atr", "pa_precio",
    "agil", "agil_patron", "agil_t", "agil_regimen", "agil_calidad",
    "mom", "mom_t", "mom_atr",
    "orb", "orb_t", "orb_atr",
    "sqz", "sqz_t", "sqz_atr",
]
# Si una familia escribe en `fila` una clave que no está aquí, el DictWriter la tira EN SILENCIO
# (`extrasaction="ignore"`): el registro parece correcto y falta información. Paso el 13-dic-2026 al
# nacer DIA. `tests/test_journal_columnas.py` recorre el runner y exige que toda clave escrita exista.


def configurar_logs(log_dir: Path) -> None:
    log_dir.mkdir(exist_ok=True)
    root = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        return
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    fh = RotatingFileHandler(log_dir / "mesa.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(fh)
    root.addHandler(sh)


_CSV_LOCK = threading.Lock()


def registrar(csv_path: Path, fila: dict, columnas: tuple | list | None = None) -> None:
    """Añade una fila al CSV. `columnas` permite reutilizarlo para otros registros (p. ej. las señales de
    la familia LH en sombra); sin ella, el CSV de decisiones de siempre."""
    with _CSV_LOCK:
        _registrar_unlocked(csv_path, fila, columnas)


def _registrar_unlocked(csv_path: Path, fila: dict, columnas: tuple | list | None = None) -> None:
    COLS = list(columnas) if columnas else COLUMNAS
    if csv_path.exists():
        with csv_path.open(encoding="utf-8", newline="") as f:
            cab = next(csv.reader(f), [])
        if cab != COLS:
            # formato anterior (p. ej. antes de la columna `simbolo`): se archiva intacto y se empieza uno nuevo
            viejo = csv_path.with_name(f"{csv_path.stem}_formato_anterior.csv")
            n = 1
            while viejo.exists():
                n += 1
                viejo = csv_path.with_name(f"{csv_path.stem}_formato_anterior_{n}.csv")
            csv_path.rename(viejo)
            # se copian sus filas al formato nuevo (antes de esta columna la Mesa solo operaba BTCUSD)
            with viejo.open(encoding="utf-8", newline="") as f_in, csv_path.open("w", encoding="utf-8", newline="") as f_out:
                w = csv.DictWriter(f_out, fieldnames=COLS, extrasaction="ignore")
                w.writeheader()
                for r in csv.DictReader(f_in):
                    w.writerow({k: (r.get(k) or ("BTCUSD" if k == "simbolo" else "")) for k in COLS})
    nuevo = not csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        if nuevo:
            w.writeheader()
        w.writerow({k: fila.get(k, "") for k in COLS})


GUARDAR_INTENTOS = 20
GUARDAR_PAUSA_S = 0.05


class Estado:
    """JSON pequeño: pausado, offset de Telegram, último ciclo. Escritura atómica con fsync y respaldo .bak."""

    def __init__(self, path: Path):
        self.path = path
        self.backup_path = path.with_suffix(path.suffix + ".bak")
        self._lock = threading.RLock()
        self.d = {"pausado": False, "tg_offset": 0, "ultimo_ciclo": ""}
        cargado = self._cargar_json(path)
        if cargado is not None:
            self.d.update(cargado)
        elif path.exists() or self.backup_path.exists():
            respaldo = self._cargar_json(self.backup_path)
            if respaldo is not None:
                self.d.update(respaldo)
                logging.getLogger("mesa").warning("estado corrupto; recuperado desde respaldo .bak")
                try:
                    self.guardar()
                except Exception:
                    pass
            else:
                # ni el original ni el respaldo se leen: puede haberse perdido una /pausa, así que se arranca en pausa
                logging.getLogger("mesa").error("estado y respaldo ilegibles: la Mesa arranca EN PAUSA (usa /reanudar)")
                for p in (path, self.backup_path):
                    if p.exists():
                        os.replace(p, p.with_name(p.name + ".corrupto"))
                self["pausado"] = True

    @staticmethod
    def _cargar_json(p: Path) -> dict | None:
        if not p.exists():
            return None
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def __getitem__(self, k):
        return self.d[k]

    def get(self, k, por_defecto=None):
        """El código trata a Estado como un diccionario; sin esto, `est.get(...)` revienta el ciclo.
        Pasó el 8-dic-2026: el aviso de cierres ajenos usaba est.get() y tumbó el servicio 35 minutos."""
        return self.d.get(k, por_defecto)

    def __contains__(self, k):
        with self._lock:
            return k in self.d

    def __setitem__(self, k, v):
        with self._lock:
            self.d[k] = v
        self.guardar()

    def guardar(self) -> None:
        with self._lock:
            self._guardar_unlocked()

    @staticmethod
    def _escribir_atomico(destino: Path, payload: str, intentos: int = GUARDAR_INTENTOS) -> None:
        tmp = destino.with_suffix(f"{destino.suffix}.{threading.get_ident()}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        # En Windows os.replace falla con PermissionError (WinError 5/32) si otro proceso o hilo (panel,
        # miniapp, antivirus) tiene state.json abierto en ese instante. El 8-dic a las 01:33 eso tumbó un
        # ciclo con "Error en servicio". Se reintenta unos milisegundos, como bitacora.escribir_json.
        for i in range(intentos):
            try:
                os.replace(tmp, destino)
                return
            except PermissionError:
                if i == intentos - 1:
                    raise
                time.sleep(GUARDAR_PAUSA_S)

    def _guardar_unlocked(self) -> None:
        payload = json.dumps(self.d, ensure_ascii=False, indent=1)
        self._escribir_atomico(self.path, payload, intentos=GUARDAR_INTENTOS)
        # Respaldo .bak en doble ranura: si un apagado/suspensión corrompe state.json,
        # el siguiente arranque recupera agil_abiertas y demás metadatos sin perder posiciones vivas.
        try:
            self._escribir_atomico(self.backup_path, payload, intentos=3)
        except OSError:
            pass
