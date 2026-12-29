"""Las cuatro hipotesis de acierto alto. Ver ACIERTO-ALTO.md.

Diferencia importante con todo lo medido hasta ahora: estas familias usan OBJETIVO FIJO, no
trailing. Un sistema de acierto alto necesita un objetivo cercano y alcanzable; dejar correr es lo
que hace DON y produce justo el perfil contrario.

El ejecutor de aqui cierra en el objetivo o en el stop, lo que llegue antes, y descuenta el spread
real del broker. El spread es el primer sospechoso en este perfil: con objetivos de 0,5 R, un
spread de 0,1 R se lleva el 20 % de cada acierto.

Uso: python -m research.familias.acierto_alto
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "montecarlo"))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except (AttributeError, ValueError):
    pass

from base import carga                      # noqa: E402

SIMBOLOS = {"BTCUSD": "BTCUSD", "ETHUSD": "ETHUSD", "XAUUSD": "GOLD", "NAS100": "US100Cash"}
ACIERTO_MIN, T_MIN, N_MIN = 55.0, 2.5, 300


# ------------------------------------------------------------------ ejecutor con objetivo fijo
def ejecutar(d, lados, sl_atr=1.0, tp_r=0.5, max_hold=48, spread_x=1.0):
    """Entra en la apertura siguiente a la señal; cierra en objetivo, stop o `max_hold` velas.

    `tp_r` en multiplos de R. `spread_x` multiplica el spread real: con 2.0 se comprueba si la
    ventaja sobrevive a que operar cueste el doble, que es la prueba que mata a este perfil.
    """
    o, h, l, c = (d.open.to_numpy(), d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy())
    atr, sp, idx = d.atr.to_numpy(), d.spread.to_numpy() * spread_x, d.index
    n = len(d)
    out, i = [], 1
    while i < n - 1:
        lado = int(lados[i - 1])
        if lado == 0 or not np.isfinite(atr[i - 1]) or atr[i - 1] <= 0:
            i += 1
            continue
        a0 = atr[i - 1]
        rpx = sl_atr * a0
        if rpx <= 0:
            i += 1
            continue
        ent = o[i]
        stop = ent - lado * rpx
        obj = ent + lado * tp_r * rpx
        res, j = None, i
        for j in range(i, min(i + max_hold, n)):
            toca_stop = (l[j] <= stop) if lado > 0 else (h[j] >= stop)
            toca_obj = (h[j] >= obj) if lado > 0 else (l[j] <= obj)
            if toca_stop and toca_obj:
                res = -1.0          # mismos minutos: se asume lo malo
                break
            if toca_stop:
                res = -1.0
                break
            if toca_obj:
                res = tp_r
                break
        if res is None:
            res = (c[j] - ent) * lado / rpx
        out.append(dict(t_ent=idx[i], t_sal=idx[j], lado=lado, r=res - sp[i] / rpx))
        i = j + 1
    return pd.DataFrame(out)


def met(t, anios):
    if not len(t):
        return {"n": 0}
    r = t.sort_values("t_sal").r.to_numpy()
    g, p = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())
    tt = r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 1 and r.std(ddof=1) else 0.0
    return {"n": len(r), "acierto": float(np.mean(r > 0) * 100), "pf": g / p if p else 99.0,
            "r_medio": float(r.mean()), "total": float(r.sum()), "caida": dd, "t": float(tt),
            "ops_anio": len(r) / anios}


# ------------------------------------------------------------------ indicadores
def eficiencia(c, n):
    """Razon de Kaufman: 1 = linea recta, cerca de 0 = mucho movimiento sin ir a ningun sitio."""
    avance = (c - c.shift(n)).abs()
    camino = c.diff().abs().rolling(n).sum()
    return (avance / camino).replace([np.inf, -np.inf], np.nan)


# ------------------------------------------------------------------ R1 · reversion solo en rango
def R1_reversion_en_rango(d, n_ef=100, umbral=0.25, extremo=20, desv=2.0):
    """Fade del extremo SOLO cuando el mercado no va a ningun sitio.

    La familia C fallo porque disparaba igual en tendencia que en rango. Aqui la eficiencia por
    encima de `umbral` apaga la señal: es el mismo arreglo que funciono en Oro, al reves.
    """
    ef = eficiencia(d.close, n_ef)
    en_rango = (ef <= umbral).fillna(False)
    media = d.close.rolling(extremo).mean()
    lejos_arriba = d.close > media + desv * d.atr
    lejos_abajo = d.close < media - desv * d.atr
    return np.where(en_rango & lejos_arriba, -1, np.where(en_rango & lejos_abajo, 1, 0)).astype(int)


# ------------------------------------------------------------------ R2 · ruptura fallida
def R2_ruptura_fallida(d, canal=20, dentro=1):
    """Rompe el extremo de `canal` velas y cierra de vuelta DENTRO. Se opera al otro lado.

    Quien entro en la ruptura queda atrapado y tiene que salir; esas salidas empujan en contra.
    """
    alto = d.high.rolling(canal).max().shift()
    bajo = d.low.rolling(canal).min().shift()
    rompio_arriba = (d.high > alto) & (d.close < alto)      # mecha fuera, cierre dentro
    rompio_abajo = (d.low < bajo) & (d.close > bajo)
    return np.where(rompio_arriba.shift(dentro - 1).fillna(False), -1,
                    np.where(rompio_abajo.shift(dentro - 1).fillna(False), 1, 0)).astype(int)


# ------------------------------------------------------------------ R3 · Bollinger hacia la media
def R3_bollinger(d, vent=20, desv=2.0, n_ef=100, umbral=0.25):
    """Toca la banda exterior con el mercado en rango. El objetivo es volver hacia la media."""
    media = d.close.rolling(vent).mean()
    sd = d.close.rolling(vent).std()
    ef = eficiencia(d.close, n_ef)
    en_rango = (ef <= umbral).fillna(False)
    arriba = d.close > media + desv * sd
    abajo = d.close < media - desv * sd
    return np.where(en_rango & arriba, -1, np.where(en_rango & abajo, 1, 0)).astype(int)


# ------------------------------------------------------------------ R4 · desviacion del dia
def R4_desviacion_dia(d, desv=2.0, n_ef=100, umbral=0.25):
    """El precio se aleja `desv` ATR del precio medio del dia EN CURSO y vuelve.

    Control de R3: mismo mecanismo con otro ancla. Si R3 funciona y R4 no, lo que manda es la
    banda y no la reversion.

    FUGA DE FUTURO CORREGIDA (15-dic-2026). La primera version usaba
    `d.close.groupby(dias).transform("mean")`, que es la media del dia COMPLETO: a las 00:00 ya
    conocia el cierre de las 14:00. Fadear la desviacion respecto a una media que incluye el propio
    futuro acierta por construccion, y daba un t de +29,56 en Oro con un 72,5 % de acierto.
    Un numero asi no es un hallazgo, es una alarma.

    La version honesta usa la media EXPANSIVA del dia: en cada vela, solo las velas ya cerradas de
    ese dia. Ademas se desplaza una vela, porque el cierre de la vela actual tampoco se conoce al
    decidir.
    """
    dias = d.index.normalize()
    media_dia = d.close.groupby(dias).transform(lambda x: x.expanding().mean().shift())
    ef = eficiencia(d.close, n_ef)
    en_rango = (ef <= umbral).fillna(False)
    arriba = d.close > media_dia + desv * d.atr
    abajo = d.close < media_dia - desv * d.atr
    return np.where(en_rango & arriba, -1, np.where(en_rango & abajo, 1, 0)).astype(int)


VARIANTES = [
    ("R1 rango ef<0.25 2.0σ", lambda d: R1_reversion_en_rango(d, 100, 0.25, 20, 2.0)),
    ("R1 rango ef<0.20 2.5σ", lambda d: R1_reversion_en_rango(d, 100, 0.20, 20, 2.5)),
    ("R1 rango ef<0.30 1.5σ", lambda d: R1_reversion_en_rango(d, 100, 0.30, 20, 1.5)),
    ("R2 ruptura fallida 20", lambda d: R2_ruptura_fallida(d, 20)),
    ("R2 ruptura fallida 50", lambda d: R2_ruptura_fallida(d, 50)),
    ("R2 ruptura fallida 100", lambda d: R2_ruptura_fallida(d, 100)),
    ("R3 bollinger 20/2.0", lambda d: R3_bollinger(d, 20, 2.0)),
    ("R3 bollinger 20/2.5", lambda d: R3_bollinger(d, 20, 2.5)),
    ("R3 bollinger 50/2.0", lambda d: R3_bollinger(d, 50, 2.0)),
    ("R4 desv. día 2.0", lambda d: R4_desviacion_dia(d, 2.0)),
    ("R4 desv. día 3.0", lambda d: R4_desviacion_dia(d, 3.0)),
]
OBJETIVOS = (0.5, 1.0)


def main() -> int:
    print("=" * 122)
    print(f"ACIERTO ALTO - {len(VARIANTES)} variantes x {len(OBJETIVOS)} objetivos x "
          f"{len(SIMBOLOS)} instrumentos = {len(VARIANTES)*len(OBJETIVOS)*len(SIMBOLOS)} pruebas")
    print("=" * 122)
    print("Objetivo FIJO, no trailing: es lo que da acierto alto. SL 1,0 ATR. Spread real descontado.")
    print(f"Listón propio de este perfil: acierto >= {ACIERTO_MIN:.0f} %, n >= {N_MIN}, t >= {T_MIN}.\n")
    filas = []
    for sym, nombre in SIMBOLOS.items():
        d = carga(sym)
        anios = (d.index[-1] - d.index[0]).days / 365.25
        print(f"\n{'-'*122}\n{nombre}  ({anios:.1f} años)\n")
        print(f"  {'variante':24} {'obj':>5} {'n':>6} {'ops/año':>8} {'acierto':>8} {'PF':>6} "
              f"{'R medio':>9} {'total':>9} {'t':>7}")
        for et, f in VARIANTES:
            try:
                lad = f(d)
            except Exception as e:
                print(f"  {et:24} error: {type(e).__name__}: {str(e)[:40]}")
                continue
            for tp in OBJETIVOS:
                m = met(ejecutar(d, lad, 1.0, tp), anios)
                if not m.get("n"):
                    continue
                marca = ""
                if m["acierto"] >= ACIERTO_MIN and m["t"] >= T_MIN and m["n"] >= N_MIN:
                    marca = "  <<<"
                print(f"  {et:24} {tp:>5.1f} {m['n']:>6} {m['ops_anio']:>8.0f} {m['acierto']:>7.1f}% "
                      f"{m['pf']:>6.2f} {m['r_medio']:>+9.3f} {m['total']:>+8.1f}R {m['t']:>+7.2f}{marca}")
                filas.append({"sym": nombre, "variante": et, "obj": tp, **m})
    r = pd.DataFrame(filas)
    r.to_csv(ROOT / "research" / "familias" / "acierto_alto_pasada1.csv", index=False)

    print("\n" + "=" * 122)
    print(f"LAS QUE CUMPLEN acierto >= {ACIERTO_MIN:.0f} % · n >= {N_MIN} · R medio > 0 · t >= {T_MIN}")
    print("=" * 122)
    ok = r[(r.acierto >= ACIERTO_MIN) & (r.n >= N_MIN) & (r.r_medio > 0) & (r.t >= T_MIN)]
    if not len(ok):
        print("  NINGUNA.")
        altas = r[(r.acierto >= ACIERTO_MIN) & (r.n >= N_MIN)]
        print(f"\n  Con acierto >= {ACIERTO_MIN:.0f} % y n >= {N_MIN} hay {len(altas)} combinaciones.")
        if len(altas):
            print(f"  De ellas, {(altas.r_medio > 0).sum()} tienen R medio > 0 y "
                  f"{(altas.t >= T_MIN).sum()} llegan a t >= {T_MIN}.")
            print("\n  Las de MÁS acierto, para ver qué les pasa:")
            for x in altas.nlargest(8, "acierto").itertuples():
                print(f"    {x.sym:10} {x.variante:24} obj {x.obj:.1f}  acierto {x.acierto:>5.1f} %  "
                      f"PF {x.pf:>5.2f}  R medio {x.r_medio:>+7.3f}  total {x.total:>+8.1f}R")
    else:
        for x in ok.sort_values("t", ascending=False).itertuples():
            print(f"  {x.sym:10} {x.variante:24} obj {x.obj:.1f}  acierto {x.acierto:>5.1f} %  "
                  f"t {x.t:>+5.2f}  total {x.total:>+8.1f}R")
        en_dos = ok.groupby(["variante", "obj"]).size()
        print(f"\n  Replican en 2+ instrumentos: {list(en_dos[en_dos >= 2].index) or 'ninguna'}")
    print(f"\n  tabla completa en research/familias/acierto_alto_pasada1.csv ({len(r)} filas)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
