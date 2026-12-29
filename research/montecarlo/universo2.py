"""Universo, segunda vuelta: con el criterio de CARTERA, no el de estrategia suelta.

Por que se repite. El estudio original (8-dic) probo 14 candidatos y no admitio ninguno. El unico
que paso los filtros duros, JP225, se descarto porque «diluye la cartera»: bajaba el R MEDIO de
0,607 a 0,559. Pero el R medio baja mecanicamente al añadir operaciones, y lo que paga la cuenta es
el R TOTAL al año contra la caida que hay que aguantar para conseguirlo:

    sin JP225   131 ops/año x +0,607 = +79,5 R/año   caida 39,7 R   ->  2,00 R por unidad de caida
    con JP225   161 ops/año x +0,559 = +90,0 R/año   caida 39,9 R   ->  2,26 R por unidad de caida

Es decir: se le aplico a un COMPONENTE DE CARTERA un criterio pensado para una estrategia suelta.
Aqui se mide lo que corresponde — cuanto mejora o empeora la cartera entera al añadir el candidato —
sin aflojar ninguno de los filtros duros que si eran correctos.

Reglas pre-registradas, fijadas ANTES de mirar ningun resultado:
  · canal 200 para TODOS los candidatos. No se prueban varios canales y se elige el mejor: eso es
    ajustar, y multiplica las pruebas. 200 es el canal con el que la familia paso el protocolo.
  · minimo 8 años y 100 operaciones.
  · t >= 2,0 y R medio > 0 en el propio instrumento.
  · percentil >= 95 contra 400 carteras de entradas AL AZAR en el mismo regimen alcista.
  · Benjamini-Hochberg con q = 0,10 sobre TODOS los candidatos probados, para que probar muchos no
    regale un falso positivo.
  · y el criterio nuevo: la cartera con el candidato tiene que subir su R por unidad de caida.

Uso:  python -m research.montecarlo.universo2 descargar   # baja el H1 de MT5 a data/universo/
      python -m research.montecarlo.universo2             # mide
"""
from __future__ import annotations

import sys
from pathlib import Path

# La consola de Windows es cp1252 y revienta con cualquier acento o flecha. Se fuerza UTF-8 aqui,
# no en la linea de comandos, para que el script sirva igual lanzado a mano o en segundo plano.
# `reconfigure` y no `TextIOWrapper(sys.stdout.buffer)`: envolver el mismo buffer dos veces lo cierra
# cuando el primer envoltorio se recoge, y el segundo script que importe este modulo se queda sin
# salida con un «I/O operation on closed file».
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except (AttributeError, ValueError):
    pass

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.montecarlo.base import carga, operaciones, senal   # noqa: E402

CACHE = ROOT / "data" / "universo"
CANAL_CANDIDATOS = 200
ANIOS_MIN, N_MIN, T_MIN, PCT_MIN, Q_BH = 8.0, 100, 2.0, 95.0, 0.10
N_AZAR, SEMILLA = 400, 20261212

# La cartera que ya opera, con el canal de cada uno
BASE = {"BTCUSD": 200, "ETHUSD": 150, "XAUUSD": 200, "NAS100": 150}
NOMBRE = {"XAUUSD": "GOLD", "NAS100": "US100Cash"}


# ----------------------------------------------------------------- datos
def descargar(min_anios=ANIOS_MIN) -> int:
    """Baja el H1 de todo lo que no sea una accion suelta y tenga historia suficiente."""
    from datetime import datetime, timedelta, timezone

    from mesa.config import load_settings
    from mesa.mt5_client import MT5

    CACHE.mkdir(parents=True, exist_ok=True)
    s = load_settings()
    mt = MT5(s)
    mt.conectar()
    m5 = mt.mt5
    grupos = ("Derivatives", "Cryptocurrencies", "Forex", "Thematic Indices", "ETF Derivatives")
    cand = [x for x in (m5.symbols_get() or []) if x.path.split("\\")[0] in grupos]
    print(f"{len(cand)} simbolos fuera de acciones sueltas; se queda el que tenga {min_anios:g}+ años de H1\n")
    n = 0
    for x in sorted(cand, key=lambda y: y.name):
        f = CACHE / f"{x.name}.csv"
        if f.exists():
            n += 1
            continue
        if not m5.symbol_select(x.name, True):
            continue
        # Filtro barato ANTES de bajar nada: una sola vela pedida desde hace `min_anios`. Si el
        # broker no tiene nada tan antiguo, el simbolo no puede cumplir el minimo y se descarta con
        # una llamada en vez de con seis. Sin esto la descarga tardaba horas: bajaba el historial
        # completo de los 262 para luego tirar la mayoria.
        corte = datetime.now(timezone.utc) - timedelta(days=min_anios * 365.25)
        sonda = m5.copy_rates_from(x.name, m5.TIMEFRAME_H1, corte, 1)
        if sonda is None or len(sonda) == 0:
            continue
        t_sonda = datetime.fromtimestamp(int(sonda[0]["time"]), tz=timezone.utc)
        if (t_sonda - corte).days > 120:          # su historia empieza despues del corte
            continue
        # MT5 devuelve vacio (no error) si se piden demasiadas velas de golpe: se baja por tramos
        trozos, desde = [], 0
        while desde < 120_000:
            r = m5.copy_rates_from_pos(x.name, m5.TIMEFRAME_H1, desde, 20_000)
            if r is None or len(r) == 0:
                break
            trozos.append(pd.DataFrame(r))
            if len(r) < 20_000:
                break
            desde += 20_000
        if not trozos:
            continue
        d = pd.concat(trozos).drop_duplicates(subset="time").sort_values("time")
        anios = (d.time.iloc[-1] - d.time.iloc[0]) / (365.25 * 86400)
        if anios < min_anios or len(d) < 20_000:
            continue
        d["spread"] = d.get("spread", 0)
        d.to_csv(f, index=False)
        n += 1
        print(f"  {x.name:16} {len(d):>7,} velas · {anios:4.1f} años · "
              f"{datetime.fromtimestamp(int(d.time.iloc[0]), tz=timezone.utc):%Y-%m-%d} →")
    mt.cerrar_conexion()
    print(f"\n{n} instrumentos en {CACHE}")
    return 0


ESPECS = CACHE / "_especificaciones.json"


def guardar_especificaciones() -> int:
    """El `point` de cada simbolo, que hace falta para convertir el spread a precio.

    La columna `spread` de copy_rates viene en PUNTOS del broker, no en precio: es la trampa que ya
    esta documentada en PUNTOS-EN-COMUN. Sin el `point` correcto, el coste de operar sale mal por
    ordenes de magnitud y un instrumento puede pasar o fallar el filtro por un error de unidades.
    """
    import json

    from mesa.config import load_settings
    from mesa.mt5_client import MT5

    mt = MT5(load_settings())
    mt.conectar()
    out = {}
    for f in sorted(CACHE.glob("*.csv")):
        i = mt.mt5.symbol_info(f.stem)
        if i is not None:
            out[f.stem] = {"point": i.point, "digits": i.digits, "spread_actual": i.spread}
    mt.cerrar_conexion()
    ESPECS.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"{len(out)} especificaciones en {ESPECS}")
    return 0


def _punto(sym: str) -> float | None:
    import json
    if not ESPECS.exists():
        return None
    try:
        return json.loads(ESPECS.read_text(encoding="utf-8")).get(sym, {}).get("point")
    except Exception:
        return None


def carga_cache(sym: str) -> pd.DataFrame:
    d = pd.read_csv(CACHE / f"{sym}.csv")
    d["time"] = pd.to_datetime(d.time, unit="s")
    d = d.set_index("time")
    h, l, c = d.high, d.low, d.close
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(14).mean()
    d["ema200"] = c.ewm(span=200, adjust=False).mean()
    punto = _punto(sym)
    if punto is None:
        raise RuntimeError(f"falta el `point` de {sym}: ejecuta `universo2 especificaciones`")
    sp = pd.to_numeric(d.get("spread", 0), errors="coerce").fillna(0) * punto
    # Si el historico no trae spread (0 en todas las velas), no se asume que operar es gratis: se usa
    # el spread ACTUAL del broker como cota, que es lo mas conservador que se puede saber hoy.
    if (sp <= 0).all():
        import json
        act = json.loads(ESPECS.read_text(encoding="utf-8")).get(sym, {}).get("spread_actual", 0)
        sp = pd.Series(float(act) * punto, index=d.index)
    d["spread"] = sp
    return d.dropna(subset=["atr", "ema200"])


# ----------------------------------------------------------------- medidas
def caida(r: np.ndarray) -> float:
    eq = np.cumsum(r)
    return float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())


def t_stat(r: np.ndarray) -> float:
    if len(r) < 2 or not r.std(ddof=1):
        return 0.0
    return float(r.mean() / (r.std(ddof=1) / np.sqrt(len(r))))


def p_de_t(t: float, n: int) -> float:
    """p a una cola; normal es suficiente con n en los cientos."""
    from math import erfc, sqrt
    return 0.5 * erfc(t / sqrt(2)) if n > 1 else 1.0


def contra_azar(d: pd.DataFrame, n_ops: int, r_real: float, semilla=SEMILLA) -> tuple[float, float]:
    """Percentil contra N carteras que entran AL AZAR en el mismo regimen alcista."""
    rng = np.random.default_rng(semilla)
    reg = (d.close > d.ema200).to_numpy()
    atr = d.atr.to_numpy()
    validas = np.flatnonzero(reg[:-1] & (atr[:-1] > 0)) + 1
    if len(validas) < n_ops:
        return float("nan"), float("nan")
    medias = []
    for _ in range(N_AZAR):
        falsos = np.zeros(len(d), dtype=int)
        falsos[rng.choice(validas, size=n_ops, replace=False) - 1] = 1
        t = operaciones(d, falsos, 1.5, 6.0, 120)
        if len(t):
            medias.append(t.r.mean())
    if not medias:
        return float("nan"), float("nan")
    m = np.array(medias)
    return float((m < r_real).mean() * 100), float(m.mean())


# ----------------------------------------------------------------- cartera
def ops_base() -> tuple[pd.DataFrame, pd.Timestamp]:
    """Operaciones de los cuatro que ya operan, RECORTADAS a la epoca en que existen los cuatro.

    Esto importa mas de lo que parece. GOLD tiene 25 años de historia y ETHUSD 10; si se suman sus
    operaciones enteras, los primeros quince años son una «cartera» de un solo instrumento y la caida
    que sale de ahi no es la de una cartera de cuatro. Medido asi daba 24,4 años, 63 ops/año y una
    caida de 34,7 R, cuando la cartera real son 9,9 años, 131 ops/año y 39,7 R.

    Se recorta al comienzo del mas joven. Un candidato se compara SIEMPRE en esa misma ventana.
    """
    partes, inicios = [], []
    for sym, n in BASE.items():
        d = carga(sym, "H1")
        t = operaciones(d, senal(d, n), 1.5, 6.0, 120)
        t["sym"] = NOMBRE.get(sym, sym)
        partes.append(t)
        inicios.append(d.index[0])
    desde = max(inicios)
    todas = pd.concat(partes, ignore_index=True)
    return todas[todas.t_ent >= desde].sort_values("t_sal").reset_index(drop=True), desde


def metricas_cartera(t: pd.DataFrame) -> dict:
    """R al año y caida de la cartera, con la curva ORDENADA POR FECHA DE SALIDA."""
    t = t.sort_values("t_sal")
    r = t.r.to_numpy()
    anios = (t.t_sal.iloc[-1] - t.t_sal.iloc[0]).days / 365.25
    dd = caida(r)
    return {"n": len(r), "anios": anios, "ops_anio": len(r) / anios, "r_medio": r.mean(),
            "r_anio": r.sum() / anios, "caida": dd, "r_por_caida": (r.sum() / anios) / max(dd, 1e-9)}


def main(argv) -> int:
    if argv and argv[0] == "descargar":
        descargar()
        return guardar_especificaciones()
    if argv and argv[0] == "especificaciones":
        return guardar_especificaciones()
    if not CACHE.exists():
        print("Faltan los datos. Primero: python -m research.montecarlo.universo2 descargar")
        return 1

    base, desde = ops_base()
    mb = metricas_cartera(base)
    ya = {NOMBRE.get(k, k) for k in BASE}
    print("=" * 112)
    print("CARTERA ACTUAL (los cuatro que ya operan, curva ordenada por fecha de salida)")
    print("=" * 112)
    print(f"  desde {desde:%Y-%m-%d}, que es cuando existen los cuatro")
    print(f"  {mb['n']} ops en {mb['anios']:.1f} años · {mb['ops_anio']:.0f} ops/año · "
          f"R medio {mb['r_medio']:+.3f} · {mb['r_anio']:+.1f} R/año · caída {mb['caida']:.1f} R · "
          f"R por caída {mb['r_por_caida']:.2f}")

    archivos = sorted(CACHE.glob("*.csv"))
    print(f"\n{len(archivos)} candidatos en {CACHE}\n")
    print("=" * 112)
    print(f"PASO 1 · FILTROS DUROS por instrumento  (canal {CANAL_CANDIDATOS} para todos, sin elegir)")
    print("=" * 112)
    print(f"{'símbolo':14} {'años':>5} {'ops':>5} {'PF':>5} {'R medio':>8} {'t':>6} {'caída':>7}  motivo")

    pasan, todos_t = [], []
    for f in archivos:
        sym = f.stem
        if sym in ya or sym in BASE:
            continue
        try:
            d = carga_cache(sym)
        except Exception as e:
            print(f"{sym:14} {'':>5} sin datos usables ({str(e)[:40]})")
            continue
        anios = (d.index[-1] - d.index[0]).days / 365.25
        t = operaciones(d, senal(d, CANAL_CANDIDATOS), 1.5, 6.0, 120)
        if not len(t):
            continue
        r = t.r.to_numpy()
        tt = t_stat(r)
        todos_t.append((sym, tt, len(r)))
        g, p = r[r > 0].sum(), -r[r < 0].sum()
        motivo = []
        if anios < ANIOS_MIN:
            motivo.append(f"{anios:.1f} años")
        if len(r) < N_MIN:
            motivo.append(f"n={len(r)}")
        if r.mean() <= 0:
            motivo.append("R medio ≤ 0")
        if tt < T_MIN:
            motivo.append(f"t {tt:+.2f}")
        est = "pasa" if not motivo else " · ".join(motivo)
        print(f"{sym:14} {anios:>5.1f} {len(r):>5} {g/p if p else 99:>5.2f} {r.mean():>+8.3f} "
              f"{tt:>+6.2f} {caida(r):>7.1f}  {est}")
        if not motivo:
            pasan.append((sym, d, t, tt))

    if not pasan:
        print("\nNinguno pasa los filtros duros. El universo sigue cerrado.")
        return 0

    print("\n" + "=" * 112)
    print(f"PASO 2 · CONTRA EL AZAR  ({N_AZAR} carteras de entradas aleatorias en el mismo régimen)")
    print("=" * 112)
    print(f"{'símbolo':14} {'R medio':>9} {'azar':>9} {'percentil':>11}  veredicto")
    sobreviven = []
    for sym, d, t, tt in pasan:
        r = t.r.to_numpy()
        pct, azar = contra_azar(d, len(r), r.mean())
        ok = pct >= PCT_MIN
        print(f"{sym:14} {r.mean():>+9.3f} {azar:>+9.3f} {pct:>10.1f} %  "
              f"{'pasa' if ok else f'< {PCT_MIN:.0f} %: NO'}")
        if ok:
            sobreviven.append((sym, d, t, tt))

    print("\n" + "=" * 112)
    print(f"PASO 3 · BENJAMINI-HOCHBERG (q = {Q_BH})  sobre los {len(todos_t)} candidatos probados")
    print("=" * 112)
    orden = sorted(((p_de_t(tt, n), sym, tt) for sym, tt, n in todos_t))
    umbral_bh, k_max = 0.0, 0
    for i, (p, _s, _t) in enumerate(orden, 1):
        if p <= Q_BH * i / len(orden):
            umbral_bh, k_max = Q_BH * i / len(orden), i
    print(f"  umbral BH = {umbral_bh:.4f} (rango {k_max} de {len(orden)})")
    bh_ok = {s for p, s, _ in orden[:k_max]}
    for p, s, tt in orden[:12]:
        print(f"    {s:14} t={tt:+6.2f}  p={p:.5f}  {'sobrevive' if s in bh_ok else '—'}")

    print("\n" + "=" * 112)
    print("PASO 4 · EL CRITERIO NUEVO: ¿mejora la CARTERA?  (R al año por unidad de caída)")
    print("=" * 112)
    print(f"{'símbolo':14} {'ops/año':>8} {'R/año':>9} {'caída':>8} {'R por caída':>12} {'vs ahora':>10}  BH")
    print(f"{'(solo los 4)':14} {mb['ops_anio']:>8.0f} {mb['r_anio']:>+9.1f} {mb['caida']:>8.1f} "
          f"{mb['r_por_caida']:>12.2f} {'—':>10}")
    for sym, d, t, tt in sobreviven:
        c = t[t.t_ent >= desde].copy()          # misma ventana que la cartera: si no, no es comparable
        c["sym"] = sym
        if not len(c):
            print(f"{sym:14} sin operaciones dentro de la ventana de la cartera")
            continue
        m = metricas_cartera(pd.concat([base, c], ignore_index=True))
        delta = (m["r_por_caida"] / mb["r_por_caida"] - 1) * 100
        print(f"{sym:14} {m['ops_anio']:>8.0f} {m['r_anio']:>+9.1f} {m['caida']:>8.1f} "
              f"{m['r_por_caida']:>12.2f} {delta:>+9.1f} % {'sí' if sym in bh_ok else 'NO'}")

    print("\n  Para entrar hace falta TODO: filtros duros · percentil ≥ 95 · sobrevivir a BH · y mejorar")
    print("  el R por unidad de caída de la cartera. Cumplir tres de cuatro no basta.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
