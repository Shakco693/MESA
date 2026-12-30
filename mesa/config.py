"""Configuración: todo sale de .env / variables de entorno. Nada secreto en git."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from .risk import GRUPOS_CORRELACION_DEFAULT, SIN_LIMITE

ROOT = Path(__file__).resolve().parent.parent
MODOS = ("solo_senales", "demo", "real")

# Claves del .env en las que 0 significa SIN LÍMITE (solo con MODO=demo; en real 0 es un tope de 0, como antes).
# En demo su valor por defecto es 0: la mesa opera sin topes de cantidad mientras se ajustan las estrategias.
CLAVES_SIN_LIMITE = ("MAX_POSICIONES", "MAX_OPS_DIA", "MAX_POSICIONES_GLOBAL", "MAX_OPS_DIA_GLOBAL",
                     "MAX_PERDIDAS_SEGUIDAS", "STOP_DIARIO_PCT", "MAX_RIESGO_ABIERTO_PCT",
                     "ESPERA_CONSENSO_HORAS")

# Instrumentos que puede operar la Mesa y su spread MÁXIMO (en unidades de precio; en BTCUSD = USD).
# Son topes duros: el .env puede bajarlos o quitar instrumentos, nunca subirlos ni añadir otros.
# Referencia XM (dic-2026): BTCUSD ~40, US100Cash ~6.9, GOLD ~0.53, EURUSD ~0.00031, ETHUSD ~3.0.
TOPE_SPREAD = {"BTCUSD": 80.0, "US100Cash": 15.0, "GOLD": 1.0, "EURUSD": 0.0006, "ETHUSD": 6.0}
NOMBRE = {"BTCUSD": "Bitcoin", "US100Cash": "Nasdaq 100", "GOLD": "Oro", "EURUSD": "Euro/Dólar",
          "ETHUSD": "Ethereum"}

# CONSENSO: umbral (puntos a favor, de 100) y margen (a favor − en contra) GLOBALES.
# Son los mismos que consenso.UMBRAL / consenso.MARGEN (un test garantiza que coinciden) y los únicos que
# valen para BTCUSD, en cualquier modo.
UMBRAL_CONSENSO, MARGEN_CONSENSO = 70, 45
# Suelos duros del ajuste POR INSTRUMENTO: ni el .env puede bajar de aquí.
# Bajados de 50/25 a 35/15 el 9-dic-2026 a petición expresa del usuario, que quiere ver a los agentes
# abrir operaciones. Es una decisión de GRADO D: el backtest dice que bajar el umbral empeora de forma
# monótona (Oro 10 años: 60 -> -11,1 R; 55 -> -20,0; 50 -> -29,1. Bitcoin 7,7 años: pierde en los cinco
# niveles probados). Se opera a sabiendas, en demo. Ver docs/adr/0012-suelo-del-consenso-bajado.md
SUELO_UMBRAL_CONSENSO, SUELO_MARGEN_CONSENSO = 35, 15
# Instrumentos SIN ajuste por instrumento: aunque el .env traiga UMBRAL_CONSENSO_BTCUSD, Bitcoin usa
# siempre 70/45 y la MIN_CONFIANZA global. Su comportamiento no cambia.
SIN_AJUSTE_CONSENSO: tuple = ()   # 9-dic-2026: el usuario autoriza bajar umbrales en TODOS, Bitcoin incluido
SIN_REGIMEN_CONSENSO = ("BTCUSD",)   # el voto de tendencia por regimen sigue fuera de Bitcoin (sin cambios)


def _f(name: str, default: float) -> float:
    v = os.getenv(name, "").strip()
    return float(v) if v else default


def _i(name: str, default: int) -> int:
    v = os.getenv(name, "").strip()
    return int(v) if v else default


def _b(name: str, default: bool) -> bool:
    v = os.getenv(name, "").strip().lower()
    return default if not v else v in ("1", "true", "si", "sí", "yes", "on")


def _horas_utc(clave: str, default: tuple[int, ...]) -> tuple[int, ...]:
    raw = os.getenv(clave)
    if raw is None:
        return default
    raw = raw.strip().lower()
    if raw in ("", "off", "none", "0", "false"):
        return ()
    out = []
    for p in raw.split(","):
        p = p.strip()
        if p.isdigit() and 0 <= int(p) <= 23:
            out.append(int(p))
    return tuple(sorted(set(out)))


def _grupos_correlacion() -> dict[str, tuple[str, ...]]:
    """Grupos de activos correlacionados desde GRUPOS_CORRELACION (p. ej. CRYPTO:BTCUSD,ETHUSD;METALS:GOLD).
    Por defecto agrupa CRYPTO=(BTCUSD, ETHUSD). GRUPOS_CORRELACION=NONE o 0 desactiva los grupos."""
    raw = os.getenv("GRUPOS_CORRELACION", "").strip()
    if not raw:
        return dict(GRUPOS_CORRELACION_DEFAULT)
    if raw.upper() in ("NONE", "0", "OFF", "FALSE"):
        return {}
    out: dict[str, tuple[str, ...]] = {}
    for bloque in raw.split(";"):
        bloque = bloque.strip()
        if not bloque or ":" not in bloque:
            continue
        nombre, syms = bloque.split(":", 1)
        nombre = nombre.strip().upper()
        lista = tuple(x.strip() for x in syms.split(",") if x.strip())
        if nombre and lista:
            out[nombre] = lista
    return out


def _consenso_apagado() -> set:
    """Instrumentos donde el CONSENSO no opera, con `CONSENSO_<SIMBOLO>=0`.

    El backtest del 7-dic-2026 sobre 208 días con la configuración de ese día (spread real descontado) dio:
        GOLD       227 ops · 33,9 % · PF 0,99 · R medio −0,004 · caída 29,8 R · t −0,04
        US100Cash  331 ops · 36,3 % · PF 1,10 · R medio +0,067 · caída 37,1 R · t +0,84
        EURUSD     259 ops · 33,2 % · PF 0,81 · R medio −0,145 · caída 57,1 R · t −1,65
    Los tres superan de largo el límite de caída de `vigilancia.regla_corte` (6 R), así que la vigilancia los
    habría apagado. Oro y EURUSD, además, tienen expectativa negativa. Se apagan por decisión del usuario."""
    return {sym for sym in TOPE_SPREAD if not _b(f"CONSENSO_{sym.upper()}", True)}


def _regimen_consenso(demo: bool) -> set:
    """Instrumentos cuyo voto de tendencia usa el RÉGIMEN (par de medias) en vez de la regla estricta.

    Solo en demo y nunca BTCUSD (SIN_AJUSTE_CONSENSO). Por defecto activo en los demás: medido sobre ~5,5
    meses sube las señales de 1,36 a 1,79/día en el Oro, 1,13 a 1,35 en el Nasdaq y 1,31 a 1,56 en EURUSD.
    Se apaga por instrumento con REGIMEN_CONSENSO_<SIMBOLO>=0."""
    if not demo:
        return set()
    return {sym for sym in TOPE_SPREAD
            if sym not in SIN_REGIMEN_CONSENSO and _b(f"REGIMEN_CONSENSO_{sym.upper()}", True)}


def _consenso_por_simbolo(demo: bool) -> dict:
    """Umbral y margen del CONSENSO por instrumento: UMBRAL_CONSENSO_<SIMBOLO> / MARGEN_CONSENSO_<SIMBOLO>
    (la clave lleva el símbolo en MAYÚSCULAS: UMBRAL_CONSENSO_GOLD, UMBRAL_CONSENSO_US100CASH...).

    Devuelve {símbolo: (umbral, margen)} SOLO con los instrumentos que traen clave en el .env; el resto usa
    el global (70/45). Reglas:
    - SOLO con MODO=demo. En real se ignoran por completo: todos los instrumentos van con 70/45, como siempre.
    - Suelo duro: umbral ≥ 50 y margen ≥ 25 (SUELO_*). Subirlos sí se puede: aprieta.
    - BTCUSD (SIN_AJUSTE_CONSENSO) no admite ajuste: su clave se ignora aunque esté en el .env.
    Un backtest de 1 año en H1 (dic-2026) mostró ~1,5x más señales en GOLD, US100Cash y EURUSD con 60/40;
    no es una ventaja demostrada, por eso el ajuste vive en demo y nunca toca a Bitcoin.
    """
    if not demo:
        return {}
    out = {}
    for sym in TOPE_SPREAD:
        if sym in SIN_AJUSTE_CONSENSO:
            continue
        u = os.getenv(f"UMBRAL_CONSENSO_{sym.upper()}", "").strip()
        m = os.getenv(f"MARGEN_CONSENSO_{sym.upper()}", "").strip()
        if not u and not m:
            continue
        out[sym] = (
            max(SUELO_UMBRAL_CONSENSO, min(100, int(float(u)) if u else UMBRAL_CONSENSO)),
            max(SUELO_MARGEN_CONSENSO, min(100, int(float(m)) if m else MARGEN_CONSENSO)),
        )
    return out


@dataclass
class Settings:
    modo: str = "solo_senales"
    symbol: str = "BTCUSD"           # instrumento principal (referencia del panel y de la prueba demo)
    simbolos: list = field(default_factory=lambda: list(TOPE_SPREAD))
    max_spread: dict = field(default_factory=lambda: dict(TOPE_SPREAD))
    magic: int = 7700000
    # Límites duros (no los decide el LLM)
    min_confianza: int = 70
    max_spread_usd: float = 80.0
    riesgo_pct: float = 0.25          # % del balance por operación
    # Topes de CANTIDAD: en MODO=demo valen 0 = SIN LÍMITE (y 0 es su valor por defecto); en real, los de siempre.
    max_posiciones: int = 1           # POR instrumento
    max_ops_dia: int = 3              # POR instrumento
    # Cartera (GLOBAL, todos los instrumentos con nuestro magic)
    max_posiciones_global: int = 6    # posiciones abiertas a la vez en toda la cartera
    max_ops_dia_global: int = 12      # operaciones abiertas hoy en toda la cartera
    max_perdidas_seguidas: int = 3    # cierres seguidos en pérdida hoy que cierran el grifo
    max_perdidas_simbolo_dia: int = 2 # cierres en pérdida hoy en el MISMO símbolo que pausan solo ese símbolo
    vol_recorte: bool = True         # VOL_RECORTE=0 lo apaga. Baja el riesgo (hasta la mitad) con el activo agitado (ADR-0031)
    racha_riesgo_mitad: int = 2       # tras N pérdidas seguidas globales hoy, multiplicar riesgo x 0.5
    max_riesgo_abierto_pct: float = 1.50  # pérdida si saltan TODOS los SL abiertos + el de la orden nueva, % del balance
    # Presupuesto y coordinación a nivel CUENTA completa (todos los bots/magics + manual)
    grupos_correlacion: dict = field(default_factory=lambda: dict(GRUPOS_CORRELACION_DEFAULT))
    max_posiciones_por_grupo: int = 2
    bloquear_apilamiento_cuenta: bool = True
    max_posiciones_por_simbolo: int = 2   # 1 o 2; la segunda, de otra familia y en la misma dirección. Solo en MODO=demo (ADR-0032)
    max_riesgo_abierto_cuenta_pct: float = 0.75
    min_sl_spreads: float = 4.0           # distancia mínima entrada→SL, en spreads: un SL pegado al spread se lo come el deslizamiento
    # Break-even del CONSENSO: al alcanzar +N R el stop se mueve a la entrada. 0 = apagado.
    # Pedido por el usuario el 10-dic al ver 8 posiciones pasar de +183,90 a -241,46 USD.
    # MEDIDO sobre 10 años (research/consenso/break_even.py): TODOS los niveles empeoran, y el daño
    # decrece al subir el umbral. Oro, frente a -237,5 R sin break-even:
    #   +0,3 R -> -1.414,6 R   +0,5 -> -1.132,4   +0,8 -> -785,3   +1,0 -> -637,7   +1,5 -> -455,8
    # Por eso el valor por defecto es 1,5: el menos dañino de los medidos. Ver ADR-0014.
    be_consenso_r: float = 1.5
    max_cierres_ajenos: int = 2           # si otro sistema cierra tantas posiciones nuestras en un día, se deja de abrir
    stop_diario_pct: float = 0.75     # GLOBAL (todos los instrumentos): pérdida diaria máxima, % del balance al inicio del día
    espera_consenso_horas: float = 4.0    # horas entre entradas de CONSENSO del mismo instrumento (0 = sin espera)
    min_rr: float = 1.5
    # Regla anti-entrada tardía (mesa/senal.py). Vale para TODAS las estrategias; no toca el riesgo.
    # Edad máxima de una señal, en minutos, por familia:
    max_edad_consenso_min: float = 60.0   # su vela H1 entera (el filtro de movimiento es el que protege)
    max_edad_pa_min: float = 5.0          # la misma vela M5 de confirmación
    max_edad_f2_min: float = 1440.0       # su vela D1 entera (el filtro de movimiento es el que protege)
    max_edad_agil_min: float = 1.5        # AGIL M15: máximo 90 s desde el cierre de vela (anti-tarde)
    max_mov_atr: float = 0.25             # si el precio ya se movió más que esto A FAVOR, se entraría tarde
    agil_max_mov_atr: float = 0.75        # AGIL M15: tope anti-tarde propio (igual a agil.MAX_MOV_ATR)
    squeeze_h1: bool = True               # SQUEEZE_H1: compresión BB + ruptura Donchian 12 H1
    squeeze_simbolos: tuple[str, ...] = ("BTCUSD", "ETHUSD")
    # Horario (hora El Salvador)
    hora_inicio: int = 7
    ciclo_min: int = 60               # cada cuántos minutos analizan los agentes (5..60, divisor de 60)
    consenso: bool = False            # CONSENSO=1: modo consenso experimental de agentes (solo demo)
    agil: bool = False                # AGIL=1: motor intradia M15/H1 en los 4 instrumentos
    # Salidas asimetricas del motor AGIL (toma parcial + runner + time-stop por estancamiento)
    agil_derisk_r: float = 1.0
    agil_derisk_sl_r: float = -0.35
    agil_be_r: float = 1.40
    agil_be_buffer_r: float = 0.15
    agil_parcial_r: float = 1.40
    agil_parcial_fraccion: float = 0.40
    max_desviacion_r: float = 0.25        # tope global anti-slippage: maxima desviacion adversa señal->vivo en fraccion de dist_sl
    agil_max_salto_ejecucion_r: float = 0.25
    agil_runner_tp_r: float = 4.5
    agil_timestop_velas: int = 8
    agil_timestop_min_r: float = 0.40
    # Riesgo dinamico AGIL por calidad de setup (A+ vs ESTANDAR)
    agil_riesgo_dinamico: bool = True
    agil_riesgo_estandar_pct: float = 0.15
    agil_riesgo_aplus_pct: float = 0.25
    # Filtro de sesion asiatica iliquida para US100Cash (03:00-07:59 UTC = 21:00-01:59 UTC-6)
    us100_bloqueo_horas_utc: tuple[int, ...] = (3, 4, 5, 6, 7)
    # Filtro de rupturas falsas M15 en GOLD durante sesion asiatica (00:00-06:59 UTC = 18:00-00:59 UTC-6)
    gold_ruptura_asia_horas_utc: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    # VIGILANCIA_CORTA=0: la regla de corte solo avisa en el log; no pasa nada a SOLO_ANALIZA/SOMBRA
    # (pedido del usuario 9-dic-2026: "todo en ambiente real nada en sombra").
    vigilancia_corta: bool = True
    # CIERRES_MANUALES_CUENTAN=0: un cierre MANUAL (reason client/mobile/web) no cuenta para MAX_CIERRES_AJENOS;
    # solo los de otro EA. El 10-dic 9 cierres manuales de las 04:01 bloquearon la apertura todo el dia.
    cierres_manuales_cuentan: bool = True
    # Umbral/margen del consenso POR instrumento {símbolo: (umbral, margen)}. Solo los que lo traen en el
    # .env y solo en demo; BTCUSD nunca está aquí. Ver _consenso_por_simbolo.
    consenso_por_simbolo: dict = field(default_factory=dict)
    # instrumentos cuyo voto de tendencia usa el régimen (par de medias). Ver _regimen_consenso.
    regimen_consenso: set = field(default_factory=set)
    # instrumentos donde el consenso NO opera (CONSENSO_<SIMBOLO>=0). Ver _consenso_apagado.
    consenso_apagado: set = field(default_factory=set)
    ciclo_seg: int = 0                # si es 10/15/20/30, analizan cada N SEGUNDOS (tiene prioridad sobre ciclo_min)
    hora_fin: int = 22
    tz_local: str = "America/El_Salvador"
    # MT5
    mt5_path: str = ""
    mt5_login: int = 0
    mt5_password: str = ""
    mt5_server: str = ""
    # Telegram
    tg_token: str = ""
    tg_chat_id: str = ""
    tg_comandos: bool = False         # leer comandos (getUpdates). Requiere un bot PROPIO.
    # LLM (API compatible con OpenAI: DeepSeek, OpenAI, OpenRouter...)
    llm_api_key: str = ""
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-chat"
    llm_timeout: float = 40.0
    # Panel web local
    panel_port: int = 8777
    miniapp_port: int = 8788          # Mini App de Telegram (solo lectura); es la que se publica por el túnel
    pausa_visual: float = 0.8         # segundos entre agentes, solo para que se vea el relevo en el panel
    # Rutas
    data_dir: Path = field(default_factory=lambda: ROOT / "data")
    log_dir: Path = field(default_factory=lambda: ROOT / "logs")

    @property
    def llm_on(self) -> bool:
        return bool(self.llm_api_key)

    def umbral_consenso(self, sym: str) -> int:
        """Puntos a favor que necesita el consenso en ESTE instrumento (global 70 si no tiene ajuste)."""
        return int(self.consenso_por_simbolo.get(sym, (UMBRAL_CONSENSO, MARGEN_CONSENSO))[0])

    def margen_consenso(self, sym: str) -> int:
        """Margen (a favor − en contra) que necesita el consenso en ESTE instrumento (global 45 si no tiene ajuste)."""
        return int(self.consenso_por_simbolo.get(sym, (UMBRAL_CONSENSO, MARGEN_CONSENSO))[1])

    def min_confianza_de(self, sym: str) -> int:
        """Confianza mínima del filtro de riesgo para ESTE instrumento.

        Si el instrumento tiene umbral propio, ese umbral ES su confianza mínima: si no, una propuesta de
        consenso con 60 a favor en GOLD la tumbaría «confianza 60 < 70». Para BTCUSD (y para cualquier
        instrumento sin ajuste) sigue mandando la MIN_CONFIANZA global."""
        return self.umbral_consenso(sym) if sym in self.consenso_por_simbolo else self.min_confianza

    def consenso_opera(self, sym: str) -> bool:
        """¿El consenso puede abrir en este instrumento? `CONSENSO_<SIMBOLO>=0` lo apaga solo para él."""
        return sym not in self.consenso_apagado

    def usa_regimen(self, sym: str) -> bool:
        """¿El voto de tendencia de este instrumento va por el par de medias? BTCUSD nunca."""
        return sym in self.regimen_consenso

    def texto_umbrales_consenso(self) -> str:
        """«BTCUSD 70/45, GOLD 60/40, ...» para el log de arranque y el panel."""
        return ", ".join(f"{x} {self.umbral_consenso(x)}/{self.margen_consenso(x)}" for x in self.simbolos)


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or ROOT / ".env", override=False)
    modo = os.getenv("MODO", "solo_senales").strip().lower() or "solo_senales"
    if modo not in MODOS:
        raise ValueError(f"MODO inválido: {modo!r}; usa uno de {MODOS}")
    demo = modo == "demo"
    s = Settings(
        modo=modo,
        symbol=os.getenv("SYMBOL", "BTCUSD"),
        magic=_i("MAGIC", 7700000),
        min_confianza=_i("MIN_CONFIANZA", 70),
        max_spread_usd=_f("MAX_SPREAD_USD", 80.0),
        riesgo_pct=_f("RIESGO_PCT", 0.25),
        # En demo el valor por defecto es 0 = SIN LÍMITE (la mesa opera sin topes de cantidad mientras se
        # ajustan las estrategias). En real, los topes de siempre.
        max_posiciones=_i("MAX_POSICIONES", SIN_LIMITE if demo else 1),
        max_ops_dia=_i("MAX_OPS_DIA", SIN_LIMITE if demo else 3),
        max_posiciones_global=_i("MAX_POSICIONES_GLOBAL", SIN_LIMITE if demo else 6),
        max_ops_dia_global=_i("MAX_OPS_DIA_GLOBAL", SIN_LIMITE if demo else 12),
        max_perdidas_seguidas=_i("MAX_PERDIDAS_SEGUIDAS", 3),
        max_perdidas_simbolo_dia=_i("MAX_PERDIDAS_SIMBOLO_DIA", 2),
        vol_recorte=_b("VOL_RECORTE", True),
        racha_riesgo_mitad=_i("RACHA_RIESGO_MITAD", 2),
        max_riesgo_abierto_pct=_f("MAX_RIESGO_ABIERTO_PCT", float(SIN_LIMITE) if demo else 1.50),
        grupos_correlacion=_grupos_correlacion(),
        max_posiciones_por_grupo=max(0, _i("MAX_POSICIONES_POR_GRUPO", 2)),
        max_posiciones_por_simbolo=min(2, max(1, _i("MAX_POSICIONES_POR_SIMBOLO", 2))),
        bloquear_apilamiento_cuenta=_b("BLOQUEAR_APILAMIENTO_CUENTA", True),
        max_riesgo_abierto_cuenta_pct=max(0.0, _f("MAX_RIESGO_ABIERTO_CUENTA_PCT", 0.75)),
        min_sl_spreads=_f("MIN_SL_SPREADS", 4.0),
        be_consenso_r=_f("BE_CONSENSO_R", 1.5),
        max_cierres_ajenos=_i("MAX_CIERRES_AJENOS", 2),
        stop_diario_pct=_f("STOP_DIARIO_PCT", float(SIN_LIMITE) if demo else 0.75),
        espera_consenso_horas=_f("ESPERA_CONSENSO_HORAS", 0.0 if demo else 4.0),
        min_rr=_f("MIN_RR", 1.5),
        max_edad_consenso_min=_f("MAX_EDAD_CONSENSO_MIN", 60.0),
        max_edad_pa_min=_f("MAX_EDAD_PA_MIN", 5.0),
        max_edad_f2_min=_f("MAX_EDAD_F2_MIN", 1440.0),
        max_edad_agil_min=_f("MAX_EDAD_AGIL_MIN", 1.5),
        max_mov_atr=_f("MAX_MOV_ATR", 0.25),
        agil_max_mov_atr=_f("AGIL_MAX_MOV_ATR", 0.75),
        squeeze_h1=_b("SQUEEZE_H1", True),
        squeeze_simbolos=tuple(x.strip().upper() for x in os.getenv("SQUEEZE_SIMBOLOS", "BTCUSD,ETHUSD").split(",") if x.strip()),
        hora_inicio=_i("HORA_INICIO", 7),
        hora_fin=_i("HORA_FIN", 22),
        ciclo_min=_i("CICLO_MIN", 60),
        ciclo_seg=_i("CICLO_SEG", 0),
        consenso=_i("CONSENSO", 0) == 1,
        agil=_i("AGIL", 0) == 1,
        agil_derisk_r=max(0.0, _f("AGIL_DERISK_R", 1.0)),
        agil_derisk_sl_r=min(0.0, max(-0.95, _f("AGIL_DERISK_SL_R", -0.35))),
        agil_be_r=max(0.0, _f("AGIL_BE_R", 1.40)),
        agil_be_buffer_r=max(0.0, _f("AGIL_BE_BUFFER_R", 0.15)),
        agil_parcial_r=max(0.0, _f("AGIL_PARCIAL_R", 1.40)),
        agil_parcial_fraccion=min(0.95, max(0.0, _f("AGIL_PARCIAL_FRACCION", 0.40))),
        max_desviacion_r=max(0.0, _f("MAX_DESVIACION_R", 0.25)),
        agil_max_salto_ejecucion_r=max(0.0, _f("AGIL_MAX_SALTO_EJECUCION_R", 0.25)),
        agil_runner_tp_r=max(0.0, _f("AGIL_RUNNER_TP_R", 4.5)),
        agil_timestop_velas=max(0, _i("AGIL_TIMESTOP_VELAS", 8)),
        agil_timestop_min_r=_f("AGIL_TIMESTOP_MIN_R", 0.40),
        agil_riesgo_dinamico=_b("AGIL_RIESGO_DINAMICO", True),
        agil_riesgo_estandar_pct=max(0.01, min(0.25, _f("AGIL_RIESGO_ESTANDAR_PCT", 0.15))),
        agil_riesgo_aplus_pct=max(0.01, min(0.25, _f("AGIL_RIESGO_APLUS_PCT", 0.25))),
        us100_bloqueo_horas_utc=_horas_utc("US100_BLOQUEO_HORAS_UTC", (3, 4, 5, 6, 7)),
        gold_ruptura_asia_horas_utc=_horas_utc("GOLD_RUPTURA_ASIA_HORAS_UTC", (0, 1, 2, 3, 4, 5, 6)),
        vigilancia_corta=_i("VIGILANCIA_CORTA", 1) == 1,
        cierres_manuales_cuentan=_i("CIERRES_MANUALES_CUENTAN", 1) == 1,
        mt5_path=os.getenv("MT5_PATH", ""),
        mt5_login=_i("MT5_LOGIN", 0),
        mt5_password=os.getenv("MT5_PASSWORD", ""),
        mt5_server=os.getenv("MT5_SERVER", ""),
        tg_token=os.getenv("TELEGRAM_TOKEN", ""),
        tg_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
        tg_comandos=_b("TELEGRAM_COMANDOS", False),
        llm_api_key=os.getenv("LLM_API_KEY", "") or os.getenv("DEEPSEEK_API_KEY", ""),
        llm_base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com"),
        llm_model=os.getenv("LLM_MODEL", "deepseek-chat"),
        panel_port=_i("PANEL_PORT", 8777),
        miniapp_port=_i("MINIAPP_PORT", 8788),
        pausa_visual=_f("PANEL_PAUSA_VISUAL", 0.8),
    )
    # Topes de seguridad: el .env no puede aflojar los límites por encima del encargo.
    s.riesgo_pct = min(s.riesgo_pct, 0.25)
    s.agil_riesgo_estandar_pct = min(s.agil_riesgo_estandar_pct, s.riesgo_pct)
    s.agil_riesgo_aplus_pct = min(s.agil_riesgo_aplus_pct, s.riesgo_pct)
    if demo:
        # DEMO: sin topes de CANTIDAD. 0 = sin límite (y es el valor por defecto); un número del .env se respeta
        # tal cual, no se recorta. Lo que NO cambia en demo: riesgo por operación (0,25 %), SL/TP, spread,
        # MIN_RR y la regla anti-entrada tardía. El umbral del consenso (y con él la confianza mínima del
        # instrumento) sí se puede ajustar en demo, pero solo con UMBRAL_CONSENSO_<SIMBOLO> y nunca en BTCUSD.
        s.max_posiciones = max(SIN_LIMITE, s.max_posiciones)
        s.max_ops_dia = max(SIN_LIMITE, s.max_ops_dia)
        s.max_posiciones_global = max(SIN_LIMITE, s.max_posiciones_global)
        s.max_ops_dia_global = max(SIN_LIMITE, s.max_ops_dia_global)
        s.max_perdidas_seguidas = max(1, min(s.max_perdidas_seguidas, 3))
        s.max_riesgo_abierto_pct = max(0.0, s.max_riesgo_abierto_pct)
        s.min_sl_spreads = max(0.0, s.min_sl_spreads)
        s.stop_diario_pct = max(0.0, s.stop_diario_pct)
    else:
        s.max_posiciones = min(s.max_posiciones, 1)
        s.max_ops_dia = min(s.max_ops_dia, 3)
        # Cartera: el .env puede APRETAR estos topes, nunca aflojarlos por encima del encargo (6 posiciones / 12 ops / 1,50 %)
        s.max_posiciones_global = max(1, min(s.max_posiciones_global, 6))
        s.max_ops_dia_global = max(1, min(s.max_ops_dia_global, 12))
        s.max_perdidas_seguidas = max(1, min(s.max_perdidas_seguidas, 3))
        s.max_riesgo_abierto_pct = min(s.max_riesgo_abierto_pct, 1.50)
        s.stop_diario_pct = min(s.stop_diario_pct, 0.75)   # política de cartera QUANT MASTER
    s.espera_consenso_horas = max(0.0, s.espera_consenso_horas)   # el consenso solo corre en demo
    s.max_spread_usd = min(s.max_spread_usd, 80.0)
    s.min_confianza = max(s.min_confianza, 70)
    s.min_rr = max(s.min_rr, 1.5)
    # Anti-entrada tardía: el .env solo puede APRETAR la regla (ventanas más cortas, movimiento más pequeño)
    s.max_edad_consenso_min = max(0.0, min(s.max_edad_consenso_min, 60.0))    # nunca más que su vela H1
    s.max_edad_pa_min = max(0.0, min(s.max_edad_pa_min, 5.0))
    s.max_edad_f2_min = max(0.0, min(s.max_edad_f2_min, 1440.0))              # nunca más que su vela D1
    s.max_edad_agil_min = max(0.0, min(s.max_edad_agil_min, 15.0))            # nunca más que su vela M15
    s.max_perdidas_simbolo_dia = max(0, s.max_perdidas_simbolo_dia)
    s.racha_riesgo_mitad = max(0, s.racha_riesgo_mitad)
    s.max_mov_atr = max(0.0, min(s.max_mov_atr, 0.25))
    s.agil_max_mov_atr = max(0.0, min(s.agil_max_mov_atr, 0.75))
    s.ciclo_min = s.ciclo_min if s.ciclo_min in (5, 10, 15, 20, 30, 60) else 60
    s.ciclo_seg = s.ciclo_seg if s.ciclo_seg in (10, 15, 20, 30) else 0
    pedidos = [x.strip() for x in os.getenv("SIMBOLOS", ",".join(TOPE_SPREAD)).split(",") if x.strip()]
    s.simbolos = [x for x in pedidos if x in TOPE_SPREAD] or ["BTCUSD"]
    s.max_spread = {k: v for k, v in TOPE_SPREAD.items()}
    s.max_spread["BTCUSD"] = s.max_spread_usd           # MAX_SPREAD_USD (ya topado a 80) aplica a BTC
    for k in TOPE_SPREAD:                                # MAX_SPREAD_<SIMBOLO> solo puede bajar el tope
        v = os.getenv(f"MAX_SPREAD_{k.upper()}", "").strip()
        if v:
            s.max_spread[k] = min(float(v), TOPE_SPREAD[k])
    s.symbol = s.simbolos[0]
    # Umbral/margen del consenso por instrumento (solo demo; BTCUSD nunca). No toca MIN_CONFIANZA global.
    s.consenso_por_simbolo = {k: v for k, v in _consenso_por_simbolo(demo).items() if k in s.simbolos}
    s.regimen_consenso = {k for k in _regimen_consenso(demo) if k in s.simbolos}
    s.consenso_apagado = {k for k in _consenso_apagado() if k in s.simbolos}
    s.data_dir.mkdir(exist_ok=True)
    s.log_dir.mkdir(exist_ok=True)
    return s
