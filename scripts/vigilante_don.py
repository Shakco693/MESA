"""Vigilante del hueco entre la señal y la orden.

Por qué existe. El 17-dic-2026 DON produjo sus dos primeras señales en vivo —US100Cash, 10:00 y
11:00 hora local— y un veto mató las dos. Nadie se enteró en el momento: se supo horas después,
leyendo `data/decisiones.csv` a mano. Entre una señal perdida y saberlo pasaron 47 minutos la primera
vez, y la segunda murió dentro de esa misma ventana.

La Mesa ya tiene dos vigilantes y ninguno mira esto:
  * `scripts/guardian.py` relanza el servicio si se cae — vigila que el proceso VIVA;
  * `mesa/vigilancia.py` aplica las reglas de corte por caída y racha — vigila que la estrategia GANE.
Entre los dos queda el hueco que importa cuando una familia no abre: **que haya ruptura y no salga
orden**. Eso es lo que vigila esto.

Avisa de dos cosas, y de ninguna más:

  1. **APERTURA** — la Mesa (magic 7700000, y solo ese) abre una posición. Con su ticket, precio, SL,
     TP y riesgo.
  2. **RUPTURA SIN ORDEN** — cierra una vela H1 en la que DON tenía ruptura y régimen, y no hay orden.
     Con el `motivo_ejecucion` que la Mesa escribió, que es la razón real y no una conjetura.

Lo que NO hace: no abre, no cierra, no modifica y no toca `data/state.json`. Solo mira y cuenta. Se
puede matar en cualquier momento sin consecuencias.

    python scripts/vigilante_don.py              # avisa del primer suceso y termina
    python scripts/vigilante_don.py --seguir     # se queda vigilando indefinidamente
    python scripts/vigilante_don.py --horas 3    # se rinde a las 3 horas si no pasa nada

Termina con 0 si vio una apertura, 2 si vio una ruptura sin orden, 3 si se agotó el tiempo sin nada.
Esos códigos son para que un agente o el Programador de tareas sepan qué pasó sin leer el texto.
"""
import argparse
import datetime as dt
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from mesa import estrategia_don as don                      # noqa: E402
from mesa.config import load_settings                       # noqa: E402
from mesa.mt5_client import MT5                             # noqa: E402
from mesa.telegram import Telegram                          # noqa: E402

RAIZ = pathlib.Path(__file__).resolve().parent.parent
BITACORA = RAIZ / "logs" / "vigilante.log"
APERTURA, RUPTURA_SIN_ORDEN, SIN_NADA = 0, 2, 3


def anotar(texto: str, tg: Telegram | None = None, a_telegram: bool = False) -> None:
    linea = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {texto}"
    print(linea, flush=True)
    BITACORA.parent.mkdir(exist_ok=True)
    with BITACORA.open("a", encoding="utf-8") as f:
        f.write(linea + "\n")
    # `Telegram.activo` es una PROPIEDAD, no un método: escribir `tg.activo()` lanza un TypeError, y
    # lo haría justo al intentar mandar la alerta — la única vez que este camino se recorre. Y además
    # `enviar` ya comprueba `activo` por su cuenta y no revienta si falta la configuración, así que
    # aquí no hace falta preguntar nada.
    if a_telegram and tg is not None:
        try:
            tg.enviar(texto)
        except Exception as e:                       # la red no puede tumbar al vigilante
            print(f"    (telegram falló: {str(e)[:80]})", flush=True)


def motivo_de(sym: str, desde: dt.datetime) -> str:
    """Lo que la Mesa escribió sobre esta señal en `decisiones.csv`. Se lee el CSV y no se reinventa
    el razonamiento: la razón real la tiene quien decidió, y aquí solo se transcribe."""
    import pandas as pd
    try:
        h = pd.read_csv(RAIZ / "data" / "decisiones.csv", encoding="utf-8",
                        on_bad_lines="skip", low_memory=False)
        h["ts_utc"] = pd.to_datetime(h.ts_utc, errors="coerce", utc=True)
        g = h[(h.simbolo == sym) & (h.ts_utc >= desde)]
        g = g[g["don"].astype(str).str.contains("COMPRA", na=False)]
        if len(g):
            return str(g.iloc[-1].motivo_ejecucion)[:200]
        g2 = h[(h.simbolo == sym) & (h.ts_utc >= desde)]
        if len(g2):
            return f"la Mesa no llegó a proponerla · don: {str(g2.iloc[-1]['don'])[:120]}"
    except Exception as e:
        return f"(no se pudo leer decisiones.csv: {str(e)[:60]})"
    return "(sin filas en decisiones.csv para esa ventana)"


def reportar_aperturas(mt: MT5, vistos: set, tg, a_telegram: bool = True) -> list:
    """Informa de las posiciones NUESTRAS que no se habían visto. Devuelve las nuevas."""
    nuevas = [p for p in mt.posiciones_propias_todas() if p.ticket not in vistos]
    for p in nuevas:
        vistos.add(p.ticket)
        anotar(f"🟢 LA MESA ABRIÓ · {p.symbol} {'COMPRA' if p.type == 0 else 'VENTA'} "
               f"{p.volume:g} @ {p.price_open:,.2f} · SL {p.sl:,.2f} ({abs(p.price_open - p.sl):,.2f}) · "
               f"TP {p.tp:,.2f} · ticket {p.ticket} · «{p.comment}»", tg, a_telegram=a_telegram)
    return nuevas


def espera_a_la_mesa(mt: MT5, sym: str, segundos: int) -> bool:
    """Le da a la Mesa tiempo de cerrar su ciclo y colocar la orden antes de denunciarla.

    Sondea en vez de dormir del tirón, para no retrasar el aviso bueno. El margen tiene que cubrir un
    ciclo entero y sobrar: el 17-dic-2026, con una espera fija de 20 s, el vigilante gritó «ruptura
    sin orden» UN SEGUNDO antes de que la Mesa registrara su primera operación. Una alarma que salta
    justo cuando todo ha ido bien es peor que no tener alarma: enseña a no creerla."""
    fin = time.monotonic() + segundos
    while True:
        if any(p.symbol == sym for p in mt.posiciones_propias_todas()):
            return True
        if time.monotonic() >= fin:
            return False
        time.sleep(3)


def hay_ruptura(mt: MT5, sym: str) -> tuple[bool, object, str]:
    """¿La última vela H1 CERRADA rompe el canal con régimen alcista?

    Se llama a `don.evaluar` —la misma función que usa el servicio— con `usadas=None` a propósito:
    aquí interesa si HABÍA ruptura, no si la Mesa ya la había mirado. Si se le pasaran las usadas,
    el vigilante se callaría justo en el caso que hay que vigilar."""
    m = mt.para(sym)
    p = don.params_desplegados(sym)
    h1 = m.velas("H1", don.VELAS_H1)
    d1 = m.velas("D1", max(p.regimen_dias + 60, 400)) if p.regimen_dias else None
    sig, _ = don.evaluar(h1, p, None, d1)
    return sig is not None, h1.index[-1], (sig.motivo if sig else "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seguir", action="store_true", help="no termina al primer suceso")
    ap.add_argument("--horas", type=float, default=6.0, help="se rinde pasadas estas horas (0 = nunca)")
    ap.add_argument("--cada", type=int, default=45, help="segundos entre comprobaciones")
    ap.add_argument("--margen", type=int, default=120,
                    help="segundos que se le conceden a la Mesa para abrir antes de denunciar")
    ap.add_argument("--sin-telegram", action="store_true")
    a = ap.parse_args()

    s = load_settings()
    mt = MT5(s)
    mt.conectar()
    tg = None if a.sin_telegram else Telegram(s.tg_token, s.tg_chat_id)
    arranque = dt.datetime.now(dt.timezone.utc)
    limite = arranque + dt.timedelta(hours=a.horas) if a.horas > 0 else None

    vistos = {p.ticket for p in mt.posiciones_propias_todas()}
    velas_avisadas: dict[str, object] = {}
    # La vela que ya está cerrada al arrancar no se denuncia: el vigilante informa de lo que pasa
    # MIENTRAS mira, no de lo que encontró hecho. Si no, al arrancarlo siempre saltaría una alarma
    # por la última ruptura del día, que es ruido y acaba enseñando a ignorarlo.
    for sym in s.simbolos:
        try:
            _, vela, _ = hay_ruptura(mt, sym)
            velas_avisadas[sym] = vela
        except Exception:
            velas_avisadas[sym] = None

    anotar(f"vigilante en marcha · {len(vistos)} posiciones propias ya abiertas · "
           f"cada {a.cada}s · {'sin límite' if not limite else f'hasta las {limite.astimezone():%H:%M}'}", tg)

    salida = SIN_NADA
    try:
        while True:
            if limite and dt.datetime.now(dt.timezone.utc) >= limite:
                # El resumen tiene que coincidir con el código de salida. Con --seguir el vigilante
                # puede haber avisado de varias aperturas y acabar por tiempo: decir «sin nada que
                # contar» y salir con 0 (= apertura) es contradecirse en la misma línea.
                hubo = {APERTURA: "tras avisar de al menos una apertura",
                        RUPTURA_SIN_ORDEN: "tras avisar de al menos una ruptura sin orden",
                        SIN_NADA: "sin nada que contar"}[salida]
                anotar(f"se acabó el tiempo ({a.horas:g} h) {hubo}.", tg)
                return salida

            # --- 1. ¿abrió la Mesa?
            if reportar_aperturas(mt, vistos, tg):
                salida = APERTURA
                if not a.seguir:
                    return salida

            # --- 2. ¿cerró una vela con ruptura y sin orden?
            for sym in s.simbolos:
                try:
                    rompe, vela, motivo = hay_ruptura(mt, sym)
                except Exception as e:                       # MT5 puede fallar un tick; no se cae
                    anotar(f"aviso: no se pudo evaluar {sym}: {str(e)[:80]}", tg)
                    continue
                if vela == velas_avisadas.get(sym):
                    continue
                velas_avisadas[sym] = vela
                if not rompe:
                    continue
                # Margen para que la Mesa cierre su ciclo y coloque la orden antes de juzgarla.
                if espera_a_la_mesa(mt, sym, a.margen):
                    if reportar_aperturas(mt, vistos, tg):    # se informa aquí, no dentro de 40 s
                        salida = APERTURA
                        if not a.seguir:
                            return salida
                    continue
                por_que = motivo_de(sym, arranque - dt.timedelta(minutes=5))
                anotar(f"⚠️ RUPTURA SIN ORDEN · {sym} · vela {vela:%d-%b %H:%M} · {motivo[:90]}\n"
                       f"    la Mesa no abrió: {por_que}", tg, a_telegram=True)
                salida = RUPTURA_SIN_ORDEN
                if not a.seguir:
                    return salida

            time.sleep(a.cada)
    except KeyboardInterrupt:
        anotar("vigilante detenido a mano.", tg)
        return salida
    finally:
        mt.cerrar_conexion()


if __name__ == "__main__":
    raise SystemExit(main())
