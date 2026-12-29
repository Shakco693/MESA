"""Vigilancia de las estrategias en vivo (research/instrumentos/VIGILANCIA.md): reglas de corte + informe semanal."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import estrategia_f2 as f2

log = logging.getLogger("mesa.vigilancia")
# despliegue de la estrategia por instrumento: 2026-12-06 ~15:12 hora servidor (la orden de prueba de las 08:00 queda fuera)
INICIO_SERVIDOR = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)   # epoch MT5 = hora de servidor
RESULTADOS = Path(__file__).resolve().parent.parent / "research" / "instrumentos" / "resultados.json"


def referencia_is(sym: str, familia: str) -> dict:
    try:
        c = json.loads(RESULTADOS.read_text(encoding="utf-8"))[sym]["candidatos"][familia]["IS"]
        return {"r_medio": c["r_medio"], "dd_r": c["dd_r"]}
    except Exception:
        return {"r_medio": None, "dd_r": 0.0}


def metricas(rs: list[float]) -> dict:
    r = np.array(rs, dtype=float)
    if len(r) == 0:
        return {"n": 0, "total_r": 0.0, "r_medio": 0.0, "t": 0.0, "dd_r": 0.0, "racha": 0}
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:] - eq).max())
    racha = mx = 0
    for x in r:
        racha = racha + 1 if x < 0 else 0
        mx = max(mx, racha)
    sd = r.std(ddof=1) if len(r) > 1 else 0.0
    return {"n": int(len(r)), "total_r": round(float(r.sum()), 2), "r_medio": round(float(r.mean()), 3),
            "t": round(float(r.mean() / sd * np.sqrt(len(r))), 2) if sd > 0 else 0.0, "dd_r": round(dd, 2), "racha": mx}


def regla_corte(m: dict, dd_is: float, racha_is: float = 0.0) -> str | None:
    """¿Esta familia se ha salido de lo que su backtest predice?

    Las dos referencias salen de la evidencia del instrumento, no de constantes. Un seguidor de
    tendencia que acierta el 28 % vive en rachas largas y caídas hondas: son su forma normal, no una
    anomalía. DON mide en backtest rachas de 12 a 21 pérdidas seguidas según el instrumento, así que
    un tope fijo de 8 avisa en operativa sana —y una alarma que suena siempre enseña a ignorarla—.

    · caída: el DOBLE de la de referencia (suelo 6 R), como F2 con su `referencia_is`.
    · racha: SUPERAR la peor de referencia (suelo 8). Superar la peor racha de 10-24 años en una
      muestra viva de decenas de operaciones no es mala suerte: es que algo cambió.

    Sin referencia (racha_is/dd_is a 0) quedan los suelos de siempre, que es lo que usan consenso y PA.
    """
    limite_dd = max(2 * dd_is, 6.0)
    if m["dd_r"] > limite_dd:
        return f"caída máxima {m['dd_r']} R > {limite_dd:g} R"
    if m["n"] >= 10 and m["r_medio"] < 0 and m["t"] < -1.5:
        return f"{m['n']} operaciones con R medio {m['r_medio']} (t {m['t']})"
    limite_racha = max(racha_is, 8)
    if m["racha"] > limite_racha:
        return f"racha de {m['racha']} pérdidas seguidas (máx {limite_racha:g})"
    return None


CONSENSO_COMENTARIO = "mesa_consenso"


def operaciones_vivo(mt, sym: str, consenso: bool = False, prefijo: str | None = None) -> list[float]:
    """R de cada posición propia CERRADA del instrumento desde el despliegue.
    consenso=False: solo las de la estrategia (excluye consenso y PA); True: solo las de consenso.
    prefijo: solo las posiciones cuyo comentario de entrada empieza así (p. ej. "mesa_pa_RR")."""
    m5 = mt.mt5
    from datetime import timedelta
    deals = m5.history_deals_get(INICIO_SERVIDOR, datetime.now(timezone.utc) + timedelta(days=2)) or []
    inicio = INICIO_SERVIDOR.timestamp()
    pos: dict[int, dict] = {}
    # posiciones ABIERTAS por la Mesa: su cierre cuenta aunque lo haga otro EA o se haga a mano (otro magic)
    propias = {d.position_id for d in deals if d.magic == mt.s.magic and d.entry == m5.DEAL_ENTRY_IN}
    for d in deals:
        if d.position_id not in propias or d.symbol != sym or d.time < inicio:
            continue
        p = pos.setdefault(d.position_id, {"neto": 0.0, "entrada": None, "cerrada": False})
        p["neto"] += d.profit + d.swap + d.commission
        if d.entry == m5.DEAL_ENTRY_IN:
            p["entrada"] = d
        elif d.entry in (m5.DEAL_ENTRY_OUT, m5.DEAL_ENTRY_OUT_BY):
            p["cerrada"] = True
    info = m5.symbol_info(sym)
    out = []
    for pid, p in sorted(pos.items(), key=lambda kv: kv[1]["entrada"].time if kv[1]["entrada"] else 0):
        if not p["cerrada"] or p["entrada"] is None:
            continue
        com = str(getattr(p["entrada"], "comment", ""))
        es_cons = com.startswith(CONSENSO_COMENTARIO)
        es_otra = com.startswith(("mesa_pa", "mesa_don", "mesa_lh", "mesa_mom", "mesa_orb", "mesa_sqz"))   # cada familia se mide aparte
        if prefijo is not None:
            if not com.startswith(prefijo):
                continue
        elif (consenso and not es_cons) or (not consenso and (es_cons or es_otra)):
            continue
        ords = m5.history_orders_get(position=pid) or []
        sl = next((o.sl for o in sorted(ords, key=lambda o: o.time_setup) if o.sl), 0.0)
        e = p["entrada"]
        riesgo = abs(e.price - sl) * e.volume / info.trade_tick_size * info.trade_tick_value if sl else 0.0
        if riesgo > 0:
            out.append(p["neto"] / riesgo)
        else:
            log.warning("Vigilancia %s: posición %s sin SL inicial conocido; no se puede medir en R", sym, pid)
    return out


def revisar(s, mt, tg) -> dict:
    """Aplica las reglas de corte a cada instrumento activo. Devuelve el estado para el informe."""
    dep = json.loads(f2.DESPLIEGUE.read_text(encoding="utf-8"))
    estado, cambios = {}, False
    corta = bool(getattr(s, "vigilancia_corta", True))   # VIGILANCIA_CORTA=0: solo avisa, no apaga nada
    for sym in s.simbolos:
        d = dep.get(sym) or {"estado": "SOLO_ANALIZA", "familia": None}
        fam = d.get("familia")
        if d["estado"] not in ("INCUBACION", "VALIDADA") or not fam:
            estado[sym] = {"dep": d, "m": None, "ref": None}
            continue
        m = metricas(operaciones_vivo(mt.para(sym), sym))
        ref = referencia_is(sym, fam)
        estado[sym] = {"dep": d, "m": m, "ref": ref}
        motivo = regla_corte(m, ref["dd_r"])
        if motivo and not corta:
            log.warning("Vigilancia: %s %s cumple la regla de corte (%s) — sigue operando (VIGILANCIA_CORTA=0)", sym, fam, motivo)
        elif motivo:
            dep[sym] = {**d, "estado": "SOLO_ANALIZA", "estado_anterior": d["estado"], "corte": motivo,
                        "fecha_corte": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            cambios = True
            log.warning("Vigilancia: %s %s pasa a SOLO_ANALIZA (%s)", sym, fam, motivo)
            tg.enviar(f"🛑 Mesa — {sym}: la estrategia {fam} pasa a SOLO ANALIZA por la regla de corte: {motivo}. "
                      "Reactivarla es decisión tuya.")
    # consenso experimental: todas sus operaciones (todos los instrumentos) con la regla de corte sin referencia IS
    dc = dep.get("CONSENSO")
    if dc and dc.get("estado") == "EXPERIMENTAL":
        rs = []
        for sym in s.simbolos:
            rs += operaciones_vivo(mt.para(sym), sym, consenso=True)
        m = metricas(rs)
        estado["CONSENSO"] = {"dep": dc, "m": m, "ref": {"r_medio": 0.0, "dd_r": 0.0}}
        motivo = regla_corte(m, 0.0)
        if motivo and not corta:
            log.warning("Vigilancia: CONSENSO cumple la regla de corte (%s) — sigue operando (VIGILANCIA_CORTA=0)", motivo)
        elif motivo:
            dep["CONSENSO"] = {**dc, "estado": "SOLO_ANALIZA", "estado_anterior": dc["estado"], "corte": motivo,
                               "fecha_corte": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            cambios = True
            log.warning("Vigilancia: CONSENSO pasa a SOLO_ANALIZA (%s)", motivo)
            tg.enviar(f"🛑 Mesa — el modo CONSENSO de agentes se apaga por la regla de corte: {motivo}. Reactivarlo es decisión tuya.")
    estado.update(revisar_pa(mt, tg, corta=corta))
    estado.update(revisar_familia(s, mt, tg, "DON", "mesa_don"))
    estado.update(revisar_familia(s, mt, tg, "LH", "mesa_lh"))
    # DIA entra aquí el 15-dic-2026. Llevaba desde el 14 operando BTCUSD y ETHUSD al 0,10 % sin regla
    # de corte, sin informe y sin aviso: una familia desplegada que nadie vigilaba. Su despliegue trae
    # caída de referencia pero todavía no racha, así que esa usa el suelo conservador de 8.
    estado.update(revisar_familia(s, mt, tg, "DIA", "mesa_dia"))
    if cambios:
        f2.DESPLIEGUE.write_text(json.dumps(dep, indent=1, ensure_ascii=False), encoding="utf-8")
    return estado


def revisar_familia(s, mt, tg, nombre: str, prefijo: str) -> dict:
    """Regla de corte para una familia moderna (DON, LH, DIA), instrumento a instrumento.

    Sin esto el informe semanal hablaba solo de F2 y PA y no mencionaba a DON —la única familia con ventaja
    demostrada (PF 1,68-1,87 en cuatro instrumentos, percentil 99-100 contra el azar)—, así que el operador
    leía un parte que no describía lo que estaba operando."""
    mod = {"DON": "estrategia_don", "LH": "estrategia_lh", "DIA": "estrategia_dia"}[nombre]
    fam = __import__(f"mesa.{mod}", fromlist=[mod])
    try:
        dep = json.loads(fam.DESPLIEGUE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    if dep.get("estado") not in fam.ESTADOS_OPERA:
        return {f"{nombre}": {"dep": {"estado": dep.get("estado", "SOMBRA"), "familia": nombre}, "m": None, "ref": None}}
    for sym in dep.get("simbolos", []):
        if sym not in s.simbolos:
            continue
        m = metricas(operaciones_vivo(mt.para(sym), sym, prefijo=prefijo))
        ev = (dep.get("evidencia") or {}).get(sym) or {}
        # La caída de referencia sale de la evidencia de ESTE instrumento, no de un cero. Con dd_is=0
        # el límite se queda en el suelo de 6 R y la alarma suena en operativa sana: el despliegue
        # mide caídas de 19,5 R (US100Cash), 19,6 (ETHUSD), 27,1 (GOLD) y 35,8 (BTCUSD), y el Monte
        # Carlo por bloques pone la p50 de cartera en 35,3 R. Una alarma que suena siempre enseña a
        # ignorarla. `regla_corte` ya hacía lo correcto con la referencia —max(2*dd_is, 6)—, que es
        # lo mismo que F2 obtiene de `referencia_is`; lo roto era pasarle un cero.
        dd_is, racha_is = float(ev.get("dd_r") or 0.0), float(ev.get("racha") or 0.0)
        out[f"{nombre}_{sym}"] = {"dep": {"estado": dep["estado"], "familia": f"{nombre} {sym}"},
                                  "m": m, "ref": {"r_medio": ev.get("r_medio", 0.0), "dd_r": dd_is,
                                                  "racha": racha_is}}
        motivo = regla_corte(m, dd_is, racha_is)
        if motivo:
            log.warning("Vigilancia: %s %s cumple la regla de corte (%s)", nombre, sym, motivo)
            tg.enviar(f"⚠️ Mesa — {nombre} en {sym} cumple la regla de corte: {motivo}. "
                      f"Sigue operando (nada en sombra por decisión tuya); apagarlo es decisión tuya.")
    return out


def revisar_pa(mt, tg, corta: bool = True) -> dict:
    """PA EXPERIMENTAL: regla de corte (sin referencia IS) para cada patrón por separado; el cortado sale de
    research/pa/despliegue.json → patrones. Si no queda ninguno, la familia pasa a SOMBRA."""
    from . import estrategia_pa as pa
    try:
        dep = json.loads(pa.DESPLIEGUE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if dep.get("estado") not in pa.ESTADOS_OPERA:
        return {}
    sym = dep.get("simbolo", "BTCUSD")
    out, cortes = {}, {}
    for pat in list(dep.get("patrones", [])):
        m = metricas(operaciones_vivo(mt.para(sym), sym, prefijo=f"mesa_pa_{pat}"))
        out[f"PA_{pat}"] = {"dep": {"estado": dep["estado"], "familia": f"PA {pat}"}, "m": m, "ref": {"r_medio": 0.0, "dd_r": 0.0}}
        motivo = regla_corte(m, 0.0)
        if motivo and not corta:
            log.warning("Vigilancia: PA %s cumple la regla de corte (%s) — sigue operando (VIGILANCIA_CORTA=0)", pat, motivo)
        elif motivo:
            cortes[pat] = motivo
    if cortes:
        dep["patrones"] = [x for x in dep["patrones"] if x not in cortes]
        dep.setdefault("cortados", {}).update({k: {"corte": v, "fecha_corte": datetime.now(timezone.utc).isoformat(
            timespec="seconds")} for k, v in cortes.items()})
        if not dep["patrones"]:
            dep["estado_anterior"], dep["estado"] = dep["estado"], "SOMBRA"
        pa.DESPLIEGUE.write_text(json.dumps(dep, indent=1, ensure_ascii=False), encoding="utf-8")
        for k, v in cortes.items():
            log.warning("Vigilancia: PA %s se corta (%s)", k, v)
            tg.enviar(f"🛑 Mesa — PA {k} ({pa.NOMBRE[k]}) deja de operar por la regla de corte: {v}. "
                      "Reactivarlo es decisión tuya.")
    return out


def informe(estado: dict) -> str:
    lineas = ["📋 Mesa — informe semanal de estrategias (solo operaciones propias desde el 6-dic)"]
    for sym, e in estado.items():
        d = e["dep"]
        if e["m"] is None:
            lineas.append(f"• {sym}: {d['estado']}" + (f" (cortada: {d['corte']})" if d.get("corte") else ""))
            continue
        m, ref = e["m"], e["ref"]
        lineas.append(f"• {sym}: {d.get('familia')} {d['estado']} · {m['n']} ops · {m['total_r']:+} R "
                      f"(media {m['r_medio']:+}, prueba {ref['r_medio']:+}) · caída {m['dd_r']} R "
                      f"(corte {max(2 * ref['dd_r'], 6):g}) · racha {m['racha']} (corte 9)")
    lineas.append("Todo en DEMO. DON es la única familia con ventaja medida (PF 1,68-1,87 en 4 instrumentos, "
                  "percentil 99-100 contra 400 carteras al azar); el resto opera sin ventaja demostrada.")
    return "\n".join(lineas)
