"""CLI:  python -m mesa {servicio|ciclo|estado|test-telegram|prueba-demo|panel|miniapp}"""
from __future__ import annotations

import argparse
import logging
import sys
import time

from .config import load_settings
from . import instancia
from .journal import Estado, configurar_logs
from .mt5_client import MT5, MT5Error
from .runner import ciclo, procesar_comando, servicio
from .telegram import Telegram

log = logging.getLogger("mesa")


def _lock(s):
    """Evita dos servicios a la vez (Programador de tareas + manual)."""
    import msvcrt

    f = open(s.data_dir / "servicio.lock", "w")
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        print("Ya hay un servicio de la Mesa BTC corriendo.", file=sys.stderr)
        sys.exit(2)
    return f


def prueba_demo(s, mt: MT5, tg: Telegram, est: Estado) -> int:
    """Abre y cierra 1 orden de volumen mínimo con SL/TP. SOLO en cuenta demo, sea cual sea MODO."""
    if not mt.es_demo():
        print("ABORTADO: la cuenta conectada NO es demo.")
        return 1
    if mt.posiciones_propias():
        print("ABORTADO: ya hay posición propia abierta.")
        return 1
    info = mt.info()
    from .strategy import VENTANA, analizar
    from .runner import PARAMS

    prop = analizar(mt.velas("H1", VENTANA["H1"]), mt.velas("H4", VENTANA["H4"]), mt.velas("D1", VENTANA["D1"]),
                    mt.spread_usd(), PARAMS)
    a = prop.radar.atr_h4
    res = mt.abrir(1, info.volume_min, 1.5 * a, 3.0 * a, "mesa_btc PRUEBA")
    instancia.registrar(est, res["ticket"])      # para que la revisión de doble instancia no la dé por ajena
    print("ABIERTA", res)
    time.sleep(3)
    ps = [p for p in mt.posiciones_propias() if p.ticket == res["ticket"]]
    if not ps:
        print("La posición ya no está (¿cerrada por otro proceso?)")
        return 1
    p = ps[0]
    print(f"Verificada en MT5: #{p.ticket} vol {p.volume} SL {p.sl} TP {p.tp} magic {p.magic}")
    ok_sltp = p.sl > 0 and p.tp > 0
    cierre = mt.cerrar(p)
    print("CERRADA", cierre)
    tg.enviar(f"🧪 Mesa BTC prueba DEMO: abierta #{p.ticket} BUY {p.volume} @ {res['precio']:,.2f} "
              f"SL {p.sl:,.2f} TP {p.tp:,.2f} → cerrada @ {cierre['precio']:,.2f}. SL/TP en orden: {'sí' if ok_sltp else 'NO'}")
    return 0 if ok_sltp else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="mesa")
    ap.add_argument("cmd", choices=["servicio", "ciclo", "estado", "test-telegram", "prueba-demo", "panel",
                                    "miniapp"])
    a = ap.parse_args(argv)
    s = load_settings()
    configurar_logs(s.log_dir)
    tg = Telegram(s.tg_token, s.tg_chat_id)
    if a.cmd == "servicio":
        _lk = _lock(s)  # noqa: F841  (mantener el handle abierto)
        servicio(s)
        return 0
    if a.cmd == "panel":
        from .panel import crear_servidor
        srv = crear_servidor(s.data_dir, s.log_dir, port=s.panel_port)
        print(f"Panel (solo lectura) en http://127.0.0.1:{s.panel_port}  — Ctrl+C para salir")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0
    if a.cmd == "miniapp":
        # publica la Mini App (solo lectura) que ya sirve el servicio y pone el botón en el chat
        from .config import ROOT
        from .miniapp import crear_servidor
        from .tunel import abrir
        import urllib.error
        import urllib.request as _ur
        try:
            _ur.urlopen(f"http://127.0.0.1:{s.miniapp_port}/app", timeout=3).read(1)
            propio = None
            print(f"Mini App ya servida por el servicio en el puerto {s.miniapp_port}.")
        except (urllib.error.URLError, OSError):
            propio = crear_servidor(s.data_dir, s.tg_token, s.tg_chat_id, port=s.miniapp_port)
            import threading as _th
            _th.Thread(target=propio.serve_forever, daemon=True).start()
            print(f"El servicio no estaba sirviendo la Mini App: la levanto yo en el puerto {s.miniapp_port}.")
        print(f"Local: http://127.0.0.1:{s.miniapp_port}/app   (abriendo el túnel…)")
        proc = abrir(ROOT, s.miniapp_port, s.tg_token, s.tg_chat_id)
        if proc is None:
            return 1
        try:
            proc.wait()
        except KeyboardInterrupt:
            proc.terminate()
        return 0
    if a.cmd == "test-telegram":
        mid = tg.enviar("🏦 Mesa BTC: prueba de conexión con Telegram ✅")
        print("message_id:", mid)
        return 0 if mid else 1
    mt = MT5(s)
    try:
        mt.conectar()
        est = Estado(s.data_dir / "state.json")
        if a.cmd == "ciclo":
            fila = ciclo(s, mt, tg, est)
            print({k: fila.get(k) for k in ("ts_local", "accion", "confianza", "confianza_det", "spread_usd", "vetos", "motivo_ejecucion")})
        elif a.cmd == "estado":
            print(procesar_comando("/estado", s, mt, est))
        elif a.cmd == "prueba-demo":
            return prueba_demo(s, mt, tg, est)
    except MT5Error as e:
        log.error("MT5: %s", e)
        return 1
    finally:
        mt.cerrar_conexion()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
