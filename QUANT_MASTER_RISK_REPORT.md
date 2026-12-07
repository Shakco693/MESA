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


## Nasdaq: el voto que faltaba (2026-12-07)

Diagnóstico de «solo abre Bitcoin». En 2 días (1.265 ciclos): BTCUSD 10 señales (9 de PA), EURUSD 77,
**US100Cash 0 y GOLD 0**.

La aritmética del consenso: sin ruptura de 20 velas H1, los votos de ruptura (15) y volatilidad (10) valen 0,
así que se pierden 25 de los 100 puntos y hay que alinear las seis fuentes restantes para llegar a 70.
Para **US100Cash** el agente de Sentimiento solo votaba con el VIX en un extremo (≥30 o ≤13), donde pasa muy
poco tiempo. Su máximo alcanzable era:

```
10 (H1) + 15 (H4) + 10 (D1) + 20 (estructura) + 10 (noticias) = 65  <  70
```

**No podía operar por consenso nunca.** Arreglo: fuera de los extremos vota con la TENDENCIA del VIX
(`sentiment.tendencia_vix`, EMA50/200 en H4), igual que GOLD y EURUSD votan con la del índice dólar. El VIX al
alza es miedo creciente y pesa sobre las acciones. Techo: 65 → 75.

Medido con el replay del consenso sobre ~5,5 meses de velas H1 y la historia real de VIX y USDX (sin voto de
noticias, así que son suelos):

| instrumento | opera antes | opera después | máx antes | máx después |
|---|---:|---:|---:|---:|
| **US100Cash** | 2,7 % | **4,5 %** | 80 | **90** |
| GOLD | 3,6 % | 3,6 % | 90 | 90 |
| EURUSD | 4,2 % | 4,2 % | 90 | 90 |
| **BTCUSD** | 3,0 % | **3,0 %** | 80 | 80 |

La medición usa `strategy._tendencia` (cierre > EMA50 > EMA200), que es la regla que corre en vivo; el VIX la
cumple en un sentido u otro el 58 % del tiempo, así que el voto nuevo entra con regularidad.

GOLD y EURUSD no estaban rotos: ~4 % de las horas es alrededor de una oportunidad al día, y lo que impedía
que EURUSD *abriera* era el tope de cartera de 2 posiciones, no la señal.

**BTCUSD queda congelado** por petición del usuario (funciona: 8 de sus 10 señales se abrieron). Su rama de
Sentimiento sale antes de mirar el VIX o el dólar, y un test (`test_bitcoin_no_usa_vix_ni_dolar_ni_le_afectan_sus_cambios`)
falla si alguna vez deja de ser así.


## El filtro de persecución era el freno real (2026-12-07)

Con la Mesa sin dar señales, se midió cuál de los dos frenos del consenso corta de verdad. Replay sobre
~5,5 meses de velas H1, con la historia real de VIX y USDX y la regla de tendencia que corre en vivo:

**El margen (favor − contra ≥ 45) no corta nada.** Margen 45 vs 30: 1,0x en los cuatro instrumentos. Es
aritmética: si un lado llega a 70 de 100, al contrario le quedan 30 como mucho, y en la práctica mucho menos
porque los 25 puntos de ruptura y volatilidad suelen ser 0 para ambos. El margen ya viene cumplido solo.
**No se tocó.**

**El filtro de persecución sí.** Porcentaje de muestras en que el consenso llega a abrir:

| instrumento | pasa el umbral | **2,5 (antes)** | **3,0 (ahora)** | 3,5 | sin filtro |
|---|---:|---:|---:|---:|---:|
| US100Cash | 4,5 % | 1,1 % | **1,8 %** | 1,8 % | 4,5 % |
| GOLD | 3,6 % | 0,5 % | **0,9 %** | 1,4 % | 3,6 % |
| EURUSD | 4,2 % | 0,7 % | **0,9 %** | 1,4 % | 4,2 % |
| BTCUSD | 3,0 % | **0,9 %** | 0,9 % (congelado) | — | 3,0 % |

A 2,5 tiraba entre el **76 % y el 86 %** de las señales que YA habían pasado el umbral de 70 puntos. Con los
instrumentos en tendencia fuerte el precio vive lejos de su EMA50, así que vetaba precisamente las señales
más claras. Subido a **3,0**: las señales aproximadamente se duplican y sigue habiendo freno contra perseguir.

**BTCUSD se queda en 2,5** (`consenso.PERSECUCION_CONGELADA`): congelado por petición del usuario porque
funciona. `test_bitcoin_sigue_vetando_donde_los_demas_ya_entran` lo comprueba con el mismo precio estirado.

Los porcentajes son suelos: el replay no modela el voto de Noticias (10 puntos), que en vivo sí suma.


## Calibración del umbral por instrumento (2026-12-07)

Con 70/45 el consenso disparaba entre **0,04 y 0,08 veces al día** por instrumento —una señal cada ~20 días—
y la Mesa pasó dos días sin abrir nada fuera de Bitcoin. Medido sobre ~5,5 meses de velas H1, con la historia
real de VIX y USDX y la persecución ya en 3,0 ATR (señales por día):

| umbral/margen | 70/45 | 65/40 | 60/40 | **55/35** | 50/25 (suelo) |
|---|---:|---:|---:|---:|---:|
| GOLD | 0,05 | 0,54 | 0,56 | **1,28** | 1,37 |
| US100Cash | 0,04 | 0,55 | 0,59 | **1,13** | 1,23 |
| EURUSD | 0,08 | 0,81 | 0,83 | **1,27** | 1,32 |
| BTCUSD | 0,00 | 0,00 | 0,02 | — | — |

**Elegido 55/35** para Oro, Nasdaq y EURUSD: ~1,2 señales al día sin bajar al suelo duro. Sigue siendo
mayoría clara —55 puntos de 100 con 35 de margen son cuatro agentes de acuerdo y ninguno en contra— y el
umbral del instrumento pasa a ser su confianza mínima, para que el filtro de riesgo no tumbe su propia
propuesta. **BTCUSD se queda en 70/45**: congelado.

Verificado contra las velas H1 reales del 7-dic-2026, con la configuración exacta que corre:

| instrumento | operaciones hoy | mejor puntuación del día |
|---|---:|---:|
| US100Cash | **2** (02:00 y 16:00) | 70 |
| EURUSD | **2** (06:00 y 07:00) | 65 |
| GOLD | 0 | 35 |
| BTCUSD | 0 por consenso (su fuente es PA) | 35 |

**El Oro no es cuestión de umbral.** Pasó el día con las tres tendencias del Radar en neutral, así que perdió
35 puntos de salida y su techo fueron 35: ni bajando al suelo de 50 habría abierto. Cuando H4 y D1 salgan del
neutral llega a 65 y con 55/35 abre; históricamente son ~1,3 señales al día.

El Nasdaq tocó 70 una vez (19:00) y aun así no habría abierto: el precio estaba a −3,5 ATR de su EMA50 y lo
vetó el filtro de persecución. Bajar el umbral no basta por sí solo; hacían falta las dos palancas.


## La métrica de tendencia: régimen en vez de precio-confirma-media (2026-12-07)

Tras calibrar el umbral, el Oro seguía sin abrir. El diagnóstico vela a vela del 7-dic mostró **H4 y D1
votando 0 las 22 velas del día**. No era un fallo ni un umbral: `strategy._tendencia` exige DOS cosas a la
vez —que las medias estén en orden **y** que el cierre esté del lado correcto de la rápida—, así que
cualquier retroceso dentro de una tendencia pone el voto a 0 y tira 10-15 puntos.

El Oro estaba justo en ese estado todo el día: medias bajistas (EMA50 H4 3.687 < EMA200 3.816; EMA20 D1
3.747 < EMA50 3.914) con el precio rebotando por encima de la rápida. Techo del día: 30 puntos.

Se compararon tres formas de medir la tendencia (señales/día, umbral 55/35 y persecución 3,0):

| variante | GOLD | US100Cash | EURUSD | BTCUSD |
|---|---:|---:|---:|---:|
| estricta (`_tendencia`, la de siempre) | 1,36 | 1,13 | 1,31 | 0,06 |
| par de medias a media fuerza | 1,40 | 1,15 | 1,33 | 0,06 |
| **RÉGIMEN** (`_regimen`, manda el par de medias) | **1,79** | **1,35** | **1,56** | 0,06 |

Elegido el **régimen**: la tendencia la marca el par de medias y el cierre deja de poder anularla. Es la
definición clásica de régimen (cruce de medias) y no inventa nada: solo deja de descartar información
cuando el precio retrocede dentro de la tendencia.

Alcance acotado a propósito: `Radar.reg_h1/reg_h4/reg_d1` son campos NUEVOS; `tend_*` no cambia, así que F2,
PA, el veto de «contra tendencia» del Escéptico y todo lo demás siguen con la regla estricta. Solo el voto
del consenso de los instrumentos ajustados usa el régimen, y **BTCUSD nunca** (`SIN_AJUSTE_CONSENSO`). Se
apaga por instrumento con `REGIMEN_CONSENSO_<SIMBOLO>=0`.

Verificado sobre las velas H1 reales del 7-dic con la configuración exacta que corre:

| instrumento | antes | **ahora** |
|---|---:|---:|
| GOLD | 0 | **10** |
| US100Cash | 2 | 2 |
| EURUSD | 2 | 2 |
| BTCUSD | 0 | 0 (congelado) |
| **total** | 4 | **14** |

**Riesgo a vigilar:** las 10 del Oro son la misma idea repetida en velas H1 consecutivas. Con
`ESPERA_CONSENSO_HORAS=0` (demo) y sin topes de cantidad ni stop diario, una sola idea puede abrir diez
posiciones. La espera original del consenso era de 4 h.


## Recalibración con el RESULTADO, no sólo con el número de señales (2026-12-07, 16:00)

Las dos calibraciones anteriores contaron **cuántas** señales salían. Ninguna miró **cómo acababan**. El
replay `aas_diag/replay_umbral.py` (sólo lectura: no manda órdenes, no escribe `state.json`, no toca
posiciones) vuelve a pasar cada vela H1 cerrada por el código REAL del servicio —`radar`/`graficos`, el voto
por RÉGIMEN recién añadido, `sentiment.analizar` con el VIX y el USDX de cada momento, `consenso.votos` y
`consenso.proponer` con la persecución de cada instrumento, el escéptico, la regla anti-entrada tardía y
«una señal = una operación»— y además **resuelve cada señal** sobre las velas siguientes con el SL y el TP
reales (1,5 / 3,0 ATR H1; si una vela toca SL y TP, cuenta como pérdida).

Los titulares del pasado no se recuperan (las fuentes sólo publican las últimas horas), así que se mide en
dos escenarios que **acotan** la realidad: **A** = Noticias vota 0 (pesimista) y **B** = Noticias acompaña
al lado que ya domina (optimista). El escenario B reproduce exactamente la VENTA real de US100Cash del
7-dic a las 15:00 (ticket 640363343): 55 a favor / 0 en contra, entrada 26 449,19, SL 26 674,64,
TP 25 998,28. Eso es lo que da confianza en que el replay no es una maqueta.

Ventana de 32 días, operaciones y suma de R (gana +2R, pierde −1R, abierta 0):

| instrumento | esc. | 70/45 | 60/40 | 55/35 | 50/30 | 50/25 |
|---|---|---:|---:|---:|---:|---:|
| GOLD | A | 4 op +2R | **106 op +23R** | 150 op −7R | 153 op −4R | 153 op −4R |
| GOLD | B | 106 op +23R | **153 op −4R** | 294 op +44R | 297 op +50R | 297 op +50R |
| US100Cash | A | 7 op +14R | 86 op +14R | **102 op +16R** | 109 op +11R | 109 op +11R |
| US100Cash | B | 86 op +14R | 109 op +11R | **255 op +72R** | 263 op +76R | 263 op +76R |
| EURUSD | A | 8 op +7R | **92 op +55R** | 92 op +55R | 92 op +55R | 92 op +55R |
| EURUSD | B | 92 op +55R | **92 op +55R** | 340 op +72R | 349 op +76R | 349 op +76R |

Hay una identidad útil en la tabla: el escenario B con umbral U sale igual que el A con U−10, porque el voto
de Noticias vale justo 10 puntos. Lo que de verdad pasará con un umbral U queda **entre A(U) y A(U−10)**.

**Elegido, uno por instrumento** —que es para lo que existen las claves por símbolo:

| instrumento | antes | **ahora** | por qué |
|---|---|---|---|
| GOLD | 55/35 | **60/40** | con 55/35 el escenario conservador se va a NEGATIVO (−7R en 150 op). Con 60/40 el intervalo queda [−4R, +23R]: plano o positivo, y ~3 señales al día |
| US100Cash | 55/35 | **55/35** | el único que mejora al aflojar en los DOS escenarios (+16R y +72R). No se toca |
| EURUSD | 55/35 | **60/40** | con 60/40 da las mismas 92 operaciones y los mismos +55R en los dos escenarios (+0,60R por operación). Bajar a 55/35 añade 248 operaciones que rinden +0,21R |
| BTCUSD | 70/45 | **70/45** | congelado (`config.SIN_AJUSTE_CONSENSO`). Intacto |

70/45 queda descartado para los tres: con los titulares planos dispara 4-8 veces en 32 días, que es el
problema original. El suelo duro del código (50/25) no se toca y nadie baja de ahí.

**Avisos honestos.**

1. En los **últimos 5 días** el consenso pierde en Oro y EURUSD con *cualquiera* de los cinco umbrales
   (Oro −15R con 60/40, EURUSD −5R; ni 70/45 se salva). Es el régimen de esos días, no el umbral.
   El Nasdaq sí gana en esa ventana (+27R con 55/35 en el escenario B, 16 ganadas y 5 perdidas).
2. Sigue en pie el aviso de la sección anterior: con `ESPERA_CONSENSO_HORAS=0` una sola idea abre una
   posición por vela H1. Hoy el Oro habría abierto **10 VENTAS seguidas** del mismo movimiento con 55/35.
   Subirlo a 60/40 no arregla eso por sí solo; la palanca que lo arregla es la espera, no el umbral.
3. El replay no simula deslizamiento ni comisión, y el spread sólo entra en el veto de R:R.
4. El consenso sigue siendo **experimental y sólo demo**.
