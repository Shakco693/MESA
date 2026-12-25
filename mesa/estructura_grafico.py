"""Análisis estructural estilo TradingView / SMC para el gráfico web de MESA.

Calcula sobre velas OHLC (sin tocar MT5 desde el servidor web):
- Swings High / Swings Low confirmados (pivotes fractales filtrados por ATR) + etiquetas HH/HL/LH/LL.
- BOS (Break of Structure) y CHoCH (Change of Character) confirmados por cierre de vela.
- Líneas de tendencia dinámicas (alcista y bajista) proyectadas hacia adelante.
- Order Blocks (OB) previos a BOS/CHoCH con % de mitigación, Fair Value Gaps (FVG) y Liquidez (EQH/EQL).
- EMAs clave (20, 50, 80, 200) y Canal Donchian (20).
- Posiciones abiertas (Entrada, SL, TP, BE, R:R, PnL) y HUD resumen desde panel.json / vivo.json.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SIMBOLOS_CONOCIDOS = ("BTCUSD", "ETHUSD", "GOLD", "US100Cash")
TFS_VALIDOS = ("M15", "H1", "H4")
DIGITOS_DEFECTO = {
    "BTCUSD": 2,
    "ETHUSD": 2,
    "GOLD": 2,
    "US100Cash": 2,
    "EURUSD": 5,
}
TF_SEGUNDOS = {"M15": 900, "H1": 3600, "H4": 14400}


def _leer_json(path: Path, defecto: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return defecto


def _normalizar_simbolo(simbolo: str | None) -> str:
    if not simbolo:
        return "BTCUSD"
    s = simbolo.strip()
    if not re.fullmatch(r"[A-Za-z0-9]{2,20}", s):
        return "BTCUSD"
    for conocido in SIMBOLOS_CONOCIDOS:
        if s.lower() == conocido.lower():
            return conocido
    return s


def _normalizar_tf(tf: str | None) -> str:
    if not tf:
        return "M15"
    t = tf.strip().upper()
    return t if t in TFS_VALIDOS else "M15"


def _parse_ts_csv(raw: str) -> int | None:
    s = (raw or "").strip()
    if not s:
        return None
    if s.isdigit():
        val = int(s)
        return val // 1000 if val > 10_000_000_000 else val
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y.%m.%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(s[:19], fmt).replace(tzinfo=timezone.utc)
            return int(dt.timestamp())
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except ValueError:
        return None


def _leer_velas_csv(path: Path, limit: int) -> list[dict[str, float | int]]:
    """Lee eficientemente las últimas velas de un CSV OHLC."""
    if not path.exists():
        return []
    try:
        with path.open("rb") as f:
            header_line = f.readline().decode("utf-8", errors="replace").strip()
            f.seek(0, 2)
            size = f.tell()
            chunk = min(size, max(120_000, limit * 140))
            f.seek(max(0, size - chunk))
            tail = f.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []
    if not header_line:
        return []
    if chunk < size and tail:
        tail = tail[1:]  # primera línea puede venir cortada
    lines = [header_line] + [ln for ln in tail if ln and not ln.lower().startswith("time,")]
    out: list[dict[str, float | int]] = []
    for row in csv.DictReader(lines):
        t = _parse_ts_csv(row.get("time") or row.get("ts") or row.get("datetime") or "")
        if t is None:
            continue
        try:
            o = float(row["open"])
            h = float(row["high"])
            l = float(row["low"])
            c = float(row["close"])
        except (KeyError, TypeError, ValueError):
            continue
        out.append({"time": t, "open": o, "high": h, "low": l, "close": c})
    dedup = {v["time"]: v for v in out}
    ordered = [dedup[k] for k in sorted(dedup)]
    return ordered[-limit:]


def _velas_desde_json_tf(bloque: dict | None, limit: int) -> list[dict[str, float | int]]:
    if not isinstance(bloque, dict):
        return []
    raw = bloque.get("velas")
    if not isinstance(raw, list) or not raw:
        return []
    out: list[dict[str, float | int]] = []
    for item in raw:
        if isinstance(item, (list, tuple)) and len(item) >= 5:
            t_raw = item[0]
            if t_raw is None:
                continue
            t = int(t_raw // 1000) if int(t_raw) > 10_000_000_000 else int(t_raw)
            out.append({
                "time": t,
                "open": float(item[1]),
                "high": float(item[2]),
                "low": float(item[3]),
                "close": float(item[4]),
            })
        elif isinstance(item, dict) and "time" in item:
            t_raw = int(item["time"])
            t = t_raw // 1000 if t_raw > 10_000_000_000 else t_raw
            out.append({
                "time": t,
                "open": float(item["open"]),
                "high": float(item["high"]),
                "low": float(item["low"]),
                "close": float(item["close"]),
            })
    dedup = {v["time"]: v for v in out}
    ordered = [dedup[k] for k in sorted(dedup)]
    return ordered[-limit:]


def _buscar_csv_fallback(data_dir: Path, simbolo: str, tf: str) -> Path | None:
    s = simbolo.lower()
    t = tf.lower()
    candidatos = [
        data_dir / f"{s}_{t}.csv",
        data_dir / f"{s}_{t}_multi.csv",
        data_dir / f"{s}_{t}_largo.csv",
    ]
    for p in candidatos:
        if p.exists():
            return p
    return None


def cargar_velas(
    data_dir: Path,
    simbolo: str,
    tf: str = "M15",
    velas: int = 250,
) -> tuple[list[dict[str, float | int]], dict[str, Any]]:
    """Carga velas OHLC desde grafico_{simbolo}.json en vivo o fallback CSV/H1."""
    sym = _normalizar_simbolo(simbolo)
    tf_req = _normalizar_tf(tf)
    n = max(50, min(500, int(velas)))

    g_json = _leer_json(data_dir / f"grafico_{sym}.json", None)
    if g_json is None and sym == "BTCUSD":
        g_json = _leer_json(data_dir / "grafico.json", None)

    digitos = int(g_json.get("digitos", DIGITOS_DEFECTO.get(sym, 2))) if isinstance(g_json, dict) else DIGITOS_DEFECTO.get(sym, 2)
    generado = g_json.get("generado") if isinstance(g_json, dict) else None

    if isinstance(g_json, dict) and tf_req in g_json:
        live = _velas_desde_json_tf(g_json.get(tf_req), n)
        if live:
            return live, {
                "simbolo": sym,
                "tf": tf_req,
                "tf_real": tf_req,
                "digitos": digitos,
                "generado": generado,
                "fuente": "vivo_json",
                "aviso": None,
            }

    csv_path = _buscar_csv_fallback(data_dir, sym, tf_req)
    if csv_path is not None:
        hist = _leer_velas_csv(csv_path, n)
        if hist:
            return hist, {
                "simbolo": sym,
                "tf": tf_req,
                "tf_real": tf_req,
                "digitos": digitos,
                "generado": generado,
                "fuente": f"csv:{csv_path.name}",
                "aviso": f"Mostrando histórico local ({csv_path.name}); las velas {tf_req} en vivo aparecerán al reiniciar MESA.",
            }

    if isinstance(g_json, dict):
        for alt in ("H1", "H4", "M15"):
            if alt in g_json:
                live = _velas_desde_json_tf(g_json.get(alt), n)
                if live:
                    return live, {
                        "simbolo": sym,
                        "tf": tf_req,
                        "tf_real": alt,
                        "digitos": digitos,
                        "generado": generado,
                        "fuente": f"vivo_json_{alt}",
                        "aviso": f"{tf_req} en vivo se activa al reiniciar MESA; mostrando {alt} en vivo.",
                    }

    return [], {
        "simbolo": sym,
        "tf": tf_req,
        "tf_real": tf_req,
        "digitos": digitos,
        "generado": generado,
        "fuente": "sin_datos",
        "aviso": f"Sin velas disponibles para {sym} {tf_req}.",
    }


def _ema_serie(closes: list[float], periodo: int) -> list[float | None]:
    n = len(closes)
    if n == 0 or periodo <= 0:
        return []
    out: list[float | None] = [None] * n
    if n < periodo:
        k = 2.0 / (periodo + 1.0)
        val = closes[0]
        out[0] = val
        for i in range(1, n):
            val = closes[i] * k + val * (1.0 - k)
            out[i] = val
        return out
    sma = sum(closes[:periodo]) / periodo
    out[periodo - 1] = sma
    k = 2.0 / (periodo + 1.0)
    val = sma
    for i in range(periodo, n):
        val = closes[i] * k + val * (1.0 - k)
        out[i] = val
    return out


def calcular_atr(velas: list[dict[str, float | int]], periodo: int = 14) -> list[float]:
    n = len(velas)
    if n == 0:
        return []
    trs: list[float] = []
    for i, v in enumerate(velas):
        h, l = float(v["high"]), float(v["low"])
        if i == 0:
            trs.append(max(h - l, 1e-9))
        else:
            pc = float(velas[i - 1]["close"])
            trs.append(max(h - l, abs(h - pc), abs(l - pc), 1e-9))
    atrs: list[float] = [0.0] * n
    win = min(periodo, n)
    cur = sum(trs[:win]) / win
    for i in range(n):
        if i < win:
            cur = sum(trs[: i + 1]) / (i + 1)
        else:
            cur = (cur * (periodo - 1) + trs[i]) / periodo
        atrs[i] = cur
    return atrs


def calcular_indicadores(
    velas: list[dict[str, float | int]],
    digitos: int = 2,
    donchian_n: int = 20,
) -> dict[str, list[dict[str, float | int]]]:
    closes = [float(v["close"]) for v in velas]
    highs = [float(v["high"]) for v in velas]
    lows = [float(v["low"]) for v in velas]
    times = [int(v["time"]) for v in velas]

    def _pack(vals: list[float | None]) -> list[dict[str, float | int]]:
        res = []
        for t, val in zip(times, vals):
            if val is not None:
                res.append({"time": t, "value": round(val, digitos)})
        return res

    d_hi: list[float | None] = [None] * len(velas)
    d_lo: list[float | None] = [None] * len(velas)
    for i in range(len(velas)):
        ini = max(0, i - donchian_n + 1)
        if i >= min(donchian_n - 1, 5):
            d_hi[i] = max(highs[ini : i + 1])
            d_lo[i] = min(lows[ini : i + 1])

    return {
        "ema20": _pack(_ema_serie(closes, 20)),
        "ema50": _pack(_ema_serie(closes, 50)),
        "ema80": _pack(_ema_serie(closes, 80)),
        "ema200": _pack(_ema_serie(closes, 200)),
        "donchian_hi": _pack(d_hi),
        "donchian_lo": _pack(d_lo),
    }


def detectar_swings(
    velas: list[dict[str, float | int]],
    atrs: list[float],
    pivot_len: int = 3,
    min_atr_mult: float = 0.35,
    digitos: int = 2,
) -> list[dict[str, Any]]:
    """Detecta Swings High / Swings Low confirmados (sin repaint) y etiqueta HH/HL/LH/LL."""
    n = len(velas)
    L = max(2, int(pivot_len))
    if n < L * 2 + 3:
        return []

    raw: list[dict[str, Any]] = []
    for pv in range(L, n - L):
        h_pv = float(velas[pv]["high"])
        l_pv = float(velas[pv]["low"])
        is_hi = True
        is_lo = True
        for j in range(1, L + 1):
            if h_pv <= float(velas[pv - j]["high"]) or h_pv < float(velas[pv + j]["high"]):
                is_hi = False
            if l_pv >= float(velas[pv - j]["low"]) or l_pv > float(velas[pv + j]["low"]):
                is_lo = False
        if is_hi:
            raw.append({"idx": pv, "time": int(velas[pv]["time"]), "price": round(h_pv, digitos), "kind": "SH"})
        if is_lo:
            raw.append({"idx": pv, "time": int(velas[pv]["time"]), "price": round(l_pv, digitos), "kind": "SL"})

    filtrados: list[dict[str, Any]] = []
    for sw in raw:
        atr_here = atrs[sw["idx"]] if sw["idx"] < len(atrs) else 0.0
        min_move = atr_here * min_atr_mult
        if not filtrados:
            filtrados.append(sw)
            continue
        prev = filtrados[-1]
        if prev["kind"] == sw["kind"]:
            if sw["kind"] == "SH" and sw["price"] >= prev["price"]:
                filtrados[-1] = sw
            elif sw["kind"] == "SL" and sw["price"] <= prev["price"]:
                filtrados[-1] = sw
        else:
            if abs(sw["price"] - prev["price"]) >= min_move:
                filtrados.append(sw)

    last_sh: float | None = None
    last_sl: float | None = None
    for sw in filtrados:
        if sw["kind"] == "SH":
            sw["tag"] = "SH" if last_sh is None else ("HH" if sw["price"] > last_sh else "LH")
            last_sh = sw["price"]
        else:
            sw["tag"] = "SL" if last_sl is None else ("HL" if sw["price"] > last_sl else "LL")
            last_sl = sw["price"]

    return filtrados


def detectar_bos_choch(
    velas: list[dict[str, float | int]],
    swings: list[dict[str, Any]],
    pivot_len: int = 3,
    digitos: int = 2,
) -> tuple[list[dict[str, Any]], int]:
    """Detecta eventos BOS y CHoCH por cierre de vela (inspirado en GOLD_NEXUS DrawTVStructure)."""
    n = len(velas)
    if n < 10 or not swings:
        return [], 0

    L = max(2, int(pivot_len))
    confirmados_en: dict[int, list[dict[str, Any]]] = {}
    for sw in swings:
        c_idx = sw["idx"] + L
        if c_idx < n:
            confirmados_en.setdefault(c_idx, []).append(sw)

    hi_sw: dict[str, Any] | None = None
    lo_sw: dict[str, Any] | None = None
    hi_broken = True
    lo_broken = True
    trend = 0
    eventos: list[dict[str, Any]] = []

    for k in range(n):
        for sw in confirmados_en.get(k, ()):
            if sw["kind"] == "SH":
                hi_sw = sw
                hi_broken = False
            else:
                lo_sw = sw
                lo_broken = False

        c = float(velas[k]["close"])
        t_k = int(velas[k]["time"])

        if not hi_broken and hi_sw is not None and c > hi_sw["price"]:
            hi_broken = True
            tipo = "CHoCH" if trend < 0 else "BOS"
            trend = 1
            eventos.append({
                "tipo": tipo,
                "dir": 1,
                "price": round(float(hi_sw["price"]), digitos),
                "t1": int(hi_sw["time"]),
                "t2": t_k,
                "idx_swing": int(hi_sw["idx"]),
                "idx_rotura": k,
                "label": f"{tipo} ▲",
            })

        if not lo_broken and lo_sw is not None and c < lo_sw["price"]:
            lo_broken = True
            tipo = "CHoCH" if trend > 0 else "BOS"
            trend = -1
            eventos.append({
                "tipo": tipo,
                "dir": -1,
                "price": round(float(lo_sw["price"]), digitos),
                "t1": int(lo_sw["time"]),
                "t2": t_k,
                "idx_swing": int(lo_sw["idx"]),
                "idx_rotura": k,
                "label": f"{tipo} ▼",
            })

    return eventos, trend


def calcular_lineas_tendencia(
    velas: list[dict[str, float | int]],
    swings: list[dict[str, Any]],
    tf: str = "M15",
    digitos: int = 2,
) -> list[dict[str, Any]]:
    """Construye líneas de tendencia dinámicas (alcista y bajista) proyectadas hacia adelante."""
    n = len(velas)
    if n < 15 or len(swings) < 2:
        return []

    step_s = TF_SEGUNDOS.get(tf, 900)
    if n >= 2:
        dt_real = int(velas[-1]["time"]) - int(velas[-2]["time"])
        if dt_real > 0:
            step_s = dt_real
    proj_bars = 10
    last_idx = n - 1
    t_proj = int(velas[-1]["time"]) + step_s * proj_bars

    def _mejor_linea(candidatos: list[dict[str, Any]], es_alcista: bool) -> dict[str, Any] | None:
        pts = candidatos[-8:]
        if len(pts) < 2:
            return None
        mejor = None
        mejor_score = -1e18
        for i in range(len(pts) - 1):
            for j in range(i + 1, len(pts)):
                a, b = pts[i], pts[j]
                dx = b["idx"] - a["idx"]
                if dx < 4:
                    continue
                slope = (b["price"] - a["price"]) / dx
                if es_alcista and slope <= 0:
                    continue
                if not es_alcista and slope >= 0:
                    continue
                violaciones = 0
                for k in range(a["idx"] + 1, n):
                    line_p = a["price"] + slope * (k - a["idx"])
                    close_k = float(velas[k]["close"])
                    if es_alcista and close_k < line_p:
                        violaciones += 1
                    elif not es_alcista and close_k > line_p:
                        violaciones += 1
                recencia = b["idx"] / max(1, n)
                amplitud = min(dx, 80) / 80.0
                score = recencia * 4.0 + amplitud * 2.0 - violaciones * 1.5
                if score > mejor_score:
                    mejor_score = score
                    p_actual = a["price"] + slope * (last_idx - a["idx"])
                    p_proj = a["price"] + slope * (last_idx + proj_bars - a["idx"])
                    mejor = {
                        "dir": 1 if es_alcista else -1,
                        "t1": int(a["time"]),
                        "p1": round(float(a["price"]), digitos),
                        "t2": int(b["time"]),
                        "p2": round(float(b["price"]), digitos),
                        "t_proj": t_proj,
                        "p_proj": round(float(p_proj), digitos),
                        "p_actual": round(float(p_actual), digitos),
                        "violaciones": violaciones,
                        "label": "Tendencia alcista" if es_alcista else "Tendencia bajista",
                    }
        return mejor

    shs = [s for s in swings if s["kind"] == "SH"]
    sls = [s for s in swings if s["kind"] == "SL"]
    out: list[dict[str, Any]] = []
    up = _mejor_linea(sls, es_alcista=True)
    dn = _mejor_linea(shs, es_alcista=False)
    if up is not None:
        out.append(up)
    if dn is not None:
        out.append(dn)
    return out


def detectar_zonas_y_liquidez(
    velas: list[dict[str, float | int]],
    swings: list[dict[str, Any]],
    eventos: list[dict[str, Any]],
    atrs: list[float],
    digitos: int = 2,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Detecta Order Blocks (OB), Fair Value Gaps (FVG) y Liquidez (EQH BSL / EQL SSL)."""
    n = len(velas)
    if n < 5:
        return [], []
    t_fin = int(velas[-1]["time"])
    zonas: list[dict[str, Any]] = []

    vistos_ob: set[int] = set()
    for ev in eventos[-8:]:
        k_rot = int(ev["idx_rotura"])
        dir_ev = int(ev["dir"])
        ob_idx = None
        for i in range(k_rot - 1, max(0, k_rot - 14), -1):
            o, c = float(velas[i]["open"]), float(velas[i]["close"])
            if dir_ev > 0 and c < o:
                ob_idx = i
                break
            if dir_ev < 0 and c > o:
                ob_idx = i
                break
        if ob_idx is None or ob_idx in vistos_ob:
            continue
        vistos_ob.add(ob_idx)
        hi = float(velas[ob_idx]["high"])
        lo = float(velas[ob_idx]["low"])
        rng = max(hi - lo, 1e-9)
        pen = 0.0
        for j in range(ob_idx + 1, n):
            if dir_ev > 0:
                if float(velas[j]["low"]) < hi:
                    pen = max(pen, min(1.0, (hi - float(velas[j]["low"])) / rng))
            else:
                if float(velas[j]["high"]) > lo:
                    pen = max(pen, min(1.0, (float(velas[j]["high"]) - lo) / rng))
        mit_pct = int(round(pen * 100))
        estado = "mitigado" if mit_pct >= 95 else ("parcial" if mit_pct > 0 else "fresco")
        zonas.append({
            "tipo": "OB",
            "dir": dir_ev,
            "hi": round(hi, digitos),
            "lo": round(lo, digitos),
            "t1": int(velas[ob_idx]["time"]),
            "t2": t_fin,
            "mitigado_pct": mit_pct,
            "estado": estado,
            "label": f"{'OB Demanda' if dir_ev > 0 else 'OB Oferta'} · {mit_pct}%",
        })

    obs_activos = [z for z in zonas if z["estado"] != "mitigado"][-4:]
    if len(obs_activos) < 2:
        obs_activos = zonas[-4:]

    fvgs: list[dict[str, Any]] = []
    for i in range(2, n):
        atr_i = atrs[i] if i < len(atrs) else 0.0
        min_gap = atr_i * 0.25
        gap_up = float(velas[i]["low"]) - float(velas[i - 2]["high"])
        if gap_up >= min_gap and gap_up > 0:
            hi, lo = float(velas[i]["low"]), float(velas[i - 2]["high"])
            pen = 0.0
            for j in range(i + 1, n):
                if float(velas[j]["low"]) < hi:
                    pen = max(pen, min(1.0, (hi - float(velas[j]["low"])) / max(hi - lo, 1e-9)))
            mit_pct = int(round(pen * 100))
            if mit_pct < 95:
                fvgs.append({
                    "tipo": "FVG",
                    "dir": 1,
                    "hi": round(hi, digitos),
                    "lo": round(lo, digitos),
                    "t1": int(velas[i - 1]["time"]),
                    "t2": t_fin,
                    "mitigado_pct": mit_pct,
                    "estado": "parcial" if mit_pct > 0 else "fresco",
                    "label": f"FVG Alcista · {mit_pct}%",
                })
        gap_dn = float(velas[i - 2]["low"]) - float(velas[i]["high"])
        if gap_dn >= min_gap and gap_dn > 0:
            hi, lo = float(velas[i - 2]["low"]), float(velas[i]["high"])
            pen = 0.0
            for j in range(i + 1, n):
                if float(velas[j]["high"]) > lo:
                    pen = max(pen, min(1.0, (float(velas[j]["high"]) - lo) / max(hi - lo, 1e-9)))
            mit_pct = int(round(pen * 100))
            if mit_pct < 95:
                fvgs.append({
                    "tipo": "FVG",
                    "dir": -1,
                    "hi": round(hi, digitos),
                    "lo": round(lo, digitos),
                    "t1": int(velas[i - 1]["time"]),
                    "t2": t_fin,
                    "mitigado_pct": mit_pct,
                    "estado": "parcial" if mit_pct > 0 else "fresco",
                    "label": f"FVG Bajista · {mit_pct}%",
                })

    zonas_out = obs_activos + fvgs[-4:]

    liquidez: list[dict[str, Any]] = []
    atr_last = atrs[-1] if atrs else 0.0
    tol = atr_last * 0.30

    shs = [s for s in swings if s["kind"] == "SH"][-8:]
    for i in range(len(shs) - 1, 0, -1):
        for j in range(i - 1, -1, -1):
            if abs(shs[i]["price"] - shs[j]["price"]) <= tol:
                p_eq = round((shs[i]["price"] + shs[j]["price"]) / 2.0, digitos)
                liquidez.append({
                    "tipo": "EQH",
                    "dir": 1,
                    "price": p_eq,
                    "t1": int(shs[j]["time"]),
                    "t2": t_fin,
                    "label": "EQH · BSL $$$",
                })
                break
        if len(liquidez) >= 2:
            break

    sls = [s for s in swings if s["kind"] == "SL"][-8:]
    eql_count = 0
    for i in range(len(sls) - 1, 0, -1):
        for j in range(i - 1, -1, -1):
            if abs(sls[i]["price"] - sls[j]["price"]) <= tol:
                p_eq = round((sls[i]["price"] + sls[j]["price"]) / 2.0, digitos)
                liquidez.append({
                    "tipo": "EQL",
                    "dir": -1,
                    "price": p_eq,
                    "t1": int(sls[j]["time"]),
                    "t2": t_fin,
                    "label": "EQL · SSL $$$",
                })
                eql_count += 1
                break
        if eql_count >= 2:
            break

    return zonas_out, liquidez


def _extraer_contexto_mesa(data_dir: Path, simbolo: str, digitos: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Lee posiciones abiertas y contexto del instrumento desde panel.json / vivo.json."""
    panel = _leer_json(data_dir / "panel.json", {}) or {}
    vivo = _leer_json(data_dir / "vivo.json", {}) or {}

    operaciones: list[dict[str, Any]] = []
    pnl_sym = 0.0
    for pos in panel.get("posiciones") or []:
        if str(pos.get("simbolo", "")).lower() != simbolo.lower():
            continue
        lado = str(pos.get("lado", "")).upper()
        entry = float(pos.get("precio") or 0.0)
        sl = float(pos.get("sl") or 0.0)
        tp = float(pos.get("tp") or 0.0)
        pnl = float(pos.get("pnl") or 0.0)
        pnl_sym += pnl
        rr = None
        if entry > 0 and sl > 0 and tp > 0 and abs(entry - sl) > 0:
            rr = round(abs(tp - entry) / abs(entry - sl), 2)
        be_activo = False
        if entry > 0 and sl > 0:
            if "COMPRA" in lado or "BUY" in lado:
                be_activo = sl >= entry
            elif "VENTA" in lado or "SELL" in lado:
                be_activo = sl <= entry
        operaciones.append({
            "ticket": pos.get("ticket"),
            "simbolo": simbolo,
            "lado": lado,
            "volumen": pos.get("volumen"),
            "entry": round(entry, digitos),
            "sl": round(sl, digitos) if sl > 0 else None,
            "tp": round(tp, digitos) if tp > 0 else None,
            "pnl": round(pnl, 2),
            "rr": rr,
            "be_activo": be_activo,
        })

    ficha = None
    for inst in panel.get("instrumentos") or []:
        if isinstance(inst, dict) and str(inst.get("simbolo", "")).lower() == simbolo.lower():
            ficha = inst
            break

    ultimo = (ficha or {}).get("ultimo") or {}
    ctx = {
        "estrategia": (ficha or {}).get("estrategia") or "—",
        "estado_estrategia": (ficha or {}).get("estado_estrategia") or "—",
        "estado_senal": ultimo.get("accion") or "ESPERAR",
        "motivo_senal": ultimo.get("motivo_ejecucion") or "",
        "confianza": ultimo.get("confianza"),
        "bid": panel.get("bid") if str(panel.get("simbolo", "")).lower() == simbolo.lower() else None,
        "ask": panel.get("ask") if str(panel.get("simbolo", "")).lower() == simbolo.lower() else None,
        "spread": panel.get("spread") if str(panel.get("simbolo", "")).lower() == simbolo.lower() else None,
        "regimen": (ficha or {}).get("regimen") or vivo.get("regimen") or "—",
        "pnl_flotante": round(pnl_sym, 2) if operaciones else None,
        "posiciones_count": len(operaciones),
        "mt5_ok": bool(panel.get("mt5_ok")),
    }
    return operaciones, ctx


def _sesgo_rapido(velas: list[dict[str, float | int]]) -> str:
    if len(velas) < 25:
        return "NEUTRO"
    closes = [float(v["close"]) for v in velas]
    e20 = _ema_serie(closes, 20)[-1]
    e50 = _ema_serie(closes, 50)[-1]
    if e20 is None or e50 is None:
        return "NEUTRO"
    c = closes[-1]
    if c > e20 > e50:
        return "ALCISTA"
    if c < e20 < e50:
        return "BAJISTA"
    return "TRANSICIÓN"


def construir_analisis_grafico(
    data_dir: Path,
    simbolo: str = "BTCUSD",
    tf: str = "M15",
    velas: int = 250,
) -> dict[str, Any]:
    """Punto de entrada principal para GET /api/grafico?simbolo=...&tf=...&velas=..."""
    candles, meta = cargar_velas(data_dir, simbolo=simbolo, tf=tf, velas=velas)
    sym = meta["simbolo"]
    dg = int(meta["digitos"])
    tf_real = meta["tf_real"]

    operaciones, ctx = _extraer_contexto_mesa(data_dir, sym, dg)
    if not candles:
        return {
            **meta,
            "velas": [],
            "swings": [],
            "eventos": [],
            "tendencias": [],
            "zonas": [],
            "liquidez": [],
            "indicadores": {},
            "operaciones": operaciones,
            "hud": {
                "precio": None,
                "cambio_pct": None,
                "atr": None,
                "atr_pct": None,
                "estructura": "SIN DATOS",
                "ultimo_evento": None,
                "sesgo_h1": "—",
                "sesgo_m15": "—",
                **ctx,
                "velas_count": 0,
            },
        }

    atrs = calcular_atr(candles, periodo=14)
    indicadores = calcular_indicadores(candles, digitos=dg, donchian_n=20)
    swings = detectar_swings(candles, atrs, pivot_len=3, min_atr_mult=0.35, digitos=dg)
    eventos, trend = detectar_bos_choch(candles, swings, pivot_len=3, digitos=dg)
    tendencias = calcular_lineas_tendencia(candles, swings, tf=tf_real, digitos=dg)
    zonas, liquidez = detectar_zonas_y_liquidez(candles, swings, eventos, atrs, digitos=dg)

    precio = round(float(candles[-1]["close"]), dg)
    precio_ini = float(candles[0]["open"])
    cambio_pct = round(((precio - precio_ini) / precio_ini) * 100.0, 2) if precio_ini > 0 else 0.0
    atr_last = round(atrs[-1], dg) if atrs else 0.0
    atr_pct = round((atr_last / precio) * 100.0, 2) if precio > 0 else 0.0

    sesgo_tf_actual = _sesgo_rapido(candles)
    sesgo_h1 = sesgo_tf_actual if tf_real == "H1" else _sesgo_rapido(cargar_velas(data_dir, sym, "H1", 80)[0])
    sesgo_m15 = sesgo_tf_actual if tf_real == "M15" else _sesgo_rapido(cargar_velas(data_dir, sym, "M15", 80)[0])

    estructura_txt = "ALCISTA" if trend > 0 else ("BAJISTA" if trend < 0 else "RANGO")
    ultimo_ev = eventos[-1] if eventos else None

    return {
        **meta,
        "velas": candles,
        "swings": swings[-36:],
        "eventos": eventos[-12:],
        "tendencias": tendencias,
        "zonas": zonas,
        "liquidez": liquidez,
        "indicadores": indicadores,
        "operaciones": operaciones,
        "hud": {
            "precio": precio,
            "cambio_pct": cambio_pct,
            "atr": atr_last,
            "atr_pct": atr_pct,
            "estructura": estructura_txt,
            "ultimo_evento": (
                {
                    "tipo": ultimo_ev["tipo"],
                    "dir": ultimo_ev["dir"],
                    "price": ultimo_ev["price"],
                    "label": ultimo_ev["label"],
                }
                if ultimo_ev
                else None
            ),
            "sesgo_h1": sesgo_h1,
            "sesgo_m15": sesgo_m15,
            **ctx,
            "velas_count": len(candles),
        },
    }
