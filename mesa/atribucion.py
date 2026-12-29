"""Atribucion estadistica pura por estrategia/bot, sesion de mercado (UTC) y simbolo."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

UMBRAL_ALERTA_OPS = 20
MAGIC_NEXUS_BTC_MIN = 2026112800
MAGIC_NEXUS_BTC_MAX = 2026112899
MAGIC_GOLD_NEXUS = 20261124


def _a_utc(ts) -> datetime | None:
    if ts is None or ts == "":
        return None
    if isinstance(ts, datetime):
        return ts.astimezone(timezone.utc) if ts.tzinfo is not None else ts.replace(tzinfo=timezone.utc)
    if isinstance(ts, (int, float)):
        try:
            return datetime.fromtimestamp(float(ts), tz=timezone.utc)
        except (OSError, ValueError, OverflowError):
            return None
    s = str(ts).strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        return dt.astimezone(timezone.utc) if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:
        return datetime.fromtimestamp(float(s), tz=timezone.utc)
    except (OSError, ValueError, OverflowError):
        return None


def clasificar_sesion_utc(ts) -> str:
    """Clasifica un timestamp en su sesion operativa UTC:
    - ASIA: 00:00-06:59 UTC
    - LONDRES: 07:00-12:59 UTC
    - NUEVA_YORK: 13:00-20:59 UTC
    - CIERRE_PACIFICO: 21:00-23:59 UTC
    """
    dt = _a_utc(ts)
    if dt is None:
        return "DESCONOCIDA"
    h = dt.hour
    if 0 <= h < 7:
        return "ASIA"
    if 7 <= h < 13:
        return "LONDRES"
    if 13 <= h < 21:
        return "NUEVA_YORK"
    return "CIERRE_PACIFICO"


def clasificar_estrategia(
    magic: int | None = None,
    comentario: str = "",
    estrategia: str = "",
    patron: str = "",
) -> str:
    """Identifica el motor/bot responsable de una operacion."""
    m = None
    if magic is not None and str(magic).strip() != "":
        try:
            m = int(magic)
        except (TypeError, ValueError):
            m = None

    if m is not None:
        if MAGIC_NEXUS_BTC_MIN <= m <= MAGIC_NEXUS_BTC_MAX:
            return "NEXUS_BTC_V858"
        if m == MAGIC_GOLD_NEXUS:
            return "GOLD_NEXUS"

    com = (comentario or "").strip().upper()
    est = (estrategia or "").strip().upper()
    pat = (patron or "").strip().upper()

    if "NEXUS_BTC" in com or "NEXUS_BTC" in est:
        return "NEXUS_BTC_V858"
    if "GOLD_NEXUS" in com or "GOLD_NEXUS" in est:
        return "GOLD_NEXUS"

    if est in ("AGIL_PULLBACK_M15", "AGIL_RUPTURA_M15", "AGIL_SWEEP_M15", "AGIL", "DON", "MOM_H1", "ORB_LON_GOLD", "SQUEEZE_H1", "DIA", "PA", "MANUAL"):
        if est == "AGIL":
            if "SWEEP" in pat or "SWEEP" in com:
                return "AGIL_SWEEP_M15"
            if "PULLBACK" in pat or "PULLBACK" in com:
                return "AGIL_PULLBACK_M15"
            if "RUPTURA" in pat or "RUPTURA" in com:
                return "AGIL_RUPTURA_M15"
        return est

    if "AGIL" in com or "AGIL" in est or pat in ("PULLBACK_M15", "RUPTURA_M15", "GIRO_M15", "SWEEP_M15"):
        if "SWEEP" in pat or "SWEEP" in com:
            return "AGIL_SWEEP_M15"
        if "PULLBACK" in pat or "PULLBACK" in com:
            return "AGIL_PULLBACK_M15"
        if "RUPTURA" in pat or "RUPTURA" in com:
            return "AGIL_RUPTURA_M15"
        return "AGIL"

    if "MESA_SQZ" in com or est.startswith("SQUEEZE") or est.startswith("SQZ"):
        return "SQUEEZE_H1"
    if "MESA_ORB" in com or est.startswith("ORB"):
        return "ORB_LON_GOLD"
    if "MESA_MOM" in com or est.startswith("MOM"):
        return "MOM_H1"
    if "MESA_DON" in com or est.startswith("DON"):
        return "DON"
    if "MESA_DIA" in com or est.startswith("DIA"):
        return "DIA"
    if "MESA_PA" in com or est.startswith("PA"):
        return "PA"

    if m == 0:
        return "MANUAL"
    return "OTRO"


def _float_opt(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def normalizar_operacion(op: dict) -> dict | None:
    """Convierte un registro generico (CSV, JSON, deal MT5) a formato canonico para atribucion."""
    if not isinstance(op, dict):
        return None
    pnl = _float_opt(op.get("pnl_usd"))
    if pnl is None:
        pnl = _float_opt(op.get("resultado"))
    if pnl is None and any(k in op for k in ("profit", "swap", "commission")):
        pnl = (
            (_float_opt(op.get("profit")) or 0.0)
            + (_float_opt(op.get("swap")) or 0.0)
            + (_float_opt(op.get("commission")) or 0.0)
        )
    if pnl is None:
        return None

    riesgo_usd = _float_opt(op.get("riesgo_usd"))
    if riesgo_usd is not None and riesgo_usd <= 0:
        riesgo_usd = None

    ts_raw = op.get("ts_utc") or op.get("ts") or op.get("time") or op.get("ts_cierre")
    dt = _a_utc(ts_raw)
    sesion = str(op.get("sesion") or "").strip().upper() or clasificar_sesion_utc(dt)
    simbolo = str(op.get("simbolo") or op.get("symbol") or "DESCONOCIDO").strip() or "DESCONOCIDO"
    estrategia = clasificar_estrategia(
        magic=op.get("magic"),
        comentario=str(op.get("comentario") or op.get("comment") or ""),
        estrategia=str(op.get("estrategia") or ""),
        patron=str(op.get("patron") or op.get("agil_patron") or ""),
    )
    return {
        "ticket": str(op.get("ticket") or ""),
        "simbolo": simbolo,
        "estrategia": estrategia,
        "sesion": sesion,
        "pnl_usd": float(pnl),
        "riesgo_usd": riesgo_usd,
        "ts_utc": dt.isoformat(timespec="seconds") if dt is not None else "",
    }


def calcular_metricas_bucket(ops: list[dict]) -> dict:
    """Calcula estadisticas cuantitativas para un grupo de operaciones normalizadas."""
    n = len(ops)
    if n == 0:
        return {
            "operaciones": 0,
            "ganadoras": 0,
            "perdedoras": 0,
            "win_rate_pct": 0.0,
            "pnl_usd": 0.0,
            "profit_factor": None,
            "expectancy_r": None,
            "expectancy_usd": 0.0,
            "max_drawdown_usd": 0.0,
            "alerta_degradacion": False,
        }

    # Ordenar por timestamp si existe para medir el drawdown secuencial real
    if any(o.get("ts_utc") for o in ops):
        ordenadas = sorted(ops, key=lambda o: o.get("ts_utc") or "")
    else:
        ordenadas = list(ops)

    ganadoras = sum(1 for o in ordenadas if o["pnl_usd"] > 0)
    perdedoras = sum(1 for o in ordenadas if o["pnl_usd"] < 0)
    pnl_total = sum(o["pnl_usd"] for o in ordenadas)
    gross_win = sum(o["pnl_usd"] for o in ordenadas if o["pnl_usd"] > 0)
    gross_loss = abs(sum(o["pnl_usd"] for o in ordenadas if o["pnl_usd"] < 0))
    profit_factor = round(gross_win / gross_loss, 3) if gross_loss > 0 else None
    expectancy_usd = pnl_total / n

    rs = [o["pnl_usd"] / o["riesgo_usd"] for o in ordenadas if o.get("riesgo_usd") and o["riesgo_usd"] > 0]
    expectancy_r = round(sum(rs) / len(rs), 3) if rs else None

    eq = 0.0
    pico = 0.0
    max_dd = 0.0
    for o in ordenadas:
        eq += o["pnl_usd"]
        if eq > pico:
            pico = eq
        dd = pico - eq
        if dd > max_dd:
            max_dd = dd

    alerta = bool(n >= UMBRAL_ALERTA_OPS and expectancy_usd < 0.0)
    return {
        "operaciones": n,
        "ganadoras": ganadoras,
        "perdedoras": perdedoras,
        "win_rate_pct": round(100.0 * ganadoras / n, 2),
        "pnl_usd": round(pnl_total, 2),
        "profit_factor": profit_factor,
        "expectancy_r": expectancy_r,
        "expectancy_usd": round(expectancy_usd, 2),
        "max_drawdown_usd": round(max_dd, 2),
        "alerta_degradacion": alerta,
    }


def _agrupar(ops: list[dict], clave: str) -> dict[str, dict]:
    grupos: dict[str, list[dict]] = {}
    for o in ops:
        k = o.get(clave) or "DESCONOCIDO"
        grupos.setdefault(k, []).append(o)
    return {k: calcular_metricas_bucket(grupos[k]) for k in sorted(grupos)}


def calcular_atribucion(operaciones: Iterable[dict]) -> dict:
    """Genera el tablero completo de atribucion por estrategia, sesion y simbolo."""
    norm = []
    for raw in operaciones:
        o = normalizar_operacion(raw)
        if o is not None:
            norm.append(o)

    por_estrategia = _agrupar(norm, "estrategia")
    por_sesion = _agrupar(norm, "sesion")
    por_simbolo = _agrupar(norm, "simbolo")
    resumen_global = calcular_metricas_bucket(norm)

    alertas = []
    for tipo, mapa in (("estrategia", por_estrategia), ("sesion", por_sesion), ("simbolo", por_simbolo)):
        for k, m in mapa.items():
            if m["alerta_degradacion"]:
                alertas.append({
                    "tipo": tipo,
                    "clave": k,
                    "operaciones": m["operaciones"],
                    "pnl_usd": m["pnl_usd"],
                    "expectancy_usd": m["expectancy_usd"],
                    "expectancy_r": m["expectancy_r"],
                })

    return {
        "generado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "resumen_global": resumen_global,
        "por_estrategia": por_estrategia,
        "por_sesion": por_sesion,
        "por_simbolo": por_simbolo,
        "alertas": alertas,
    }


def _mapa_decisiones_por_ticket(csv_path: Path) -> dict[str, dict]:
    """Lee decisiones.csv para enriquecer cierres con estrategia, patron AGIL, riesgo_usd y ts_utc."""
    mapa: dict[str, dict] = {}
    if not csv_path.exists():
        return mapa
    try:
        with csv_path.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                tk = str(r.get("ticket") or "").strip()
                if not tk:
                    continue
                mapa[tk] = {
                    "simbolo": r.get("simbolo") or "",
                    "estrategia": r.get("estrategia") or "",
                    "agil_patron": r.get("agil_patron") or "",
                    "riesgo_usd": _float_opt(r.get("riesgo_usd")),
                    "ts_utc": r.get("ts_utc") or "",
                }
    except Exception:
        return mapa
    return mapa


def _deal_a_dict(d) -> dict | None:
    """Convierte un deal MT5 (objeto o dict) en dict compatible con normalizar_operacion."""
    if isinstance(d, dict):
        get = d.get
    else:
        get = lambda k, default=None: getattr(d, k, default)
    entry = get("entry", None)
    # En MT5: DEAL_ENTRY_OUT=1, DEAL_ENTRY_INOUT=2, DEAL_ENTRY_OUT_BY=3 (excluir entrada pura entry==0)
    if entry is not None and int(entry) == 0:
        return None
    profit = _float_opt(get("profit", 0.0)) or 0.0
    swap = _float_opt(get("swap", 0.0)) or 0.0
    commission = _float_opt(get("commission", 0.0)) or 0.0
    return {
        "ticket": str(get("position_id") or get("ticket") or ""),
        "simbolo": str(get("symbol") or get("simbolo") or ""),
        "magic": get("magic"),
        "comentario": str(get("comment") or get("comentario") or ""),
        "pnl_usd": profit + swap + commission,
        "ts_utc": get("time") or get("ts_utc"),
    }


def cargar_atribucion_desde_datos(data_dir: Path, deals_mt5: Iterable | None = None) -> dict:
    """Carga operaciones cerradas desde archivos locales en data_dir (y deals MT5 opcionales) sin tocar MT5."""
    por_ticket = _mapa_decisiones_por_ticket(data_dir / "decisiones.csv")
    vistos: set[str] = set()
    ops: list[dict] = []

    def _agregar(item: dict) -> None:
        tk = str(item.get("ticket") or "").strip()
        if tk and tk in por_ticket:
            meta = por_ticket[tk]
            item = {
                **item,
                "simbolo": item.get("simbolo") or meta.get("simbolo", ""),
                "estrategia": item.get("estrategia") or meta.get("estrategia", ""),
                "agil_patron": item.get("agil_patron") or meta.get("agil_patron", ""),
                "riesgo_usd": item.get("riesgo_usd") if item.get("riesgo_usd") is not None else meta.get("riesgo_usd"),
                "ts_utc": item.get("ts_utc") or meta.get("ts_utc", ""),
            }
        if tk:
            if tk in vistos:
                return
            vistos.add(tk)
        ops.append(item)

    if deals_mt5 is not None:
        for d in deals_mt5:
            conv = _deal_a_dict(d)
            if conv is not None:
                _agregar(conv)

    # Historial local opcional (jsonl o csv de operaciones cerradas)
    hist_jsonl = data_dir / "operaciones_cerradas.jsonl"
    if hist_jsonl.exists():
        try:
            for linea in hist_jsonl.read_text(encoding="utf-8", errors="replace").splitlines():
                linea = linea.strip()
                if not linea:
                    continue
                obj = json.loads(linea)
                if isinstance(obj, dict):
                    _agregar(obj)
        except Exception:
            pass

    hist_csv = data_dir / "operaciones_cerradas.csv"
    if hist_csv.exists():
        try:
            with hist_csv.open(encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    _agregar(dict(r))
        except Exception:
            pass

    # Operaciones cerradas reportadas en panel.json (operaciones_hoy)
    panel_json = data_dir / "panel.json"
    if panel_json.exists():
        try:
            p = json.loads(panel_json.read_text(encoding="utf-8"))
            if isinstance(p, dict):
                for r in p.get("operaciones_hoy") or []:
                    if not isinstance(r, dict):
                        continue
                    if str(r.get("estado", "")).lower() != "cerrada":
                        continue
                    if _float_opt(r.get("resultado")) is None:
                        continue
                    _agregar({
                        "ticket": r.get("ticket"),
                        "simbolo": r.get("simbolo"),
                        "pnl_usd": r.get("resultado"),
                        "ts_utc": r.get("ts_utc") or "",
                        "magic": r.get("magic"),
                        "comentario": r.get("comentario") or "",
                        "estrategia": r.get("estrategia") or "",
                    })
        except Exception:
            pass

    return calcular_atribucion(ops)

ARCHIVO_OPERACIONES_CERRADAS = "operaciones_cerradas.jsonl"


def _tickets_registrados(jsonl_path: Path) -> set[str]:
    vistos: set[str] = set()
    if not jsonl_path.exists():
        return vistos
    try:
        for linea in jsonl_path.read_text(encoding="utf-8", errors="replace").splitlines():
            linea = linea.strip()
            if not linea:
                continue
            try:
                obj = json.loads(linea)
            except Exception:
                continue
            if isinstance(obj, dict):
                tk = str(obj.get("ticket") or "").strip()
                if tk:
                    vistos.add(tk)
    except Exception:
        pass
    return vistos


def registrar_operaciones_cerradas(data_dir: Path, operaciones: Iterable[dict]) -> int:
    """Persiste operaciones cerradas de forma idempotente (sin duplicar tickets) en
    data_dir/operaciones_cerradas.jsonl para que /api/atribucion conserve el historial acumulado."""
    data_dir = Path(data_dir)
    jsonl_path = data_dir / ARCHIVO_OPERACIONES_CERRADAS
    vistos = _tickets_registrados(jsonl_path)
    por_ticket = _mapa_decisiones_por_ticket(data_dir / "decisiones.csv")
    nuevas: list[dict] = []

    for raw in operaciones or ():
        if not isinstance(raw, dict):
            continue
        if raw.get("prueba"):
            continue
        estado = str(raw.get("estado") or "").strip().lower()
        if estado and estado != "cerrada":
            continue
        tk = str(raw.get("ticket") or "").strip()
        if not tk or tk in vistos:
            continue
        enriquecida = dict(raw)
        if tk in por_ticket:
            meta = por_ticket[tk]
            enriquecida.setdefault("simbolo", meta.get("simbolo", ""))
            if not enriquecida.get("simbolo"):
                enriquecida["simbolo"] = meta.get("simbolo", "")
            if not enriquecida.get("estrategia"):
                enriquecida["estrategia"] = meta.get("estrategia", "")
            if not enriquecida.get("agil_patron"):
                enriquecida["agil_patron"] = meta.get("agil_patron", "")
            if enriquecida.get("riesgo_usd") is None and meta.get("riesgo_usd") is not None:
                enriquecida["riesgo_usd"] = meta.get("riesgo_usd")
            if not enriquecida.get("ts_utc"):
                enriquecida["ts_utc"] = meta.get("ts_utc", "")
        norm = normalizar_operacion(enriquecida)
        if norm is None:
            continue
        registro = {
            **norm,
            "estado": "cerrada",
            "magic": enriquecida.get("magic"),
            "comentario": str(enriquecida.get("comentario") or enriquecida.get("comment") or ""),
            "agil_patron": str(enriquecida.get("agil_patron") or enriquecida.get("patron") or ""),
            "lado": str(enriquecida.get("lado") or ""),
            "volumen": _float_opt(enriquecida.get("volumen")),
            "precio": _float_opt(enriquecida.get("precio")),
            "cerrada_por": str(enriquecida.get("cerrada_por") or ""),
        }
        if not registro["ts_utc"]:
            registro["ts_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        vistos.add(tk)
        nuevas.append(registro)

    if not nuevas:
        return 0
    data_dir.mkdir(parents=True, exist_ok=True)
    existentes: list[dict] = []
    if jsonl_path.exists():
        try:
            for linea in jsonl_path.read_text(encoding="utf-8").splitlines():
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    existentes.append(json.loads(linea))
                except Exception:
                    continue
        except Exception:
            existentes = []
    combinadas = existentes + nuevas
    def _clave_reciente(r: dict) -> tuple[str, int]:
        ts = str(r.get("ts_utc") or "")
        try:
            tk_num = int(str(r.get("ticket") or 0))
        except Exception:
            tk_num = 0
        return (ts, tk_num)
    combinadas.sort(key=_clave_reciente, reverse=True)
    with jsonl_path.open("w", encoding="utf-8") as f:
        for reg in combinadas:
            f.write(json.dumps(reg, ensure_ascii=False) + "\n")
    return len(nuevas)
