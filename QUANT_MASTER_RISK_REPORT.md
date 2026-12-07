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
| Entrada tardía | la señal se ejecuta solo joven (consenso 5 min o 1 ciclo, PA su vela M5, F2 la 1.ª hora tras el cierre diario) y si el precio no se movió a favor > 0,25 ATR | operación | `mesa/senal.py`, `max_edad_*_min` / `max_mov_atr` |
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

**2026-12-07 — en `MODO=demo` no hay topes de CANTIDAD.** Para poder ajustar estrategias sin que la mesa se quede
sin cupo, en demo estos ajustes admiten `0 = sin límite` y 0 es su valor por defecto: `MAX_POSICIONES`,
`MAX_OPS_DIA`, `MAX_POSICIONES_GLOBAL`, `MAX_OPS_DIA_GLOBAL`, `MAX_PERDIDAS_SEGUIDAS`, `STOP_DIARIO_PCT`,
`MAX_RIESGO_ABIERTO_PCT` y `ESPERA_CONSENSO_HORAS` (la espera de 4 h entre entradas de consenso). En demo, un
número en el `.env` se respeta tal cual. El override de PA (2 posiciones / 6 ops en BTCUSD) tampoco vuelve a poner
un tope donde no lo hay (`runner.limites_pa`).
**En `MODO=real` no cambia nada**: mismos clamps y mismos valores por defecto, y un 0 NO significa «sin límite»
(`risk.sin_tope` solo desactiva un tope si el modo es demo). Tampoco cambia en ningún modo el riesgo por operación
(0,25 %), el SL/TP, el spread, `MIN_RR`, `MIN_CONFIANZA`, el umbral del consenso ni la regla anti-entrada tardía.
Sin topes, lo que impide duplicar una posición es la firma de la señal: **una señal = una operación** (al abrir, la
firma `estrategia|instrumento|lado|vela` queda marcada como EJECUTADA y no vuelve a abrir nunca).


## Regla anti-entrada tardía (2026-12-07)

Vale para TODAS las estrategias (CONSENSO, F2, PA) y **no toca el riesgo**: una señal nace una vez, guarda su
hora, su precio y el ATR de su propio marco temporal, y tiene **una sola oportunidad** de ejecutarse.

Se ejecuta solo si se cumplen las dos condiciones:

| | CONSENSO | PA | F2 |
|---|---|---|---|
| Edad máxima | 5 min, nunca menos que un ciclo | su vela M5 de confirmación (5 min) | 1.ª hora tras el cierre diario |
| Reloj desde | el **cierre de su vela H1** | el cierre de su **vela M5 de confirmación** | el **cierre del día** |
| Precio de referencia | cierre de la vela H1 | precio al detectar el patrón | cierre del día |
| ATR | ATR H1 | ATR14 M15 | ATR22 D1 |

Movimiento: si el precio ya recorrió **más de 0,25 ATR a favor** de la operación desde el precio de la señal,
no se entra —el movimiento que la señal predecía ya ocurrió y entrar sería perseguirlo. Un movimiento *en
contra* no descarta: la entrada es mejor que la de la señal.

**Una sola oportunidad.** Si en el ciclo en que nace no se puede abrir (cupo de cartera lleno, enfriamiento,
spread, veto, lote o error del bróker), la señal queda `DESCARTADA_TARDE` y **no se reintenta** cuando el cupo
se libere: hace falta una señal nueva. El motivo sale en el log y en `decisiones.csv` como
`descartada: tarde (edad X min / movimiento Y ATR)`, con las columnas `senal_edad_min` y `senal_mov_atr`.

El caso que la motivó: **EURUSD 2026-12-07**. El consenso dio VENTA 75 sobre la vela H1 de las 05:00 UTC y
durante media hora el único motivo fue «cartera: 2 posiciones abiertas (máx 2)». A las 06:30:46 saltaron los
stops de las dos de BTCUSD y a las 06:31 la orden entró a 1,08277 — 26 minutos y 0,68 ATR después de la señal.
Con la regla, esa orden ya no se abre.

Las tres se fechan por **su vela**, nunca por el primer ciclo que las vio: así ni un veto que dura media hora
ni un reinicio del servicio resucitan una señal vieja con edad 0. Las marcas de las velas vienen en hora de
SERVIDOR (Europe/Athens, UTC+2/+3) y se traducen a UTC antes de medir la edad.

Los topes se pueden APRETAR desde el entorno (`MAX_EDAD_CONSENSO_MIN`, `MAX_EDAD_PA_MIN`, `MAX_EDAD_F2_MIN`,
`MAX_MOV_ATR`), nunca aflojar por encima de los valores de arriba.
