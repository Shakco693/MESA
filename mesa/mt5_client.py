"""Acceso a MT5. Solo gestiona posiciones con NUESTRO magic (7700000); jamás toca las de otros EAs/bots."""
from __future__ import annotations

import copy
import functools
import logging
import threading
import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

log = logging.getLogger("mesa.mt5")
_MT5_LOCK = threading.RLock()


def _locked(fn):
    @functools.wraps(fn)
    def _wrap(*a, **kw):
        with _MT5_LOCK:
            return fn(*a, **kw)
    return _wrap
TZ_SERVER = ZoneInfo("Europe/Athens")       # XM = EET/EEST


class MT5Error(RuntimeError):
    pass


class MT5:
    def __init__(self, settings, symbol: str | None = None):
        import MetaTrader5 as mt5

        self.mt5 = mt5
        self.s = settings
        self.symbol = symbol or settings.symbol

    def para(self, symbol: str) -> "MT5":
        """Misma conexión (el paquete MetaTrader5 es global al proceso), otro instrumento."""
        m = copy.copy(self)
        m.symbol = symbol
        return m

    # ------------------------------------------------------------ conexión
    @_locked
    def conectar(self) -> None:
        kw = {}
        if self.s.mt5_path:
            kw["path"] = self.s.mt5_path
        if self.s.mt5_login:
            kw.update(login=self.s.mt5_login, password=self.s.mt5_password, server=self.s.mt5_server)
        try:
            self.mt5.shutdown()        # suelta una conexión IPC rota (p. ej. si el terminal se reinició)
        except Exception:
            pass
        if not self.mt5.initialize(**kw):
            raise MT5Error(f"initialize: {self.mt5.last_error()}")
        for sym in dict.fromkeys([self.symbol, *getattr(self.s, "simbolos", [])]):
            if not self.mt5.symbol_select(sym, True):
                raise MT5Error(f"symbol_select {sym}: {self.mt5.last_error()}")
        a = self.cuenta()
        log.info("MT5 conectado: cuenta %s %s demo=%s balance=%.2f", a.login, a.server, self.es_demo(), a.balance)

    @_locked
    def viva(self) -> bool:
        """True si el terminal responde por IPC."""
        try:
            return self.mt5.terminal_info() is not None and self.mt5.account_info() is not None
        except Exception:
            return False

    @_locked
    def cerrar_conexion(self) -> None:
        self.mt5.shutdown()

    @_locked
    def cuenta(self):
        a = self.mt5.account_info()
        if a is None:
            raise MT5Error(f"account_info: {self.mt5.last_error()}")
        return a

    def es_demo(self) -> bool:
        return self.cuenta().trade_mode == self.mt5.ACCOUNT_TRADE_MODE_DEMO

    # --------------------------------------------------------------- datos
    @_locked
    def velas(self, tf: str, n: int, incluir_actual: bool = False) -> pd.DataFrame:
        """Solo velas CERRADAS (desde la posición 1), índice = hora de servidor naive.
        incluir_actual=True añade la vela EN FORMACIÓN: SOLO para mostrar (puntuación en vivo), nunca para decidir."""
        tfm = {"M1": self.mt5.TIMEFRAME_M1, "M5": self.mt5.TIMEFRAME_M5, "M15": self.mt5.TIMEFRAME_M15,
               "H1": self.mt5.TIMEFRAME_H1,
               "H4": self.mt5.TIMEFRAME_H4, "D1": self.mt5.TIMEFRAME_D1}[tf]
        r = self.mt5.copy_rates_from_pos(self.symbol, tfm, 0 if incluir_actual else 1, n)
        if r is None or len(r) == 0:
            raise MT5Error(f"copy_rates {tf}: {self.mt5.last_error()}")
        df = pd.DataFrame(r)
        df["time"] = pd.to_datetime(df["time"], unit="s")
        return df.set_index("time")[["open", "high", "low", "close"]]

    @_locked
    def tick(self):
        t = self.mt5.symbol_info_tick(self.symbol)
        if t is None:
            raise MT5Error(f"tick: {self.mt5.last_error()}")
        return t

    def spread_usd(self) -> float:
        t = self.tick()
        return float(t.ask - t.bid)

    @_locked
    def info(self):
        return self.mt5.symbol_info(self.symbol)

    @_locked
    def mercado_abierto(self, referencia: str = "BTCUSD", max_seg: int = 900) -> bool:
        """Abierto si su último tick no es más viejo que `max_seg` respecto al de BTCUSD (cotiza 24/7).
        Así se salta Nasdaq/Oro/EURUSD en fin de semana, festivos y la pausa diaria, sin tablas de horarios."""
        if self.symbol == referencia:
            return True
        t, ref = self.mt5.symbol_info_tick(self.symbol), self.mt5.symbol_info_tick(referencia)
        if t is None or ref is None:
            return False
        info = self.info()
        if info is None or info.trade_mode == self.mt5.SYMBOL_TRADE_MODE_DISABLED:
            return False
        return ref.time - t.time <= max_seg

    # ---------------------------------------------------------- posiciones
    def _lista(self, r, que: str) -> list:
        """None = error de MT5, no "cero": leído como vacío, los límites (posiciones, stop diario, riesgo abierto,
        conflictos de cuenta) saldrían limpios justo cuando no hay datos. Sin datos no se opera."""
        if r is None:
            err = self.mt5.last_error()
            if not err or err[0] != 1:                # 1 = RES_S_OK: consulta correcta sin resultados
                raise MT5Error(f"{que}: {err}")
            return []
        return list(r)

    @_locked
    def posiciones_propias(self) -> list:
        """Posiciones propias (magic) de ESTE instrumento."""
        ps = self._lista(self.mt5.positions_get(symbol=self.symbol), "positions_get")
        return [p for p in ps if p.magic == self.s.magic]

    @_locked
    def posiciones_simbolo(self) -> list:
        """Todas las posiciones abiertas en ESTE instrumento (cualquier magic/EA o manual)."""
        return self._lista(self.mt5.positions_get(symbol=self.symbol), "positions_get")

    @_locked
    def posiciones_propias_todas(self) -> list:
        """Posiciones propias (magic) de todos los instrumentos. Las de otros EAs/bots nunca aparecen aquí."""
        return [p for p in self._lista(self.mt5.positions_get(), "positions_get") if p.magic == self.s.magic]

    @_locked
    def posiciones_cuenta(self) -> list:
        """Todas las posiciones abiertas en la cuenta (todos los símbolos y cualquier magic/EA o manual)."""
        return self._lista(self.mt5.positions_get(), "positions_get")

    @_locked
    def _deals_cuenta(self, dias: int = 3) -> list:
        hasta = datetime.now(timezone.utc) + timedelta(days=1)
        desde = hasta - timedelta(days=dias + 1)
        return self._lista(self.mt5.history_deals_get(desde, hasta), "history_deals_get")

    @_locked
    def _deals_posicion(self, position_id: int) -> list:
        """Historial de una posición concreta, para recuperar aperturas anteriores a la ventana reciente."""
        return self._lista(self.mt5.history_deals_get(position=int(position_id)), "history_deals_get")

    @_locked
    def _deals_propios(self, dias: int = 3) -> list:
        hasta = datetime.now(timezone.utc) + timedelta(days=1)
        desde = hasta - timedelta(days=dias + 1)
        ds = self._lista(self.mt5.history_deals_get(desde, hasta), "history_deals_get")
        # Una posición ABIERTA por la Mesa sigue siendo suya aunque la cierre otro (cierre manual, otro EA como
        # BOT_Cierre_Positivo): ese deal de salida lleva otro magic, pero el mismo position_id. Sin esto el PnL del
        # día, el stop diario y la racha de pérdidas ignoraban esos cierres.
        propias = {d.position_id for d in ds if d.magic == self.s.magic and d.entry == self.mt5.DEAL_ENTRY_IN}
        con_entrada = {getattr(d, "position_id", None) for d in ds if d.entry == self.mt5.DEAL_ENTRY_IN}
        for d in ds:                 # DON, DIA y F2 mantienen días o semanas: su entrada puede quedar fuera de la ventana
            pid = getattr(d, "position_id", None)
            if d.magic != self.s.magic and pid and pid not in con_entrada and self._la_abrio_la_mesa(pid):
                propias.add(pid)
        return [d for d in ds if d.magic == self.s.magic or getattr(d, "position_id", None) in propias]

    def _la_abrio_la_mesa(self, position_id: int) -> bool:
        memo = self.__dict__.setdefault("_origen", {})
        if position_id not in memo:
            memo[position_id] = any(d.entry == self.mt5.DEAL_ENTRY_IN and d.magic == self.s.magic
                                    for d in self._deals_posicion(position_id))
        return memo[position_id]

    def _ahora_servidor_epoch(self) -> float:
        """Ahora mismo en el mismo reloj que usan los deals (hora de servidor guardada como si fuera UTC)."""
        return (datetime.now(TZ_SERVER).replace(tzinfo=None) - datetime(1970, 1, 1)).total_seconds()

    def entradas_recientes(self, segundos: int) -> list:
        """Deals de APERTURA con nuestro magic en los últimos `segundos`. Para detectar otra Mesa
        operando la misma cuenta: solo apertura, porque un cierre puede venir de otro EA o de mano."""
        hasta = datetime.now(timezone.utc) + timedelta(days=1)
        ds = self._lista(self.mt5.history_deals_get(hasta - timedelta(days=2), hasta), "history_deals_get")
        corte = self._ahora_servidor_epoch() - segundos
        return [d for d in ds if d.magic == self.s.magic and d.entry == self.mt5.DEAL_ENTRY_IN and d.time >= corte]

    def _dia_local(self, ts_server_epoch: int):
        naive = datetime(1970, 1, 1) + timedelta(seconds=int(ts_server_epoch))
        return naive.replace(tzinfo=TZ_SERVER).astimezone(ZoneInfo(self.s.tz_local)).date()

    def resumen_dia(self, hoy_local, simbolo: str | None = None) -> dict:
        """ops_hoy: entradas de hoy de `simbolo` (None = todos). PnL hoy y balance al inicio del día: GLOBALES
        (todos los instrumentos propios), porque el stop diario (−0,75 %) es de toda la Mesa."""
        deals = [d for d in self._deals_propios() if self._dia_local(d.time) == hoy_local]
        # las órdenes de comprobación de conexión ("PRUEBA", `python -m mesa prueba`) no son operaciones de trading:
        # no consumen el cupo diario (su PnL sí cuenta para el stop diario)
        ops = sum(1 for d in deals if d.entry == self.mt5.DEAL_ENTRY_IN and d.magic == self.s.magic
                  and "PRUEBA" not in str(getattr(d, "comment", "") or "").upper()
                  and (simbolo is None or d.symbol == simbolo))
        realizado = sum(d.profit + d.swap + d.commission + getattr(d, "fee", 0.0)
                        for d in deals if d.entry in (self.mt5.DEAL_ENTRY_OUT, self.mt5.DEAL_ENTRY_INOUT, self.mt5.DEAL_ENTRY_OUT_BY))
        flotante = sum(p.profit + p.swap for p in self.posiciones_propias_todas())
        bal = self.cuenta().balance
        return {"ops_hoy": ops, "realizado": realizado, "flotante": flotante, "pnl_hoy": realizado + flotante,
                "balance_inicio_dia": bal - realizado,
                "operaciones": self.operaciones_dia(hoy_local, simbolo) if simbolo is None else []}

    def resumen_dia_cuenta(self, hoy_local) -> dict:
        """PnL diario de TODA la cuenta (todos los magics/EAs + manual): realizado hoy + flotante actual."""
        deals = [d for d in self._deals_cuenta() if self._dia_local(d.time) == hoy_local]
        realizado = sum(
            d.profit + d.swap + d.commission + getattr(d, "fee", 0.0)
            for d in deals
            if getattr(d, "type", 0) in (0, 1)
            and d.entry in (self.mt5.DEAL_ENTRY_OUT, self.mt5.DEAL_ENTRY_INOUT, self.mt5.DEAL_ENTRY_OUT_BY)
        )
        abiertas = self.posiciones_cuenta()
        flotante = sum(float(getattr(p, "profit", 0.0) or 0.0) + float(getattr(p, "swap", 0.0) or 0.0) for p in abiertas)
        cta = self.cuenta()
        bal = float(getattr(cta, "balance", 0.0) or 0.0)
        eq = float(getattr(cta, "equity", bal + flotante) or (bal + flotante))
        return {
            "realizado": realizado,
            "flotante": flotante,
            "pnl_hoy": realizado + flotante,
            "balance_inicio_dia": bal - realizado,
            "equity": eq,
        }

    def operaciones_dia(self, hoy_local, simbolo: str | None = None) -> list[dict]:
        """Posiciones de la Mesa ABIERTAS hoy (hora local), con su resultado neto y quién las cerró.
        prueba=True: orden de comprobación de conexión (comentario 'PRUEBA'), no una operación de trading."""
        ds = self._deals_propios()
        abiertas = {p.ticket: p for p in self.posiciones_propias_todas()}
        out = []
        for e in ds:
            if (e.entry != self.mt5.DEAL_ENTRY_IN or e.magic != self.s.magic or self._dia_local(e.time) != hoy_local
                    or (simbolo is not None and e.symbol != simbolo)):
                continue
            salidas = [d for d in ds if d.position_id == e.position_id and d.entry != self.mt5.DEAL_ENTRY_IN]
            neto = sum(d.profit + d.swap + d.commission + getattr(d, "fee", 0.0) for d in salidas + [e])
            p = abiertas.get(e.position_id)
            if p is not None:
                estado, neto, por = "abierta", neto + p.profit + p.swap, ""
            else:
                estado = "cerrada" if salidas else "—"
                ext = [d for d in salidas if d.magic != self.s.magic]
                # reason del deal: 0 terminal, 1 móvil, 2 web = a mano; 3 = un EA (magic 0 si el EA no pone magic)
                if not ext:
                    por = "mesa"
                elif all(getattr(d, "reason", 0) in (0, 1, 2) for d in ext):
                    por = "manual"
                elif any(getattr(d, "reason", 0) in (4, 5) for d in ext):
                    por = "SL/TP"
                else:
                    por = "otro EA" + (f" (magic {ext[0].magic})" if ext[0].magic else " sin magic")
            hora = (datetime(1970, 1, 1) + timedelta(seconds=int(e.time))).replace(tzinfo=TZ_SERVER)                 .astimezone(ZoneInfo(self.s.tz_local))
            ts_ref = max((int(d.time) for d in salidas), default=int(e.time))
            ts_utc = (datetime(1970, 1, 1) + timedelta(seconds=ts_ref)).replace(tzinfo=TZ_SERVER).astimezone(timezone.utc).isoformat(timespec="seconds")
            out.append({"ticket": e.position_id, "simbolo": e.symbol, "lado": "COMPRA" if e.type == 0 else "VENTA",
                        "volumen": e.volume, "precio": e.price, "hora": hora.strftime("%H:%M"), "estado": estado,
                        "cerrada_por": por, "resultado": round(neto, 2),
                        "magic": int(getattr(e, "magic", 0) or 0), "comentario": str(getattr(e, "comment", "") or ""),
                        "ts_utc": ts_utc,
                        "prueba": "PRUEBA" in (e.comment or "").upper()})
        return sorted(out, key=lambda x: x["hora"])

    def operaciones_cerradas_recientes(self, dias: int = 3) -> list[dict]:
        """Posiciones propias cerradas en los últimos `dias` días (incluye runners abiertos en días previos)."""
        ds = self._deals_propios(dias=dias)
        abiertas = {p.ticket for p in self.posiciones_propias_todas()}
        out = []
        for e in ds:
            if e.entry != self.mt5.DEAL_ENTRY_IN or e.magic != self.s.magic:
                continue
            if e.position_id in abiertas:
                continue
            salidas = [d for d in ds if d.position_id == e.position_id and d.entry != self.mt5.DEAL_ENTRY_IN]
            if not salidas:
                continue
            if "PRUEBA" in (e.comment or "").upper():
                continue
            neto = sum(d.profit + d.swap + d.commission + getattr(d, "fee", 0.0) for d in salidas + [e])
            ext = [d for d in salidas if d.magic != self.s.magic]
            if not ext:
                por = "mesa"
            elif all(getattr(d, "reason", 0) in (0, 1, 2) for d in ext):
                por = "manual"
            elif any(getattr(d, "reason", 0) in (4, 5) for d in ext):
                por = "SL/TP"
            else:
                por = "otro EA" + (f" (magic {ext[0].magic})" if ext[0].magic else " sin magic")
            ts_ref = max(int(d.time) for d in salidas)
            ts_utc = (datetime(1970, 1, 1) + timedelta(seconds=ts_ref)).replace(tzinfo=TZ_SERVER).astimezone(timezone.utc).isoformat(timespec="seconds")
            out.append({
                "ticket": e.position_id,
                "simbolo": e.symbol,
                "lado": "COMPRA" if e.type == 0 else "VENTA",
                "volumen": e.volume,
                "precio": e.price,
                "estado": "cerrada",
                "cerrada_por": por,
                "resultado": round(neto, 2),
                "magic": int(getattr(e, "magic", 0) or 0),
                "comentario": str(getattr(e, "comment", "") or ""),
                "ts_utc": ts_utc,
                "prueba": False,
            })
        return out

    def cierres_ajenos_hoy(self, hoy_local) -> list[dict]:
        """Posiciones NUESTRAS que ha cerrado otro, hoy. Ni la Mesa ni su SL/TP.

        Existe por el EA `BOT_Cierre_Positivo` (CLOSED.ex5) que corre en este mismo terminal: cierra
        cualquier posición de CUALQUIER magic en cuanto gana 10 USD (InpMagicFiltro = -1). Lleva 76
        cierres registrados en el log del terminal.

        Para DON eso no es una molestia, es incompatible: al 0,10 % de riesgo 1 R son ~85 USD, así que
        un techo de 10 USD corta toda ganadora en +0,12 R mientras las perdedoras siguen costando 1 R.
        Medido sobre las 1.438 operaciones de 24 años, el PF pasa de 1,76 a 0,04 y el total de
        +74.349 USD a -93.185. Si eso está activo, abrir más operaciones solo alimenta la fuga."""
        return [o for o in self.operaciones_dia(hoy_local)
                if o["estado"] == "cerrada" and o["cerrada_por"] not in (("mesa", "SL/TP") if getattr(getattr(self, "s", None), "cierres_manuales_cuentan", True)
                                                else ("mesa", "SL/TP", "manual")) and not o["prueba"]]

    def riesgo_abierto_usd(self) -> float:
        """Pérdida (USD) si saltan los SL de TODAS las posiciones propias. Un SL ya en ganancia cuenta 0;
        una posición sin SL cuenta como riesgo infinito (bloquea abrir más)."""
        total = 0.0
        for p in self.posiciones_propias_todas():
            if not p.sl:
                return float("inf")
            info = self.mt5.symbol_info(p.symbol)
            lado = 1 if p.type == self.mt5.POSITION_TYPE_BUY else -1
            dist = max(0.0, (p.price_open - p.sl) * lado)
            total += dist * p.volume / info.trade_tick_size * info.trade_tick_value
        return total

    def riesgo_abierto_cuenta_usd(self, riesgo_fallback_pct: float = 0.25) -> float:
        """Pérdida (USD) si saltan los SL de TODAS las posiciones abiertas en la cuenta (todos los bots/manual).
        Si una posición no tiene SL (o falta symbol_info), usa un fallback conservador de riesgo_fallback_pct% del equity."""
        abiertas = self.posiciones_cuenta()
        if not abiertas:
            return 0.0
        cta = self.cuenta()
        base = float(getattr(cta, "equity", 0.0) or getattr(cta, "balance", 0.0) or 0.0)
        fallback_usd = max(0.0, base * float(riesgo_fallback_pct) / 100.0)
        total = 0.0
        for p in abiertas:
            sl = float(getattr(p, "sl", 0.0) or 0.0)
            if sl <= 0:
                total += fallback_usd
                continue
            info = self.mt5.symbol_info(p.symbol)
            if info is None or not getattr(info, "trade_tick_size", 0) or not getattr(info, "trade_tick_value", 0):
                total += fallback_usd
                continue
            lado = 1 if p.type == self.mt5.POSITION_TYPE_BUY else -1
            ref = float(getattr(p, "price_open", 0.0) or 0.0)
            dist = max(0.0, (ref - sl) * lado)
            total += dist * float(p.volume) / float(info.trade_tick_size) * float(info.trade_tick_value)
        return total

    def perdidas_seguidas_hoy(self, hoy_local) -> int:
        """Racha final de posiciones propias cerradas HOY (todas) con resultado neto < 0."""
        netos: dict[int, list] = {}
        for d in self._deals_propios():
            if self._dia_local(d.time) != hoy_local or d.entry == self.mt5.DEAL_ENTRY_IN:
                continue
            r = netos.setdefault(d.position_id, [d.time, 0.0])
            r[0] = max(r[0], d.time)
            r[1] += d.profit + d.swap + d.commission + getattr(d, "fee", 0.0)
        racha = 0
        for _, neto in sorted(netos.values()):
            racha = racha + 1 if neto < 0 else 0
        return racha

    def perdidas_simbolo_hoy(self, hoy_local, symbol: str | None = None) -> int:
        """Número de posiciones propias cerradas HOY en symbol con resultado neto < 0."""
        sym = symbol or self.symbol
        netos: dict[int, float] = {}
        for d in self._deals_propios():
            if getattr(d, "symbol", None) != sym:
                continue
            if self._dia_local(d.time) != hoy_local or d.entry == self.mt5.DEAL_ENTRY_IN:
                continue
            netos[d.position_id] = netos.get(d.position_id, 0.0) + (
                d.profit + d.swap + d.commission + getattr(d, "fee", 0.0)
            )
        return sum(1 for neto in netos.values() if neto < 0)

    # -------------------------------------------------------------- órdenes
    def _filling(self, symbol: str | None = None) -> int:
        fm = self.mt5.symbol_info(symbol or self.symbol).filling_mode
        if fm & 1:
            return self.mt5.ORDER_FILLING_FOK
        if fm & 2:
            return self.mt5.ORDER_FILLING_IOC
        return self.mt5.ORDER_FILLING_RETURN

    @_locked
    def abrir(self, lado: int, volumen: float, d_sl: float, d_tp: float, comentario: str = "mesa_btc") -> dict:
        """Orden a mercado con SL y TP SIEMPRE. d_sl/d_tp = distancias en precio desde el precio de ejecución."""
        if d_sl <= 0 or d_tp <= 0 or volumen <= 0:
            raise MT5Error("orden sin SL/TP o volumen inválido: rechazada")
        info, t = self.info(), self.tick()
        precio = t.ask if lado > 0 else t.bid
        dig = info.digits
        sl = round(precio - lado * d_sl, dig)
        tp = round(precio + lado * d_tp, dig)
        req = {
            "action": self.mt5.TRADE_ACTION_DEAL, "symbol": self.symbol, "volume": float(volumen),
            "type": self.mt5.ORDER_TYPE_BUY if lado > 0 else self.mt5.ORDER_TYPE_SELL,
            "price": precio, "sl": sl, "tp": tp, "deviation": 300, "magic": self.s.magic,
            "comment": comentario[:30], "type_time": self.mt5.ORDER_TIME_GTC, "type_filling": self._filling(),
        }
        r = self.mt5.order_send(req)
        if r is None or r.retcode != self.mt5.TRADE_RETCODE_DONE:
            raise MT5Error(f"order_send: {getattr(r, 'retcode', None)} {getattr(r, 'comment', self.mt5.last_error())}")
        return {"ticket": r.order, "deal": r.deal, "precio": r.price, "volumen": r.volume, "sl": sl, "tp": tp}

    @_locked
    def dia_servidor(self, referencia: str = "BTCUSD"):
        """Fecha de hoy según el reloj del servidor: el tick más reciente entre este símbolo y BTCUSD (24/7).
        Con el mercado cerrado, el último tick del símbolo es viejo y daría la fecha del viernes."""
        import datetime as _dt
        ts = [t.time for t in (self.mt5.symbol_info_tick(self.symbol), self.mt5.symbol_info_tick(referencia)) if t is not None]
        if not ts:
            raise MT5Error(f"dia_servidor: sin ticks ({self.mt5.last_error()})")
        return _dt.datetime.fromtimestamp(max(ts), tz=_dt.timezone.utc).date()   # epoch MT5 = hora servidor

    @_locked
    def modificar_sl_tp(self, pos, sl: float | None = None, tp: float | None = None) -> bool:
        """Actualiza SL y/o TP de una posición PROPIA, evitando errores 10025 por cambios despreciables."""
        if pos.magic != self.s.magic:
            raise MT5Error(f"posición {pos.ticket} no es nuestra (magic {pos.magic}): no se toca")
        if sl is None and tp is None:
            return False
        info = self.mt5.symbol_info(pos.symbol)
        dig = info.digits
        point = float(getattr(info, 'point', 0.0) or 0.0)
        min_delta = max(point * 10, 1e-6)
        cur_sl = round(float(getattr(pos, 'sl', 0.0) or 0.0), dig)
        cur_tp = round(float(getattr(pos, 'tp', 0.0) or 0.0), dig)
        sl_r = cur_sl if sl is None else round(float(sl), dig)
        tp_r = cur_tp if tp is None else round(float(tp), dig)
        cambio_sl = sl is not None and sl_r != cur_sl and abs(sl_r - cur_sl) >= min_delta
        cambio_tp = tp is not None and tp_r != cur_tp and abs(tp_r - cur_tp) >= min_delta
        if not cambio_sl and not cambio_tp:
            return False
        sl_send = sl_r if cambio_sl else cur_sl
        tp_send = tp_r if cambio_tp else cur_tp
        r = self.mt5.order_send({"action": self.mt5.TRADE_ACTION_SLTP, "symbol": pos.symbol, "position": pos.ticket,
                                 "sl": sl_send, "tp": tp_send, "magic": self.s.magic})
        no_changes = getattr(self.mt5, 'TRADE_RETCODE_NO_CHANGES', 10025)
        if r is not None and r.retcode == no_changes:
            return False
        if r is None or r.retcode != self.mt5.TRADE_RETCODE_DONE:
            raise MT5Error(f"modificar SL/TP {pos.ticket}: {getattr(r, 'retcode', None)} {getattr(r, 'comment', self.mt5.last_error())}")
        return True

    @_locked
    def modificar_sl(self, pos, sl: float) -> bool:
        """Mueve el SL de una posición PROPIA (mantiene el TP)."""
        return self.modificar_sl_tp(pos, sl=sl)

    @_locked
    def modificar_tp(self, pos, tp: float) -> bool:
        """Mueve el TP de una posición PROPIA (mantiene el SL)."""
        return self.modificar_sl_tp(pos, tp=tp)

    @_locked
    def cerrar_parcial(self, pos, volumen: float) -> dict | bool:
        """Cierra parcialmente una posición PROPIA respetando volume_min/volume_step/volume_max.
        Si el volumen no se puede dividir dejando ambos trozos >= volume_min, devuelve False sin tocar la posición."""
        if pos.magic != self.s.magic:
            raise MT5Error(f"posición {pos.ticket} no es nuestra (magic {pos.magic}): no se toca")
        vol_pos = float(getattr(pos, "volume", 0.0) or 0.0)
        if volumen <= 0 or vol_pos <= 0:
            return False
        info = self.mt5.symbol_info(pos.symbol)
        if info is None:
            return False
        v_min = float(getattr(info, "volume_min", 0.01) or 0.01)
        v_step = float(getattr(info, "volume_step", 0.01) or 0.01)
        v_max = float(getattr(info, "volume_max", 100.0) or 100.0)
        if v_step <= 0:
            return False
        step_str = f"{v_step:.10f}".rstrip("0")
        dec = len(step_str.split(".")[1]) if "." in step_str else 0
        objetivo = min(float(volumen), v_max)
        vol_parcial = round(math.floor((objetivo + 1e-12) / v_step) * v_step, dec)
        vol_restante = round(vol_pos - vol_parcial, dec)
        if vol_parcial < v_min - 1e-12 or vol_restante < v_min - 1e-12 or vol_parcial >= vol_pos - 1e-12:
            return False
        t = self.mt5.symbol_info_tick(pos.symbol)
        if t is None:
            raise MT5Error(f"cierre parcial {pos.ticket}: sin precio de {pos.symbol}")
        es_buy = pos.type == self.mt5.POSITION_TYPE_BUY
        req = {
            "action": self.mt5.TRADE_ACTION_DEAL, "symbol": pos.symbol, "volume": float(vol_parcial),
            "type": self.mt5.ORDER_TYPE_SELL if es_buy else self.mt5.ORDER_TYPE_BUY,
            "position": pos.ticket, "price": t.bid if es_buy else t.ask, "deviation": 300,
            "magic": self.s.magic, "comment": "mesa_btc parcial", "type_time": self.mt5.ORDER_TIME_GTC,
            "type_filling": self._filling(pos.symbol),
        }
        r = self.mt5.order_send(req)
        if r is None or r.retcode != self.mt5.TRADE_RETCODE_DONE:
            raise MT5Error(f"cierre parcial {pos.ticket}: {getattr(r, 'retcode', None)} {getattr(r, 'comment', self.mt5.last_error())}")
        return {"ticket": pos.ticket, "symbol": pos.symbol, "volumen": vol_parcial,
                "restante": vol_restante, "precio": r.price}

    @_locked
    def cerrar(self, pos) -> dict:
        if pos.magic != self.s.magic:
            raise MT5Error(f"posición {pos.ticket} no es nuestra (magic {pos.magic}): no se toca")
        t = self.mt5.symbol_info_tick(pos.symbol)
        if t is None:
            raise MT5Error(f"cierre {pos.ticket}: sin precio de {pos.symbol}")
        es_buy = pos.type == self.mt5.POSITION_TYPE_BUY
        req = {
            "action": self.mt5.TRADE_ACTION_DEAL, "symbol": pos.symbol, "volume": pos.volume,
            "type": self.mt5.ORDER_TYPE_SELL if es_buy else self.mt5.ORDER_TYPE_BUY,
            "position": pos.ticket, "price": t.bid if es_buy else t.ask, "deviation": 300,
            "magic": self.s.magic, "comment": "mesa_btc cierre", "type_time": self.mt5.ORDER_TIME_GTC,
            "type_filling": self._filling(pos.symbol),
        }
        r = self.mt5.order_send(req)
        if r is None or r.retcode != self.mt5.TRADE_RETCODE_DONE:
            raise MT5Error(f"cierre {pos.ticket}: {getattr(r, 'retcode', None)} {getattr(r, 'comment', self.mt5.last_error())}")
        return {"ticket": pos.ticket, "symbol": pos.symbol, "precio": r.price}

    @_locked
    def cerrar_todo(self) -> list[dict]:
        out = []
        for p in self.posiciones_propias_todas():
            try:
                out.append(self.cerrar(p))
            except MT5Error as e:
                out.append({"ticket": p.ticket, "symbol": p.symbol, "error": str(e)})
        return out
