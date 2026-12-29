"""Ensayo del camino completo de una señal DON. NO ABRE NADA.

Por qué hace falta. DON es ACTIVA desde el 8-dic-2026 y **nunca ha abierto una operación**: en diez
días produjo una sola señal, el 9-dic en GOLD, y la mató un veto. Eso significa que el tramo que va
de «hay ruptura» a «hay ticket» no se ha ejecutado una sola vez en producción. El bloque 6 de
`scripts/auditoria.py` prueba `puede_operar` con un contexto ideal, pero no el cálculo del lote, ni
al Jefe, ni el anti-entrada-tardía, ni el comentario con el que se marca la orden.

Este guion fabrica la señal que falta —la ruptura— y deja que TODO lo demás sea real: precio, spread,
ATR, noticias, sentimiento, balance, posiciones abiertas, límites. Recorre los mismos pasos y en el
mismo orden que `runner._ciclo`, y se para justo antes de `mt.abrir`, que es la única llamada que
cambiaría algo.

Qué se puede concluir de él y qué no. Si dice que pasaría, el camino está entero HOY, con el estado
de HOY. No dice que vaya a pasar mañana: media docena de las puertas dependen de la hora, del spread
del momento y de lo que haya abierto en la cuenta. Es un ensayo, no una garantía.

    python scripts/ensayo_don.py
"""
import datetime as dt
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from mesa import estrategia_don as don                       # noqa: E402
from mesa import senal as sn                                 # noqa: E402
from mesa.boss import decidir                                # noqa: E402
from mesa.config import load_settings                        # noqa: E402
from mesa.mt5_client import MT5                              # noqa: E402
from mesa import news, sentiment                             # noqa: E402
from mesa.news import InformeNoticias                         # noqa: E402
from mesa.risk import Contexto, lotes, puede_operar           # noqa: E402
from mesa.runner import (aplica_veto_noticia, limites, veta_noticia,   # noqa: E402
                         veta_tendencia)
from mesa.sentiment import InformeSentimiento                 # noqa: E402
from mesa.strategy import VENTANA, Params, Propuesta, esceptico, radar  # noqa: E402

VERDE, ROJO, GRIS, FIN = "\033[92m", "\033[91m", "\033[90m", "\033[0m"


class EstadoFalso(dict):
    """Un `Estado` de mentira: `revisar(anotar=False)` no escribe, pero sí lee. Partir de un dict
    vacío es lo correcto —queremos saber si una señal NUEVA pasaría, no si la de hoy ya se quemó—
    y además garantiza que este guion no puede tocar data/state.json ni de rebote."""

    @property
    def d(self):
        return self


def paso(ok, nombre, detalle=""):
    print(f"    {VERDE + 'pasa' + FIN if ok else ROJO + 'PARA' + FIN}  {nombre:<34} {GRIS}{detalle}{FIN}")
    return ok


def ensayar(s, mt: MT5, sym: str, inf_n: InformeNoticias, inf_s: InformeSentimiento) -> bool:
    m = mt.para(sym)
    p = don.params_desplegados(sym)
    h1 = m.velas("H1", don.VELAS_H1)
    # el radar se monta igual que en `_ciclo`: de él salen tend_h4 y tend_d1, que son las que decide
    # el veto de tendencia. Sin esto el ensayo no vería el filtro que más señales DON ha tumbado.
    r = radar(m.velas("H1", VENTANA["H1"]), m.velas("H4", VENTANA["H4"]),
              m.velas("D1", VENTANA["D1"]), Params())
    tick, info, cuenta = m.tick(), m.info(), m.cuenta()
    spread = m.spread_usd()
    atr = don.atr(h1, p.atr_n)
    precio = float(h1.close.iloc[-1])

    # --- la señal que no existe: se construye con los números REALES de la última vela H1, como si
    # el cierre acabara de romper el canal. Lo único inventado es la ruptura.
    entrada, stop, tp = precio, precio - p.sl_atr * atr, precio + p.tp_atr * atr
    maximo = float(h1["high"].iloc[-(p.donchian_n + 1):-1].max())
    print(f"\n  {sym}  —  ensayo con la vela H1 de {h1.index[-1]:%d-%b %H:%M}")
    print(f"    {GRIS}precio {precio:,.2f} · ATR {atr:,.2f} · spread {spread:g} · "
          f"canal {p.donchian_n} (máximo real {maximo:,.2f}, le faltan {maximo - precio:,.2f}){FIN}")

    dep = don.despliegue()
    todo = paso(dep.get("estado") in don.ESTADOS_OPERA and sym in (dep.get("simbolos") or []),
                "DON desplegada aquí", f"{dep.get('estado')} · riesgo {dep.get('riesgo_pct')} %")

    # --- Escéptico, con las noticias de verdad y la exención de ADR-0021
    prop = Propuesta("COMPRA", entrada, stop, tp, confianza=max(s.min_confianza, 80),
                     rr=round(abs(tp - entrada) / abs(entrada - stop), 2),
                     radar=r, motivos=["DON: ensayo"])
    cap = s.max_spread_usd
    # Los dos vetos se piden a las MISMAS funciones que usa `_ciclo`, nunca a una constante.
    # Una versión anterior de este ensayo escribía `veto_tendencia=False` «porque está medido como
    # inocuo» y daba que los cuatro abrirían; dos horas después ese veto tumbó la señal real de
    # US100Cash. Se cambió a `True` y al retirarlo de DON volvió a mentir, ahora al revés. Un ensayo
    # que fija a mano un filtro no ensaya el sistema: ensaya lo que creía quien lo escribió.
    prop = esceptico(prop, spread, cap, s.min_rr,
                     noticia_alto_impacto=veta_noticia("DON", inf_n.alto_impacto),
                     veto_tendencia=veta_tendencia("DON"))
    todo &= paso(prop.accion == "COMPRA", "el Escéptico no la veta",
                 "; ".join(prop.vetos) or
                 f"R:R efectivo {prop.rr} · tendencia H4 {r.tend_h4:+d} D1 {r.tend_d1:+d} · "
                 f"noticia alto impacto: {inf_n.alto_impacto} (a DON no le aplica)")

    # --- el Jefe (confianza, sentimiento, LLM)
    #
    # Los MISMOS argumentos que le pasa `_ciclo`, incluidos los dos vetos. Dentro de `decidir` el
    # Escéptico corre por segunda vez, y si no los recibe los aplica por su cuenta: es el fallo del
    # ADR-0024. Es la tercera vez que este ensayo se desvía del vivo por fijar o por omitir un
    # argumento de veto, y las tres veces dijo lo contrario de lo que pasaba. Nada de valores a mano.
    dec = decidir(prop, inf_n, inf_s, spread, s, max_spread=cap, simbolo=sym,
                  veto_noticia=aplica_veto_noticia("DON"),
                  veto_tendencia=veta_tendencia("DON"))
    todo &= paso(dec.accion == "COMPRA", "el Jefe la mantiene",
                 f"confianza {dec.confianza} (mín. {limites(s, cap, sym).min_confianza}) · "
                 f"llm={dec.llm}" + (f" · {'; '.join(dec.vetos)}" if dec.vetos else ""))

    # --- el lote: la puerta que nadie ha probado nunca con DON
    d_sl, d_tp = abs(dec.entrada - dec.sl), abs(dec.tp - dec.entrada)
    riesgo_pct = min(s.riesgo_pct, float(dep.get("riesgo_pct", 0.0)))
    vol = lotes(cuenta.balance, riesgo_pct, d_sl, info.trade_tick_value, info.trade_tick_size,
                info.volume_min, info.volume_step, info.volume_max)
    if vol <= 0:
        r_min = info.volume_min * d_sl / info.trade_tick_size * info.trade_tick_value
        if r_min <= cuenta.balance * s.riesgo_pct / 100:
            vol = info.volume_min
    riesgo_usd = vol * d_sl / info.trade_tick_size * info.trade_tick_value
    todo &= paso(vol > 0, "el lote cabe en el riesgo",
                 f"{vol:g} lotes = {riesgo_usd:,.2f} USD ({riesgo_pct:g} % de {cuenta.balance:,.2f}) · "
                 f"mín {info.volume_min:g} paso {info.volume_step:g}")

    # --- anti-entrada tardía, con un estado limpio: ¿pasaría una señal recién nacida?
    ahora = dt.datetime.now(dt.timezone.utc)
    nace = h1.index[-1].to_pydatetime().replace(tzinfo=dt.timezone.utc) + dt.timedelta(hours=1)
    sen = sn.Senal(sym, "DON", "COMPRA", str(h1.index[-1]), float(atr),
                   nace_en=nace, precio_nace=precio, vela_seg=3600)
    ver = sn.revisar(EstadoFalso(), s, sen, tick.ask, ahora, 30, anotar=False)
    todo &= paso(ver.ok, "no llega tarde",
                 f"edad {ver.edad_min:.1f} min · movimiento {ver.mov_atr:+.2f} ATR · {ver.motivo}")

    # --- filtros duros, con el estado REAL de la cuenta
    hoy = dt.date.today()
    dia = mt.resumen_dia(hoy, simbolo=sym)
    ajenos = mt.cierres_ajenos_hoy(hoy)
    ctx = Contexto(modo=s.modo, cuenta_demo=mt.es_demo(), pausado=False, confianza=dec.confianza,
                   spread_usd=spread, posiciones_propias=len(m.posiciones_propias()),
                   ops_hoy=dia["ops_hoy"], pnl_hoy=dia["pnl_hoy"],
                   balance_inicio_dia=dia["balance_inicio_dia"], tiene_sl_tp=d_sl > 0 and d_tp > 0,
                   posiciones_globales=len(mt.posiciones_propias_todas()),
                   ops_hoy_global=mt.resumen_dia(hoy)["ops_hoy"],
                   perdidas_seguidas_hoy=mt.perdidas_seguidas_hoy(hoy),
                   cierres_ajenos_hoy=len(ajenos),
                   riesgo_abierto_usd=mt.riesgo_abierto_usd(), riesgo_nuevo_usd=riesgo_usd,
                   dist_sl=d_sl)
    lim = limites(s, cap, sym)
    ok_duros, motivo = puede_operar(ctx, lim)
    todo &= paso(ok_duros, "los filtros duros la dejan pasar",
                 motivo if not ok_duros else
                 f"SL {d_sl:,.2f} = {d_sl / spread:.1f} spreads (mín {lim.min_sl_spreads:g}) · "
                 f"posiciones propias {ctx.posiciones_propias} · cierres ajenos {len(ajenos)}")

    print(f"    {'' if todo else ROJO}→ {'ABRIRÍA' if todo else 'NO abriría'}{'' if todo else FIN}"
          f"  COMPRA {vol:g} @ {entrada:,.2f} · SL {stop:,.2f} · TP {tp:,.2f} · comentario 'mesa_don'")
    return todo


def main() -> int:
    s = load_settings()
    mt = MT5(s)
    mt.conectar()
    c = mt.cuenta()
    print(f"\n{'=' * 78}\nENSAYO DEL CAMINO DE UNA SEÑAL DON  —  no se abre ninguna orden\n{'=' * 78}")
    print(f"  cuenta {c.login} · {'DEMO' if mt.es_demo() else 'REAL'} · balance {c.balance:,.2f} · "
          f"magic {s.magic}")
    print(f"  {GRIS}la ruptura es fabricada; precio, spread, ATR, noticias, balance y límites son reales{FIN}")

    ahora = dt.datetime.now(dt.timezone.utc)
    ev, _ = news.calendario_cacheado(s.data_dir / "calendario.json", ahora)
    todos = {}
    for sym in s.simbolos:
        try:
            inf_n = news.analizar(s, ahora, sym, ev)
        except Exception as e:                       # la red no puede tumbar un ensayo
            inf_n = InformeNoticias(resumen=f"noticias no disponibles ({str(e)[:40]})", simbolo=sym)
        try:
            inf_s = sentiment.analizar(s, sym, mt)
        except Exception as e:
            inf_s = InformeSentimiento(resumen=f"sentimiento no disponible ({str(e)[:40]})",
                                       simbolo=sym, indicadores=[])
        todos[sym] = ensayar(s, mt, sym, inf_n, inf_s)

    print(f"\n{'=' * 78}")
    buenos = [k for k, v in todos.items() if v]
    malos = [k for k, v in todos.items() if not v]
    print(f"  el camino está entero en: {', '.join(buenos) if buenos else 'ninguno'}")
    if malos:
        print(f"  {ROJO}se corta en: {', '.join(malos)}{FIN}")
    print(f"\n  Recuerda: esto dice que la MECÁNICA funciona hoy, no que vaya a haber señal.")
    print(f"  Para saber por qué no la hay: python scripts/auditoria.py")
    mt.cerrar_conexion()
    return 0 if not malos else 1


if __name__ == "__main__":
    raise SystemExit(main())
