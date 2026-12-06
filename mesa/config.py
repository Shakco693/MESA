"""Configuración: todo sale de .env / variables de entorno. Nada secreto en git."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
MODOS = ("solo_senales", "demo", "real")


def _f(name: str, default: float) -> float:
    v = os.getenv(name, "").strip()
    return float(v) if v else default


def _i(name: str, default: int) -> int:
    v = os.getenv(name, "").strip()
    return int(v) if v else default


def _b(name: str, default: bool) -> bool:
    v = os.getenv(name, "").strip().lower()
    return default if not v else v in ("1", "true", "si", "sí", "yes", "on")


@dataclass
class Settings:
    modo: str = "solo_senales"
    symbol: str = "BTCUSD"
    magic: int = 7700000
    # Límites duros (no los decide el LLM)
    min_confianza: int = 70
    max_spread_usd: float = 80.0
    riesgo_pct: float = 0.25          # % del balance por operación
    max_posiciones: int = 1
    max_ops_dia: int = 3
    stop_diario_pct: float = 1.0      # pérdida diaria máxima, % del balance al inicio del día
    min_rr: float = 1.5
    # Horario (hora El Salvador)
    hora_inicio: int = 7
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
    pausa_visual: float = 0.8         # segundos entre agentes, solo para que se vea el relevo en el panel
    # Rutas
    data_dir: Path = field(default_factory=lambda: ROOT / "data")
    log_dir: Path = field(default_factory=lambda: ROOT / "logs")

    @property
    def llm_on(self) -> bool:
        return bool(self.llm_api_key)


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or ROOT / ".env", override=False)
    modo = os.getenv("MODO", "solo_senales").strip().lower() or "solo_senales"
    if modo not in MODOS:
        raise ValueError(f"MODO inválido: {modo!r}; usa uno de {MODOS}")
    s = Settings(
        modo=modo,
        symbol=os.getenv("SYMBOL", "BTCUSD"),
        magic=_i("MAGIC", 7700000),
        min_confianza=_i("MIN_CONFIANZA", 70),
        max_spread_usd=_f("MAX_SPREAD_USD", 80.0),
        riesgo_pct=_f("RIESGO_PCT", 0.25),
        max_posiciones=_i("MAX_POSICIONES", 1),
        max_ops_dia=_i("MAX_OPS_DIA", 3),
        stop_diario_pct=_f("STOP_DIARIO_PCT", 1.0),
        min_rr=_f("MIN_RR", 1.5),
        hora_inicio=_i("HORA_INICIO", 7),
        hora_fin=_i("HORA_FIN", 22),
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
        pausa_visual=_f("PANEL_PAUSA_VISUAL", 0.8),
    )
    # Topes de seguridad: el .env no puede aflojar los límites por encima del encargo.
    s.riesgo_pct = min(s.riesgo_pct, 0.25)
    s.max_posiciones = min(s.max_posiciones, 1)
    s.max_ops_dia = min(s.max_ops_dia, 3)
    s.stop_diario_pct = min(s.stop_diario_pct, 1.0)
    s.max_spread_usd = min(s.max_spread_usd, 80.0)
    s.min_confianza = max(s.min_confianza, 70)
    s.min_rr = max(s.min_rr, 1.5)
    s.data_dir.mkdir(exist_ok=True)
    s.log_dir.mkdir(exist_ok=True)
    return s
