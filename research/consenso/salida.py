"""Consenso de CIERRE: los mismos agentes que abren deciden cuando salir.

Idea del usuario. Hoy el consenso solo vota para ABRIR; una vez dentro, la posicion depende de un TP
que casi nunca llega (solo el 3 % alcanza 2 R) y de un stop que acaba cobrando. La unica categoria
perdedora de las 41 operaciones reales es «llego al stop»: 8 de 8 en perdida, -640,89 USD.

La regla natural: si los agentes dejan de apoyar el lado que abrimos, la tesis ya no vale y se cierra.

Variantes que se miden:
  lado      cerrar cuando el consenso cambia de lado (vota lo contrario)
  neutro    cerrar cuando el consenso deja de apoyar nuestro lado (lado contrario O empate)
  puntos_N  cerrar cuando los puntos a favor de nuestro lado caen por debajo de N

Uso: python -m research.consenso.salida GOLD|US100Cash
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from mesa import consenso                                      # noqa: E402
from mesa.strategy import VENTANA                              # noqa: E402
from research.consenso.umbral import ARCH, resumen, senales    # noqa: E402
from research.instrumentos.correr import costes                # noqa: E402
from research.oro.sim import cargar                            # noqa: E402


def simular_salida(h1, sen, umbral, margen, cost, salida=None, n_pts=0, max_h=None):
    """`salida`: None | 'lado' | 'neutro' | 'puntos'. `max_h`: salida por tiempo en horas."""
    o, hi, lo = (h1[x].to_numpy(float) for x in ("open", "high", "low"))
    cl = h1.close.to_numpy(float)
    idx = h1.index
    # puntuación de cada vela, indexada por posición: comp/vent ya vienen en `sen`
    comp = {int(s.i): s.comp for s in sen.itertuples()}
    vent = {int(s.i): s.vent for s in sen.itertuples()}
    ops, libre_desde, ult_ent = [], 0, None
    for s in sen.itertuples():
        lado = 1 if s.comp > s.vent else -1 if s.vent > s.comp else 0
        fav, con = (s.comp, s.vent) if lado > 0 else (s.vent, s.comp)
        if not lado or fav < umbral or fav - con < margen or s.i + 1 >= len(h1) or s.i + 1 < libre_desde:
            continue
        if lado * s.ext > consenso.MAX_PERSECUCION_ATR or s.atr <= 0:
            continue
        if ult_ent is not None and (idx[s.i + 1] - ult_ent) < pd.Timedelta(hours=consenso.ESPERA_H):
            continue
        j = s.i + 1
        e = o[j] + (cost.spread + cost.slip if lado > 0 else -cost.slip)
        riesgo = consenso.SL_ATR * s.atr
        sl, tp = e - lado * riesgo, e + lado * consenso.TP_ATR * s.atr
        res, k = None, j
        for k in range(j, min(len(h1), j + 24 * 20)):
            alto, bajo = (hi[k], lo[k]) if lado > 0 else (hi[k] + cost.spread, lo[k] + cost.spread)
            if (lado > 0 and bajo <= sl) or (lado < 0 and alto >= sl):
                res = -1.0 - cost.slip / riesgo
                break
            if (lado > 0 and alto >= tp) or (lado < 0 and bajo <= tp):
                res = abs(tp - e) / riesgo
                break
            if k > j:                                   # el consenso de cierre mira velas CERRADAS
                c_, v_ = comp.get(k), vent.get(k)
                if c_ is not None:
                    fav_n = c_ if lado > 0 else v_
                    con_n = v_ if lado > 0 else c_
                    fuera = ((salida == "lado" and con_n > fav_n)
                             or (salida == "neutro" and fav_n <= con_n)
                             or (salida == "puntos" and fav_n < n_pts))
                    if fuera:
                        px = cl[k] + (0 if lado > 0 else cost.spread)
                        res = (px - e) * lado / riesgo - cost.slip / riesgo
                        break
                if max_h is not None and (k - j) >= max_h:
                    px = cl[k] + (0 if lado > 0 else cost.spread)
                    res = (px - e) * lado / riesgo - cost.slip / riesgo
                    break
        if res is None:
            px = cl[k] + (0 if lado > 0 else cost.spread)
            res = (px - e) * lado / riesgo
        noches = (idx[k].normalize() - idx[j].normalize()).days
        sw = (cost.swap_largo if lado > 0 else cost.swap_corto) * noches
        ops.append((idx[j], lado, res + min(sw, 0) / riesgo))
        libre_desde, ult_ent = k + 1, idx[j]
    return pd.DataFrame(ops, columns=["t", "lado", "r"])


def main(argv):
    sym = argv[0] if argv else "GOLD"
    h1 = cargar(ROOT / "data" / ARCH[sym])
    cost = costes(sym)
    sen = senales(h1, VENTANA["H1"])
    print(f"{sym} · umbral 35 · SL {consenso.SL_ATR} / TP {consenso.TP_ATR} ATR")
    base = simular_salida(h1, sen, 35, 15, cost)
    print(f"  {'sin consenso de cierre':28} {resumen(base)}")
    pruebas = [("cierra si cambia de lado", dict(salida="lado")),
               ("cierra si deja de apoyar", dict(salida="neutro")),
               ("cierra si baja de 35 pts", dict(salida="puntos", n_pts=35)),
               ("cierra si baja de 25 pts", dict(salida="puntos", n_pts=25)),
               ("salida por tiempo 2 h", dict(max_h=2)),
               ("salida por tiempo 4 h", dict(max_h=4)),
               ("lado + tiempo 4 h", dict(salida="lado", max_h=4))]
    for et, kw in pruebas:
        t = simular_salida(h1, sen, 35, 15, cost, **kw)
        print(f"  {et:28} {resumen(t)}   {t.r.sum()-base.r.sum():+.1f} R")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
