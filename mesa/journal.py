"""Log a archivo, CSV de TODAS las decisiones (incluido ESPERAR) y estado persistente."""
from __future__ import annotations

import csv
import json
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

COLUMNAS = [
    "ts_utc", "ts_local", "simbolo", "modo", "cuenta_demo", "precio", "spread_usd", "atr_h1", "atr_h4",
    "tend_h1", "tend_h4", "tend_d1", "ema_h4", "cruce_h4", "accion", "entrada", "sl", "tp", "rr",
    "confianza", "confianza_det", "llm", "vetos", "noticias_alto_impacto", "fng", "funding",
    "ejecutada", "motivo_ejecucion", "ticket", "volumen", "riesgo_usd", "motivo", "estrategia", "pa",
]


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


def registrar(csv_path: Path, fila: dict) -> None:
    if csv_path.exists():
        with csv_path.open(encoding="utf-8", newline="") as f:
            cab = next(csv.reader(f), [])
        if cab != COLUMNAS:
            # formato anterior (p. ej. antes de la columna `simbolo`): se archiva intacto y se empieza uno nuevo
            viejo = csv_path.with_name(f"{csv_path.stem}_formato_anterior.csv")
            n = 1
            while viejo.exists():
                n += 1
                viejo = csv_path.with_name(f"{csv_path.stem}_formato_anterior_{n}.csv")
            csv_path.rename(viejo)
            # se copian sus filas al formato nuevo (antes de esta columna la Mesa solo operaba BTCUSD)
            with viejo.open(encoding="utf-8", newline="") as f_in, csv_path.open("w", encoding="utf-8", newline="") as f_out:
                w = csv.DictWriter(f_out, fieldnames=COLUMNAS, extrasaction="ignore")
                w.writeheader()
                for r in csv.DictReader(f_in):
                    w.writerow({k: (r.get(k) or ("BTCUSD" if k == "simbolo" else "")) for k in COLUMNAS})
    nuevo = not csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS, extrasaction="ignore")
        if nuevo:
            w.writeheader()
        w.writerow({k: fila.get(k, "") for k in COLUMNAS})


class Estado:
    """JSON pequeño: pausado, offset de Telegram, último ciclo. Escritura atómica."""

    def __init__(self, path: Path):
        self.path = path
        self.d = {"pausado": False, "tg_offset": 0, "ultimo_ciclo": ""}
        if path.exists():
            try:
                self.d.update(json.loads(path.read_text(encoding="utf-8")))
            except Exception:
                # puede haberse perdido una /pausa: se arranca en pausa y se guarda el original para revisarlo
                logging.getLogger("mesa").error("estado corrupto: la Mesa arranca EN PAUSA (usa /reanudar)")
                os.replace(path, path.with_name(f"{path.stem}.corrupto{path.suffix}"))
                self["pausado"] = True

    def __getitem__(self, k):
        return self.d[k]

    def __setitem__(self, k, v):
        self.d[k] = v
        self.guardar()

    def guardar(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)
