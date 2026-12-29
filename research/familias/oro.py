"""La mejor estrategia para Oro: cuatro familias nuevas. Ver ORO.md.

El contador de pruebas NO se reinicia: Benjamini-Hochberg cuenta las 13 variantes de la tanda del
13-dic mas las de aqui. Iterar esta permitido; no contar lo que se probo, no.

Uso:  python -m research.familias.oro            # primera pasada sobre Oro
      python -m research.familias.oro replica    # replica de las supervivientes en el complejo
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from research.familias.motor import (caida, datos, ejecutar, ema, linea,     # noqa: E402
                                     metricas, p_una_cola, t_stat)
from research.montecarlo.universo2 import carga_cache                        # noqa: E402

# El complejo: el principal, el MISMO metal en otra divisa, y los hermanos.
COMPLEJO = {"XAUEUR": "Oro en EUR", "SILVER": "Plata", "PLAT-JAN27": "Platino", "PALL-MAR27": "Paladio"}
PRUEBAS_PREVIAS = 13          # las variantes ya probadas sobre Oro el 13-dic (research/familias/descubrir.py)
T_MIN, PCT_MIN, Q_BH = 2.5, 95.0, 0.10
N_AZAR, SEMILLA = 400, 20261214


# ------------------------------------------------------------------ indicadores de apoyo
def a_diario(d: pd.DataFrame) -> pd.DataFrame:
    return d[["open", "high", "low", "close"]].resample("1D").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def por_dia(d: pd.DataFrame, serie_d1: pd.Series) -> np.ndarray:
    """Lleva una serie DIARIA a la primera vela H1 del dia SIGUIENTE. Cero en las demas.

    El desplazamiento de un dia es lo que impide mirar el futuro: la señal del dia D solo existe
    cuando D ya cerro, y se opera en D+1.
    """
    s = serie_d1.shift(1).fillna(0)
    dias = pd.Series(d.index.normalize(), index=d.index)
    primera = (~dias.duplicated()).to_numpy()
    valores = s.reindex(dias.to_numpy()).fillna(0).to_numpy()
    out = np.zeros(len(d), dtype=int)
    out[primera] = np.sign(valores[primera]).astype(int)
    return out


def eficiencia(c: pd.Series, n: int) -> pd.Series:
    """Razon de Kaufman: cuanto del recorrido es AVANCE y cuanto es ida y vuelta.

    1,0 = linea recta. Cerca de 0 = mucho movimiento sin ir a ningun sitio, que es exactamente lo
    que hace el Oro en los años en que los sistemas de tendencia se desangran.
    """
    avance = (c - c.shift(n)).abs()
    camino = c.diff().abs().rolling(n).sum()
    return (avance / camino).replace([np.inf, -np.inf], np.nan)


# ------------------------------------------------------------------ G1 · momento de N meses
def G1_momento(d, meses=12, dias_stop=0):
    """Largo si el rendimiento de los ultimos `meses` es positivo, corto si es negativo.

    Momento de series temporales, el efecto mejor documentado en materias primas. No busca la
    ruptura: se coloca con la direccion del año y deja que el trailing haga el resto.
    """
    d1 = a_diario(d)
    n = int(meses * 21)
    ret = d1.close - d1.close.shift(n)
    sig = pd.Series(0, index=d1.index, dtype=int)
    sig[ret > 0] = 1
    sig[ret < 0] = -1
    # solo se opera el CAMBIO de signo: si no, entraria cada dia de la tendencia
    cambio = sig.where(sig != sig.shift(), 0).fillna(0).astype(int)
    return por_dia(d, cambio)


# ------------------------------------------------------------------ G2 · eficiencia sobre la ruptura
def G2_ruptura_eficiente(d, canal=200, n_ef=100, umbral=0.30, dos_lados=True):
    """La ruptura de DON, pero solo cuando el mercado de verdad va a algun sitio.

    Ataca el fallo conocido de frente: en 2012-2018 el Oro rompia canales constantemente y volvia.
    Con la razon de eficiencia por debajo de `umbral` no se opera.
    """
    alto = d.high.rolling(canal).max().shift()
    bajo = d.low.rolling(canal).min().shift()
    ef = eficiencia(d.close, n_ef)
    vale = (ef >= umbral).fillna(False)
    arriba = vale & (d.close > alto) & (d.close > d.ema200)
    abajo = vale & (d.close < bajo) & (d.close < d.ema200) if dos_lados else pd.Series(False, index=d.index)
    return np.where(arriba, 1, np.where(abajo, -1, 0)).astype(int)


# ------------------------------------------------------------------ G3 · retroceso en tendencia
def G3_retroceso(d, atras=50, hondo=1.0, regimen_dias=0):
    """La familia A, con la opcion de medir el regimen en DIAS en vez de en horas.

    `regimen_dias=0` reproduce la A original (EMA200 sobre H1). Con un valor, el regimen lo decide
    la media de ese numero de DIAS, que es la escala a la que se mueve el Oro.
    """
    e = ema(d.close, atras)
    if regimen_dias:
        d1 = a_diario(d)
        md = d1.close.ewm(span=regimen_dias, adjust=False).mean()
        alcista_d = (d1.close > md).astype(int)
        dias = pd.Series(d.index.normalize(), index=d.index)
        reg = pd.Series(alcista_d.shift(1).reindex(dias.to_numpy()).fillna(0).to_numpy() > 0,
                        index=d.index)
    else:
        reg = d.close > d.ema200
    bajo = d.close < e - hondo * d.atr
    volviendo = d.close > d.close.shift()
    return (reg & bajo & volviendo).astype(int).to_numpy()


# ------------------------------------------------------------------ G4 · regimen en dias
def G4_regimen_dias(d, media_dias=200, canal=200, dos_lados=True):
    """La ruptura de canal H1, pero con el regimen medido en DIAS.

    El filtro de DON es una EMA200 sobre H1: ocho dias de mercado. En un activo que se mueve por
    ciclos de años, eso no es el regimen: es ruido reciente.
    """
    d1 = a_diario(d)
    md = d1.close.ewm(span=media_dias, adjust=False).mean()
    arriba_d = (d1.close > md).astype(int).shift(1)
    dias = pd.Series(d.index.normalize(), index=d.index)
    arriba = pd.Series(arriba_d.reindex(dias.to_numpy()).fillna(0).to_numpy() > 0, index=d.index)
    alto = d.high.rolling(canal).max().shift()
    bajo = d.low.rolling(canal).min().shift()
    comp = arriba & (d.close > alto)
    vent = (~arriba) & (d.close < bajo) if dos_lados else pd.Series(False, index=d.index)
    return np.where(comp, 1, np.where(vent, -1, 0)).astype(int)


# ------------------------------------------------------------------ variantes declaradas
VARIANTES = [
    ("G1 momento 6m", lambda d: G1_momento(d, 6)),
    ("G1 momento 9m", lambda d: G1_momento(d, 9)),
    ("G1 momento 12m", lambda d: G1_momento(d, 12)),
    ("G2 ruptura ef. 200/100/0.30", lambda d: G2_ruptura_eficiente(d, 200, 100, 0.30)),
    ("G2 ruptura ef. 200/100/0.40", lambda d: G2_ruptura_eficiente(d, 200, 100, 0.40)),
    ("G2 ruptura ef. 150/50/0.35", lambda d: G2_ruptura_eficiente(d, 150, 50, 0.35)),
    ("G2 ruptura ef. solo compras", lambda d: G2_ruptura_eficiente(d, 200, 100, 0.30, dos_lados=False)),
    ("G3 retroceso 50/1.0 h1", lambda d: G3_retroceso(d, 50, 1.0, 0)),
    ("G3 retroceso 50/1.0 d200", lambda d: G3_retroceso(d, 50, 1.0, 200)),
    ("G3 retroceso 50/1.5 d200", lambda d: G3_retroceso(d, 50, 1.5, 200)),
    ("G3 retroceso 100/1.0 d100", lambda d: G3_retroceso(d, 100, 1.0, 100)),
    ("G4 régimen d200 canal 200", lambda d: G4_regimen_dias(d, 200, 200)),
    ("G4 régimen d100 canal 200", lambda d: G4_regimen_dias(d, 100, 200)),
    ("G4 régimen d200 canal 100", lambda d: G4_regimen_dias(d, 200, 100)),
    ("G4 régimen d200 solo compras", lambda d: G4_regimen_dias(d, 200, 200, dos_lados=False)),
]


def contra_azar(d, lados, r_real, semilla=SEMILLA):
    """Carteras del mismo tamaño y el mismo reparto de lados, entrando al azar."""
    rng = np.random.default_rng(semilla)
    pos = np.flatnonzero(lados != 0)
    if len(pos) < 10:
        return float("nan"), float("nan")
    reparto = lados[pos]
    atr = d.atr.to_numpy()
    validas = np.flatnonzero(np.isfinite(atr) & (atr > 0))
    validas = validas[(validas > 0) & (validas < len(d) - 1)]
    medias = []
    for _ in range(N_AZAR):
        f = np.zeros(len(d), dtype=int)
        el = rng.choice(validas, size=min(len(pos), len(validas)), replace=False)
        f[el] = rng.permutation(reparto)[:len(el)]
        t = ejecutar(d, f)
        if len(t):
            medias.append(t.r.mean())
    if not medias:
        return float("nan"), float("nan")
    m = np.array(medias)
    return float((m < r_real).mean() * 100), float(m.mean())


def wf(t: pd.DataFrame) -> tuple[int, int, str]:
    t = t.sort_values("t_sal")
    pos = tot = 0
    detalle = []
    for ini in range(2001, 2027, 3):
        g = t[(t.t_sal.dt.year >= ini) & (t.t_sal.dt.year < ini + 3)]
        if not len(g):
            continue
        tot += 1
        pos += g.r.sum() > 0
        detalle.append(f"{ini % 100:02d}:{g.r.sum():+.0f}")
    return pos, tot, " ".join(detalle)


def main(argv) -> int:
    d, anios = datos("XAUUSD")
    print("=" * 120)
    print(f"ORO - cuatro familias nuevas, {len(VARIANTES)} variantes.  {anios:.1f} años, {len(d):,} velas H1")
    print(f"Benjamini-Hochberg contará {len(VARIANTES)} + {PRUEBAS_PREVIAS} previas = "
          f"{len(VARIANTES) + PRUEBAS_PREVIAS} pruebas sobre Oro")
    print("=" * 120 + "\n")
    filas = []
    for et, f in VARIANTES:
        try:
            lad = f(d)
        except Exception as e:
            print(f"  {et:32} error: {type(e).__name__}: {str(e)[:50]}")
            continue
        t = ejecutar(d, lad)
        m = metricas(t, anios)
        if not m.get("n"):
            print(f"  {et:32} sin operaciones")
            continue
        p, tt, det = wf(t)
        largas = int((t.lado > 0).sum())
        print(f"  {et:32} n={m['n']:>5} PF={m['pf']:>5.2f} R={m['r_medio']:>+6.3f} "
              f"tot={m['total']:>+7.1f}R t={m['t']:>+5.2f} caída={m['caida']:>6.1f}R "
              f"wf={p}/{tt}  ({largas}c/{m['n']-largas}v)")
        filas.append({"variante": et, "wf_pos": p, "wf_tot": tt, "wf": det, "largas": largas, **m})

    r = pd.DataFrame(filas)
    r.to_csv(ROOT / "research" / "familias" / "oro_pasada1.csv", index=False)

    print("\n" + "=" * 120)
    print(f"FILTROS DUROS: n >= 150 · R medio > 0 · t >= {T_MIN} · walk-forward >= 8 de 9")
    print("=" * 120)
    ok = r[(r.n >= 150) & (r.r_medio > 0) & (r.t >= T_MIN)].copy()
    ok["wf_ok"] = ok.wf_pos >= 8
    if not len(ok):
        print("  Ninguna variante pasa ni siquiera n/R/t.")
    for x in ok.itertuples():
        print(f"  {x.variante:32} t={x.t:>+5.2f} wf={x.wf_pos}/{x.wf_tot} "
              f"{'PASA' if x.wf_ok else 'falla el walk-forward'}   [{x.wf}]")

    vivas = ok[ok.wf_ok]
    if not len(vivas):
        print("\n  Ninguna llega al walk-forward exigido. Se acabó esta tanda.")
        return 0

    print("\n" + "=" * 120)
    print(f"CONTRA EL AZAR ({N_AZAR} carteras con el mismo reparto de lados)")
    print("=" * 120)
    sobreviven = []
    for x in vivas.itertuples():
        f = dict(VARIANTES)[x.variante]
        lad = f(d)
        t = ejecutar(d, lad)
        pct, az = contra_azar(d, lad, t.r.mean())
        print(f"  {x.variante:32} R={t.r.mean():>+6.3f} azar={az:>+6.3f} percentil={pct:>6.1f} %  "
              f"{'pasa' if pct >= PCT_MIN else 'NO'}")
        if pct >= PCT_MIN:
            sobreviven.append(x.variante)

    print("\n" + "=" * 120)
    print(f"BENJAMINI-HOCHBERG (q={Q_BH}) sobre {len(r) + PRUEBAS_PREVIAS} pruebas acumuladas en Oro")
    print("=" * 120)
    # las previas del 13-dic, con sus t reales
    previas = [1.77, -1.22, -0.41, -1.08, 0.28, 2.24, 1.83, 0.32, 1.44, 3.08, 2.55, 2.16, -99]
    todos = [(p_una_cola(x.t), x.variante) for x in r.itertuples()] + \
            [(p_una_cola(v), f"(13-dic #{i+1})") for i, v in enumerate(previas)]
    todos.sort()
    k = 0
    for i, (p, _n) in enumerate(todos, 1):
        if p <= Q_BH * i / len(todos):
            k = i
    umbral = Q_BH * k / len(todos) if k else 0.0
    print(f"  umbral BH = {umbral:.5f} (rango {k} de {len(todos)})")
    bh_ok = {n for _p, n in todos[:k]}
    for p, n in todos[:10]:
        print(f"    {n:32} p={p:.6f}  {'sobrevive' if n in bh_ok else '—'}")

    finalistas = [v for v in sobreviven if v in bh_ok]
    print(f"\n  FINALISTAS (pasan filtros duros + walk-forward + azar + BH): "
          f"{finalistas if finalistas else 'ninguna'}")
    if finalistas:
        print("\n  Siguiente paso: `python -m research.familias.oro replica`")
    return 0


def replica(nombres: list[str]) -> int:
    print("=" * 110)
    print("RÉPLICA EN EL COMPLEJO DE METALES, sin reajustar nada")
    print("=" * 110)
    for et in nombres:
        f = dict(VARIANTES)[et]
        print(f"\n{et}")
        for sym, nombre in COMPLEJO.items():
            try:
                d = carga_cache(sym)
            except Exception as e:
                print(f"  {nombre:14} sin datos ({str(e)[:40]})")
                continue
            anios = (d.index[-1] - d.index[0]).days / 365.25
            t = ejecutar(d, f(d))
            m = metricas(t, anios)
            if not m.get("n"):
                print(f"  {nombre:14} sin operaciones")
                continue
            print(f"  {nombre:14} ({anios:4.1f} años) n={m['n']:>4} PF={m['pf']:>5.2f} "
                  f"R={m['r_medio']:>+6.3f} t={m['t']:>+5.2f} caída={m['caida']:>6.1f}R")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] and sys.argv[1] == "replica":
        import csv as _csv
        f = ROOT / "research" / "familias" / "oro_finalistas.txt"
        nombres = f.read_text(encoding="utf-8").split("\n") if f.exists() else []
        raise SystemExit(replica([n for n in nombres if n.strip()]))
    raise SystemExit(main(sys.argv[1:]))
