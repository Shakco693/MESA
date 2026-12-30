"""Familia LH — H4–M1 LIQUIDITY HUNTER (barrido de liquidez H4 + reversión y continuación en M1).

Especificación del usuario (2026-12-07). La idea: no entrar durante el rango ni perseguir el primer impulso.
Entrar DESPUÉS de que el mercado haya barrido liquidez, haya recuperado el nivel, haya roto estructura y
haya respetado un segundo retroceso.

Por qué esta estrategia y no otra. La autopsia de las 10 operaciones del CONSENSO del 7-dic-2026 encontró
tres cosas: 3 de 10 vendieron por debajo del rango entero de la hora siguiente (entrada en el suelo del
movimiento), en 3 el mejor momento fue el minuto cero, y NINGUNA llegó a +1 R con el objetivo en +2 R. LH
ataca justo eso: espera un EVENTO (el barrido y su recuperación) en vez de votar sobre indicadores, pone el
stop detrás de la estructura en vez de a N ATR, y el objetivo a 0,5-1 R en vez de 2 R.

Las siete fases, tal y como se pidieron:
    1 contexto H4      vela H4 cerrada con mecha significativa en el extremo que interesa
    2 barrido          el precio rompe ese extremo en M1
    3 recuperación     vuelve a cerrar dentro del nivel barrido (la manipulación queda confirmada)
    4 desplazamiento   CHOCH/BOS: rompe la estructura M1 en el sentido nuevo
    5 primer retroceso NO se opera
    6 segundo retroceso tiene que respetar la estructura nueva
    7 entrada          vela de confirmación

APAGADA (ADR-0032): los resultados que la justificaban miraban el futuro. Ver research/mercado_actual_20261229.

PARIDAD: este mismo módulo lo usan la investigación y el servicio en vivo, igual que `estrategia_pa`. Un
test compara la detección sobre las mismas velas por los dos caminos. Mientras `research/lh/despliegue.json`
diga SOMBRA, detecta y registra pero NO opera.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ESTADOS_OPERA = ("ACTIVA", "EXPERIMENTAL")
DESPLIEGUE = Path(__file__).resolve().parent.parent / "research" / "lh" / "despliegue.json"
VELAS_H4 = 120           # contexto: ~20 días
VELAS_M1 = 1500          # ejecución: ~25 h


@dataclass(frozen=True)
class ParamsLH:
    """Todo lo ajustable, en un sitio. Los valores son el punto de partida de la especificación."""
    mecha_min: float = 0.25        # la mecha del extremo debe ser ≥ este % del rango de la vela H4
    cuerpo_min: float = 0.15       # ...y la vela debe tener cuerpo: no vale un doji
    rango_velas: int = 45          # velas M1 iniciales que forman el rango de consolidación (fase 1)
    barrido_max_velas: int = 90    # velas M1 tras abrir la H4 para que ocurra el barrido
    recupera_max: int = 15         # velas M1 para recuperar el nivel tras romperlo
    estructura_n: int = 12         # ventana M1 para los máximos/mínimos de la estructura
    desplaza_atr: float = 1.0      # el desplazamiento debe medir ≥ este múltiplo del ATR M1
    desplaza_max: int = 45         # ...y tiene que llegar dentro de estas velas tras recuperar el nivel
    sl_min_atr: float = 0.5        # distancia mínima entrada-stop, en ATR M1 (sin esto el lote se dispara)
    retro_max: int = 25            # velas M1 para que llegue el segundo retroceso
    retro_min_pct: float = 0.20    # un retroceso tiene que devolver al menos esto del desplazamiento
    retro_max_pct: float = 0.85    # ...y no más (si no, el movimiento está invalidado)
    atr_n: int = 14
    margen_sl: float = 0.15        # margen tras la mecha del barrido, en ATR M1
    tp_r: float = 1.0              # objetivo en R (la especificación pide 0,5-1R)
    max_horas: float = 4.0         # salida por tiempo
    una_por_vela_h4: bool = True   # una sola entrada por cada vela H4 de contexto


@dataclass
class SenalLH:
    lado: int                      # +1 compra, −1 venta
    t_h4: pd.Timestamp             # apertura de la vela H4 de contexto
    nivel: float                   # el extremo barrido (mínimo H4 en compras)
    extremo_barrido: float         # hasta dónde llegó la mecha del barrido: detrás va el stop
    t_entrada: pd.Timestamp        # vela M1 de confirmación
    entrada: float
    stop: float
    atr: float
    motivo: str
    fases: list = field(default_factory=list)   # traza de las 7 fases, para la bitácora y el panel


# ------------------------------------------------------------------ utilidades
def atr_m1(m1: pd.DataFrame, n: int) -> float:
    h, l, c = m1["high"], m1["low"], m1["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    v = float(tr.rolling(n).mean().iloc[-1])
    return v if v == v and v > 0 else float((h - l).tail(n).mean() or 0.0)


def despliegue() -> dict:
    """Estado de la familia. Sin archivo: SOMBRA (detecta y registra, no opera)."""
    try:
        return json.loads(DESPLIEGUE.read_text(encoding="utf-8"))
    except Exception:
        return {"estado": "SOMBRA", "simbolos": [], "params": {}}


def params_desplegados() -> ParamsLH:
    d = despliegue()
    try:
        return ParamsLH(**{k: v for k, v in (d.get("params") or {}).items()
                           if k in ParamsLH.__dataclass_fields__})
    except Exception:
        return ParamsLH()


# ------------------------------------------------------------------ fase 1: contexto H4
def contexto_h4(h4: pd.DataFrame, p: ParamsLH) -> tuple[int, float, str]:
    """(lado, nivel a vigilar, motivo) de la ÚLTIMA vela H4 cerrada.

    Compra: vela alcista con mecha inferior significativa → su mínimo es liquidez que puede barrerse.
    Venta: vela bajista con mecha superior significativa → su máximo.
    lado 0 = esta vela H4 no ofrece contexto."""
    if len(h4) < 2:
        return 0, 0.0, "sin velas H4"
    v = h4.iloc[-1]
    o, hi, lo, c = float(v.open), float(v.high), float(v.low), float(v.close)
    rango = hi - lo
    if rango <= 0:
        return 0, 0.0, "vela H4 sin rango"
    cuerpo = abs(c - o) / rango
    if cuerpo < p.cuerpo_min:
        return 0, 0.0, f"vela H4 sin cuerpo ({cuerpo:.0%} < {p.cuerpo_min:.0%}): indecisión, no contexto"
    mecha_inf, mecha_sup = (min(o, c) - lo) / rango, (hi - max(o, c)) / rango
    if c > o and mecha_inf >= p.mecha_min:
        return 1, lo, f"H4 alcista con mecha inferior {mecha_inf:.0%}: liquidez bajo {lo:,.5g}"
    if c < o and mecha_sup >= p.mecha_min:
        return -1, hi, f"H4 bajista con mecha superior {mecha_sup:.0%}: liquidez sobre {hi:,.5g}"
    return 0, 0.0, (f"H4 {'alcista' if c > o else 'bajista'} sin mecha suficiente "
                    f"({max(mecha_inf, mecha_sup):.0%} < {p.mecha_min:.0%})")


# ------------------------------------------------------------------ fases 2 y 3: barrido y recuperación
def rango_inicial(m1: pd.DataFrame, p: ParamsLH) -> tuple[float, float]:
    """(mínimo, máximo) del rango de consolidación con que abre la vela H4. Es la fase 1 de la ejecución:
    «el precio consolida inicialmente», y su extremo es la liquidez que normalmente se barre."""
    w = m1.iloc[:min(len(m1), p.rango_velas)]
    return float(w["low"].min()), float(w["high"].max())


def barrido(m1: pd.DataFrame, lado: int, niveles, p: ParamsLH) -> tuple[int, float, float, str] | None:
    """(índice M1 donde se recupera, extremo de la mecha, nivel barrido, motivo), o None.

    `niveles` son los candidatos del encargo: «el precio rompe el mínimo del RANGO o el mínimo relevante H4».
    Se busca desde el principio de la ventana —el barrido ocurre al poco de abrir la H4, no al final— y se
    exige que el precio VUELVA dentro: si se queda fuera no fue manipulación, fue ruptura."""
    if isinstance(niveles, (int, float)):
        niveles = [float(niveles)]
    niveles = [float(x) for x in niveles if x == x]
    n = min(len(m1), p.barrido_max_velas)
    if n < 3 or not niveles:
        return None
    w = m1.iloc[:n]
    desde = min(len(w) - 1, p.rango_velas)          # el barrido ocurre DESPUÉS de formarse el rango
    mejor = None
    for nivel in niveles:
        fuera = (w["low"] < nivel) if lado > 0 else (w["high"] > nivel)
        fuera.iloc[:desde] = False
        if not fuera.any():
            continue
        i = int(np.argmax(fuera.to_numpy()))
        ext = float(w["low"].iloc[i]) if lado > 0 else float(w["high"].iloc[i])
        for j in range(i + 1, min(i + 1 + p.recupera_max, len(w))):
            ext = min(ext, float(w["low"].iloc[j])) if lado > 0 else max(ext, float(w["high"].iloc[j]))
            dentro = float(w["close"].iloc[j]) > nivel if lado > 0 else float(w["close"].iloc[j]) < nivel
            if dentro:
                cand = (j, ext, nivel, f"barrido de {nivel:,.5g} hasta {ext:,.5g} y recuperado en "
                                       f"{w.index[j]:%H:%M} ({j - i} velas)")
                if mejor is None or cand[0] < mejor[0]:     # el barrido más temprano manda
                    mejor = cand
                break
    return mejor


# ------------------------------------------------------------------ fase 4: desplazamiento / CHOCH
def desplazamiento(m1: pd.DataFrame, desde: int, lado: int, p: ParamsLH) -> tuple[int, float, str] | None:
    """(índice del cierre que rompe estructura, extremo del desplazamiento, motivo), o None.

    CHOCH/BOS: tras recuperar el nivel, el precio tiene que romper el extremo opuesto reciente, y hacerlo
    con tamaño (≥ desplaza_atr × ATR). Romper por un tick no es desplazamiento."""
    a = atr_m1(m1, p.atr_n)
    if a <= 0:
        return None
    # acotado: si el desplazamiento no llega pronto, lo que venga después ya no es consecuencia del barrido.
    # Sin este tope la búsqueda recorría las 4 h enteras y acababa encontrando algo SIEMPRE (100 % de los
    # barridos daban BOS en la primera medición sobre velas reales: no filtraba nada).
    for j in range(desde + 1, min(len(m1), desde + 1 + p.desplaza_max)):
        ini = max(0, j - p.estructura_n)
        ref = float(m1["high"].iloc[ini:j].max()) if lado > 0 else float(m1["low"].iloc[ini:j].min())
        c = float(m1["close"].iloc[j])
        rompe = c > ref if lado > 0 else c < ref
        if not rompe:
            continue
        base = float(m1["low"].iloc[desde:j + 1].min()) if lado > 0 else float(m1["high"].iloc[desde:j + 1].max())
        tam = abs(c - base)
        if tam < p.desplaza_atr * a:
            continue
        return j, c, (f"{'BOS alcista' if lado > 0 else 'BOS bajista'} en {m1.index[j]:%H:%M}: "
                      f"rompe {ref:,.5g} con {tam / a:.1f} ATR de desplazamiento")
    return None


# ------------------------------------------------------------------ fases 5, 6 y 7: retrocesos y entrada
def retrocesos(m1: pd.DataFrame, j_bos: int, lado: int, base: float, techo: float,
               p: ParamsLH) -> tuple[int, str] | None:
    """(índice de la vela de confirmación tras el SEGUNDO retroceso, motivo), o None.

    Es el corazón de la estrategia: el primer retroceso NO se opera. Solo cuando el precio ha vuelto a bajar
    y la estructura ha aguantado por segunda vez se considera que los compradores mandan de verdad."""
    rango = abs(techo - base)
    if rango <= 0:
        return None
    dentro = lambda x: p.retro_min_pct <= x <= p.retro_max_pct   # noqa: E731
    cuenta, en_retro = 0, False
    for j in range(j_bos + 1, min(j_bos + 1 + p.retro_max, len(m1))):
        c = float(m1["close"].iloc[j])
        prof = (techo - float(m1["low"].iloc[j])) / rango if lado > 0 else (float(m1["high"].iloc[j]) - techo) / rango
        roto = c < base if lado > 0 else c > base
        if roto:
            return None                                          # la estructura se perdió: no hay operación
        if prof > p.retro_max_pct:
            return None                                          # retroceso demasiado profundo: invalidado
        if not en_retro and dentro(prof):
            en_retro, cuenta = True, cuenta + 1
            continue
        if en_retro:
            sigue = c > float(m1["open"].iloc[j]) if lado > 0 else c < float(m1["open"].iloc[j])
            if sigue and prof < p.retro_min_pct:                 # salió del retroceso con vela a favor
                en_retro = False
                if cuenta >= 2:
                    return j, f"segundo retroceso respetado ({prof:.0%} del tramo) y confirmación en {m1.index[j]:%H:%M}"
    return None


# ------------------------------------------------------------------ detector completo
def evaluar(h4: pd.DataFrame, m1: pd.DataFrame, p: ParamsLH,
            usadas: set | None = None) -> tuple[SenalLH | None, str]:
    """Las 7 fases sobre velas CERRADAS. Devuelve (señal lista para entrar ahora, motivo) o (None, motivo).

    Mismo camino en la investigación y en vivo: lo que cambia es de dónde vienen las velas."""
    usadas = usadas or set()
    lado, nivel, mot = contexto_h4(h4, p)
    if lado == 0:
        return None, f"fase 1 · {mot}"
    t_h4 = h4.index[-1]
    clave = f"{t_h4}"
    if p.una_por_vela_h4 and clave in usadas:
        return None, f"fase 1 · la vela H4 de {t_h4:%d-%b %H:%M} ya se operó"
    fases = [f"1 contexto: {mot}"]

    post = m1[m1.index >= t_h4]
    if len(post) < 10:
        return None, f"fase 2 · solo {len(post)} velas M1 desde que abrió la H4: aún no hay nada que juzgar"

    lo_r, hi_r = rango_inicial(post, p)
    niveles = [lo_r, nivel] if lado > 0 else [hi_r, nivel]
    b = barrido(post, lado, niveles, p)
    if b is None:
        return None, (f"fase 2-3 · sin barrido recuperado de "
                      f"{(lo_r if lado > 0 else hi_r):,.5g} (rango) ni {nivel:,.5g} (H4)")
    j_rec, ext, nivel_bar, mot_b = b
    fases.append(f"2-3 barrido: {mot_b}")

    d = desplazamiento(post, j_rec, lado, p)
    if d is None:
        return None, f"fase 4 · barrido recuperado pero sin desplazamiento que rompa estructura"
    j_bos, techo, mot_d = d
    fases.append(f"4 desplazamiento: {mot_d}")

    base = float(post["low"].iloc[j_rec:j_bos + 1].min()) if lado > 0 \
        else float(post["high"].iloc[j_rec:j_bos + 1].max())
    r = retrocesos(post, j_bos, lado, base, techo, p)
    if r is None:
        return None, f"fase 5-6 · esperando que el SEGUNDO retroceso respete la estructura"
    j_ent, mot_r = r
    fases.append(f"5-6-7 retrocesos: {mot_r}")

    if j_ent < len(post) - 2:
        return None, f"fase 7 · confirmación en {post.index[j_ent]:%H:%M} pero ya pasó: no se persigue"

    a = atr_m1(post, p.atr_n)
    entrada = float(post["close"].iloc[j_ent])
    stop = ext - lado * p.margen_sl * a                 # detrás de la mecha que originó el barrido
    dist = (entrada - stop) * lado
    if dist <= 0:
        return None, "fase 7 · el stop quedaría del lado equivocado de la entrada"
    if dist < p.sl_min_atr * a:
        # con la entrada pegada al stop, 1 R vale casi nada y el lote que saldría del sizing es enorme.
        # Pasó de verdad en la primera pasada sobre velas reales (EURUSD: entrada 1,1006 y stop 1,1006).
        return None, (f"fase 7 · entrada demasiado pegada al stop ({dist / a:.2f} ATR < "
                      f"{p.sl_min_atr:g}): el riesgo no se puede medir")
    return SenalLH(lado, t_h4, nivel_bar, ext, post.index[j_ent], entrada, stop, a,
                   f"LH {'COMPRA' if lado > 0 else 'VENTA'}: {mot_b}; {mot_d}; {mot_r}", fases), "señal LH lista"


def objetivo(entrada: float, stop: float, lado: int, p: ParamsLH) -> float:
    """TP a `tp_r` veces el riesgo. La especificación pide 0,5-1R: cerca, no lejos."""
    return entrada + lado * abs(entrada - stop) * p.tp_r
