# QUANT MASTER — Política de riesgo (vigente desde 2026-12-06)

Todos los límites son filtros DUROS en `mesa/risk.py::puede_operar` (el panel los muestra con `evaluar_filtros`,
y un test garantiza que ambos coinciden). Aplican solo a posiciones propias (magic 7700000).

| Límite | Valor | Ámbito | Dónde |
|---|---|---|---|
| Riesgo por operación | ≤ 0,25 % (incubación 0,10 %; lote mínimo admitido si ≤ 0,25 %) | operación | `config.py` (tope no relajable), `despliegue.json` |
| Stop diario | −0,75 % del balance al inicio del día (realizado + flotante) | cartera | `STOP_DIARIO_PCT`, tope 0,75 |
| Pérdidas consecutivas | 3 cierres seguidos en pérdida hoy → no abre más hoy | cartera | `Limites.max_perdidas_seguidas` |
| Operaciones por día | 3 por instrumento y 12 en total | instrumento / cartera | `Limites.max_ops_dia(_global)`, `MAX_OPS_DIA_GLOBAL` |
| Posiciones abiertas | 1 por instrumento (PA: 2 en BTCUSD) y 6 en total | instrumento / cartera | `Limites.max_posiciones(_global)`, `MAX_POSICIONES_GLOBAL` |
| Riesgo abierto | ≤ 1,50 % (SL de todas las abiertas + la nueva; SL ya en ganancia = 0; sin SL = bloquea) | cartera | `Limites.max_riesgo_abierto_pct`, `MAX_RIESGO_ABIERTO_PCT` |
| RR mínimo | ≥ 1,5 en el filtro (F2 usa TP 10 ATR / SL 3 ATR ≈ 3,3) | operación | `MIN_RR` |
| Corte por estrategia | caída > máx(2×caída IS, 6 R); n ≥ 10 con R medio < 0 y t < −1,5; racha > 8 | estrategia | `mesa/vigilancia.py` |

Los controles DEMO (`MODO=demo`, la cuenta debe ser demo) se comprueban antes que cualquier otro filtro.

**2026-12-07 — cambio de los topes de cartera.** Estaban en 2 posiciones / 6 operaciones / 0,50 % de riesgo abierto.
Con esos valores, las 2 posiciones que PA puede tener en BTCUSD agotaban por sí solas toda la cartera y dejaban sin
operar al resto de instrumentos (EURUSD, GOLD, US100Cash): el ciclo seguía dando señal y avisando por Telegram, pero
nunca abría. Ahora la cartera admite 6 posiciones y 12 operaciones al día, y el riesgo abierto sube a 1,50 % (6 × el
0,25 % máximo por operación). El **stop diario de −0,75 %** no cambia: sigue siendo el freno real, porque cuenta el
flotante y corta las aperturas mucho antes de que el riesgo abierto llegue a su tope.
Los tres se pueden APRETAR desde el `.env` (`MAX_POSICIONES_GLOBAL`, `MAX_OPS_DIA_GLOBAL`, `MAX_RIESGO_ABIERTO_PCT`),
nunca aflojar por encima de estos valores.
