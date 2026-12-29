"""Diagnóstico de bloqueos (SOLO LECTURA: nunca abre órdenes).
Para cada instrumento y lado, construye la propuesta que daría el CONSENSO ahora mismo (precio, ATR H1 reales) y la pasa
por los mismos filtros que una orden real: Escéptico, ajuste del Jefe, lote, puede_operar.
Uso: python -m mesa.diagnostico
"""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import consenso
from .config import load_settings
from .mt5_client import MT5
from .risk import Contexto, evaluar_filtros, lotes, puede_operar
from .runner import (Estado, consenso_activo, consenso_despliegue, limites, texto_umbrales_consenso,
                     tope_spread, umbral_consenso)
from .strategy import VENTANA, Params, Propuesta, esceptico, radar
from .boss import ajuste_confianza


def main() -> int:
    s = load_settings()
    mt = MT5(s)
    mt.conectar()
    est = Estado(s.data_dir / "estado.json")
    loc = datetime.now(timezone.utc).astimezone(ZoneInfo(s.tz_local))
    dep = consenso_despliegue()
    print(f"MODO={s.modo} demo={mt.es_demo()} consenso_activo={consenso_activo(s)} estado={dep['estado']} "
          f"riesgo={dep['riesgo_pct']}% pausado={est['pausado']} min_confianza={s.min_confianza}\n"
          f"umbral/margen del consenso por instrumento: {texto_umbrales_consenso(s)}")
    for sym in s.simbolos:
        m = mt.para(sym)
        try:
            h1, h4, d1 = m.velas("H1", VENTANA["H1"]), m.velas("H4", VENTANA["H4"]), m.velas("D1", VENTANA["D1"])
        except Exception as e:
            print(f"\n{sym}: sin velas ({e})")
            continue
        r = radar(h1, h4, d1, Params())
        spread, cap, info, cuenta = m.spread_usd(), tope_spread(s, sym), m.info(), m.cuenta()
        u_cons = umbral_consenso(s, sym)     # el umbral de ESTE instrumento (BTCUSD siempre 70)
        print(f"\n== {sym}  precio {r.precio}  ATR H1 {r.atr:.4f}  spread {spread:.4f} (máx {cap})  "
              f"mercado {'abierto' if m.mercado_abierto() else 'CERRADO'}  ext EMA50 {r.ext_atr:+.1f} ATR  "
              f"umbral {u_cons}")
        for lado in (1, -1):
            e = r.precio
            prop = Propuesta("COMPRA" if lado > 0 else "VENTA", e, e - lado * consenso.SL_ATR * r.atr,
                             e + lado * consenso.TP_ATR * r.atr, confianza=u_cons, rr=2.0, radar=r)
            prop = esceptico(prop, spread, cap, s.min_rr, veto_tendencia=False)
            bloqueos = list(prop.vetos)
            tope_pers = consenso.max_persecucion(sym)
            if lado * r.ext_atr > tope_pers:
                bloqueos.append(f"precio a {r.ext_atr:+.1f} ATR de la EMA50 H1 (no persigue > {tope_pers:g})")
            pen, _ = ajuste_confianza(lado, None, None)
            d_sl = abs(e - prop.sl)
            vol = lotes(cuenta.balance, min(s.riesgo_pct, dep["riesgo_pct"]), d_sl, info.trade_tick_value,
                        info.trade_tick_size, info.volume_min, info.volume_step, info.volume_max)
            r_min = info.volume_min * d_sl / info.trade_tick_size * info.trade_tick_value
            if vol <= 0 and r_min <= cuenta.balance * s.riesgo_pct / 100:
                vol = info.volume_min
            riesgo = vol * d_sl / info.trade_tick_size * info.trade_tick_value
            if vol <= 0:
                bloqueos.append(f"lote mínimo {info.volume_min} arriesga {r_min:.2f} USD "
                                f"({r_min / cuenta.balance * 100:.2f} %) > tope {s.riesgo_pct} %")
            dia = m.resumen_dia(loc.date(), simbolo=sym)
            ctx = Contexto(modo=s.modo, cuenta_demo=mt.es_demo(), pausado=bool(est["pausado"]),
                           confianza=u_cons + pen, spread_usd=spread,
                           posiciones_propias=len(m.posiciones_propias()), ops_hoy=dia["ops_hoy"], pnl_hoy=dia["pnl_hoy"],
                           balance_inicio_dia=dia["balance_inicio_dia"], tiene_sl_tp=True,
                           posiciones_globales=len(mt.posiciones_propias_todas()),
                           ops_hoy_global=mt.resumen_dia(loc.date())["ops_hoy"],
                           perdidas_seguidas_hoy=mt.perdidas_seguidas_hoy(loc.date()),
                           riesgo_abierto_usd=mt.riesgo_abierto_usd(), riesgo_nuevo_usd=riesgo)
            ok, mot = puede_operar(ctx, limites(s, cap, sym))
            if not ok:
                bloqueos.append(mot)
            fallan = [f["filtro"] + ": " + str(f["detalle"])
                      for f in evaluar_filtros(ctx, limites(s, cap, sym)) if not f["ok"]]
            print(f"  {'COMPRA' if lado > 0 else 'VENTA '} con {u_cons} pts: SL {prop.sl:.5g} TP {prop.tp:.5g} "
                  f"R:R efectivo {prop.rr}  lote {vol} riesgo {riesgo:.2f} USD -> "
                  + ("SE ABRIRÍA" if not bloqueos else "BLOQUEADA: " + " | ".join(dict.fromkeys(bloqueos + fallan))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
