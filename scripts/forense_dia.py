"""Forense del dia: que hizo cada operacion desde que se abrio.

Reconstruye con velas M1 el recorrido de cada posicion abierta hoy, entre su entrada y su cierre
(o hasta ahora, si sigue abierta), y responde a una sola pregunta: cuanto llego a valer antes de
acabar como acabo.

La excursion se da en R, no solo en dolares. En dolares todo parece grande; en R se ve si la
operacion estuvo cerca de su objetivo o si el positivo fue ruido. R = la distancia al stop con el
que se abrio, asi que +1.00R seria ganar justo lo que se arriesgaba.

Trampa de siempre: `deal.time`, `order.time_setup` y el indice de `velas()` van en HORA DE SERVIDOR
(Europe/EET), no en UTC ni en local; y `velas()` cuenta hacia atras DESDE AHORA, asi que hay que
pedir desde ahora hasta la entrada, no solo la duracion de la operacion.

    python scripts/forense_dia.py          # hoy
    python scripts/forense_dia.py 3        # los ultimos 3 dias
"""
from __future__ import annotations

import io
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, ".")
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from mesa.config import load_settings
from mesa.mt5_client import MT5, TZ_SERVER

MAGIC = 7700000


def main(dias: int = 1) -> None:
    s = load_settings()
    mt = MT5(s)
    mt.conectar()
    tzl = ZoneInfo(s.tz_local)
    ahora = datetime.now(timezone.utc)

    def a_servidor(dt):   return dt.astimezone(TZ_SERVER).replace(tzinfo=None)
    def a_local(naive):   return naive.replace(tzinfo=TZ_SERVER).astimezone(tzl)
    def de_epoch(seg):    return datetime(1970, 1, 1) + timedelta(seconds=int(seg))

    ahora_srv = a_servidor(ahora)
    desde = a_servidor(ahora - timedelta(days=dias + 2))
    hasta = a_servidor(ahora + timedelta(days=1))
    deals = mt.mt5.history_deals_get(desde, hasta) or []
    ords = mt.mt5.history_orders_get(desde, hasta) or []
    vivas = {p.ticket: p for p in (mt.mt5.positions_get() or [])}
    corte = (ahora.astimezone(tzl) - timedelta(days=dias - 1)).date()

    # el stop con el que se abrio cada posicion: define su R
    sl_de = {o.position_id: o.sl for o in ords if o.type in (0, 1) and o.sl}

    pos: dict[int, dict] = {}
    for d in deals:
        if d.entry == mt.mt5.DEAL_ENTRY_IN:
            pos.setdefault(d.position_id, {})["in"] = d
        elif d.entry in (mt.mt5.DEAL_ENTRY_OUT, mt.mt5.DEAL_ENTRY_OUT_BY):
            pos.setdefault(d.position_id, {}).setdefault("out", []).append(d)

    filas = []
    for pid, p in pos.items():
        e = p.get("in")
        if e is None:
            continue
        t_in = de_epoch(e.time)
        if a_local(t_in).date() < corte:
            continue
        outs = p.get("out", [])
        viva = vivas.get(pid)
        t_out = de_epoch(max(o.time for o in outs)) if outs else ahora_srv
        signo = 1 if e.type == mt.mt5.DEAL_TYPE_BUY else -1

        # Velas desde la entrada hasta ahora, y de ahi el tramo que vivio la operacion.
        # El broker no guarda M1 indefinidamente: para una operacion de hace varios dias la peticion
        # falla en seco. Se baja de marco hasta encontrar uno que llegue. M5 pierde algo de precision
        # en el extremo exacto, y es preferible a no poder medir nada.
        minutos = int((ahora_srv - t_in).total_seconds() // 60) + 5
        tramo, marco = None, None
        for tf, paso in (("M1", 1), ("M5", 5), ("M15", 15)):
            try:
                v = mt.para(e.symbol).velas(tf, min(max(minutos // paso, 10), 20000), incluir_actual=True)
            except Exception:
                continue
            sub = v[(v.index >= t_in) & (v.index <= t_out)]
            if len(sub):
                tramo, marco = sub, tf
                break
        if tramo is None:
            print(f"{e.symbol} #{pid}: sin velas para reconstruir el tramo")
            continue
        mejor = tramo["high"].max() if signo > 0 else tramo["low"].min()
        t_mejor = tramo["high"].idxmax() if signo > 0 else tramo["low"].idxmin()
        peor = tramo["low"].min() if signo > 0 else tramo["high"].max()

        riesgo = abs(e.price - sl_de[pid]) if pid in sl_de else None
        res = (sum(o.profit + o.swap + o.commission for o in outs) + e.commission) if outs \
            else ((viva.profit + viva.swap) if viva else 0.0)
        filas.append(dict(
            pid=pid, sym=e.symbol, lado="COMPRA" if signo > 0 else "VENTA",
            t_in=a_local(t_in), t_out=a_local(t_out), horas=(t_out - t_in).total_seconds() / 3600,
            mfe=(mejor - e.price) * signo / riesgo if riesgo else None,
            mae=(peor - e.price) * signo / riesgo if riesgo else None,
            t_mejor=a_local(t_mejor), res=res, abierta=viva is not None, marco=marco,
            cerro_mesa=bool(outs) and {o.magic for o in outs} == {MAGIC}))

    filas.sort(key=lambda f: f["t_in"])
    print(f"Desde {corte} (hora {s.tz_local}) · {len(filas)} posiciones\n")
    print(f"{'instrumento':11} {'lado':6} {'abre':>11} {'cierra':>6} {'horas':>6} {'mejor':>8} "
          f"{'a las':>6} {'peor':>8} {'USD':>9}  cerro")
    print("-" * 95)
    for f in filas:
        quien = "ABIERTA" if f["abierta"] else ("la Mesa (SL/TP)" if f["cerro_mesa"] else "a mano / otro")
        mfe = f"{f['mfe']:>+7.2f}R" if f["mfe"] is not None else "      ?"
        mae = f"{f['mae']:>+7.2f}R" if f["mae"] is not None else "      ?"
        print(f"{f['sym']:11} {f['lado']:6} {f['t_in']:%d-%b %H:%M} {f['t_out']:%H:%M} {f['horas']:>6.1f} "
              f"{mfe} {f['t_mejor']:%H:%M} {mae} {f['res']:>+9.2f}  {quien} [{f['marco']}]")

    con_r = [f for f in filas if f["mfe"] is not None]
    perd = [f for f in con_r if f["res"] < 0]
    gan = [f for f in con_r if f["res"] > 0]
    print("-" * 95)
    print(f"resultado: {sum(f['res'] for f in filas):+,.2f} USD en {len(filas)} posiciones "
          f"({len(gan)} ganan, {len(perd)} pierden)")
    if perd:
        nunca = [f for f in perd if f["mfe"] <= 0]
        print(f"  perdedoras: {len(perd) - len(nunca)} SI estuvieron en positivo, {len(nunca)} nunca")
        print(f"    su mejor momento: medio {sum(f['mfe'] for f in perd) / len(perd):+.2f}R, "
              f"maximo {max(f['mfe'] for f in perd):+.2f}R")
    if gan:
        print(f"  ganadoras: mejor momento medio {sum(f['mfe'] for f in gan) / len(gan):+.2f}R")
    print()
    print("  La excursion se mide sobre el precio de las velas M1. Cerrar una venta se hace comprando")
    print("  al ask, asi que lo realizable es algo menor (un spread): no son dolares garantizados.")

    mt.cerrar_conexion()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
