# LH — H4–M1 LIQUIDITY HUNTER · protocolo de validación

> **29-dic-2026: estos resultados no valen.** El contexto usa el cierre de una vela H4 y las señales salen dentro de esa misma vela, antes
> de que cierre. En vivo da cero señales. Ver [ADR-0032](../../docs/adr/0032-mercado-actual.md).

**Estado actual: `SOMBRA`.** Detecta, registra y se puede mirar en el panel. **No opera.**
No pasa a `EXPERIMENTAL` hasta que este protocolo dé resultado, y se registra ANTES de correrlo
para que no se pueda elegir el resultado a posteriori.

## Por qué existe esta familia

La autopsia de las 10 operaciones del CONSENSO del 7-dic-2026 (−364,62 USD, 3 ganadas, R medio −0,49)
encontró tres fallos concretos:

| Fallo medido | Lo que LH impone |
|---|---|
| 3 de 10 vendieron por debajo del rango entero de la hora siguiente | entrada solo tras barrido **y recuperación** del nivel |
| en 3 de 10 el mejor momento fue el minuto cero | CHOCH/BOS confirmado **antes** de entrar |
| 0 de 10 llegaron a +1 R con el objetivo en +2 R | objetivo **0,5–1 R** |
| stop a 1,5 ATR, golpeado por ruido (MAE −0,95 R en 4 de 10) | stop **detrás de la mecha del barrido** |
| el Nasdaq abrió 6 veces la misma idea | **una entrada por vela H4** |

El cambio de fondo: el consenso vota sobre indicadores («hay condiciones»); LH espera un evento
(«ha pasado algo»).

## Hipótesis que se prueba

> Tras un barrido de liquidez H4 **recuperado**, un desplazamiento que rompe estructura en M1 y un
> **segundo** retroceso respetado, la continuación tiene ventaja suficiente para pagar un objetivo de
> 0,5–1 R después de costes.

La parte falsable es el **segundo** retroceso. La familia PA ya opera un barrido (patrón BL) sin esa
condición y da PF 0,60–0,71. Si LH no supera claramente a BL, la hipótesis es falsa y no se despliega.

## Métricas y umbrales de aprobación

Se usan los mismos que `mesa/vigilancia.py` aplica para CORTAR una estrategia viva, para que una familia
no pueda nacer ya por debajo del listón que la mataría:

| Métrica | Umbral para aprobar |
|---|---|
| Operaciones (n) | ≥ 200 por instrumento |
| Profit Factor | ≥ 1,25 **después** de spread y comisiones reales |
| Expectativa (R medio) | > 0 con **t ≥ 2,0** |
| Caída máxima | ≤ 6 R (el límite de `regla_corte`) |
| Racha de pérdidas | ≤ 8 |
| Acierto | se mide, no se exige: con TP 1 R hace falta > 50 % + costes |

Que quede dicho antes de medir: **con TP 0,5 R hace falta más del 67 % de acierto solo para empatar**,
antes de spread. Es la trampa que el propio encargo señala y la primera que hay que comprobar.

## Pasos

1. **IS** (in-sample): 60 % más antiguo de la muestra, por instrumento. Ajuste de parámetros aquí y solo aquí.
2. **OOS** (out-of-sample): 40 % restante, con los parámetros congelados del paso 1. Sin tocar nada.
3. **Walk-forward**: ventanas móviles, para ver si los parámetros aguantan fuera de su trozo.
4. **Costes reales**: spread del instrumento y deslizamiento. Si una variante solo gana sin costes, se descarta.
5. **Por sesión**: Asia / Londres / Nueva York por separado. Si solo funciona en una, se despliega solo ahí.
6. **COMPRA vs VENTA por separado**: una estrategia que solo funciona en un lado es media estrategia.
7. **Barridos que continúan**: qué porcentaje de barridos detectados acaba en continuación. Es el número
   que dice si la premisa es cierta, independientemente de la ejecución.
8. **Sombra en demo**: con el detector ya desplegado en SOMBRA, comparar sus señales en vivo con las del
   backtest sobre las mismas velas. Si divergen, hay un fallo de paridad y se para.

## Reglas de seguridad que lleva el módulo

- Una posición por instrumento y una entrada por vela H4 de contexto.
- Sin barrido confirmado **y recuperado**, no hay entrada.
- No se persigue una confirmación que ya pasó (más de 2 velas M1).
- El stop no se amplía nunca.
- Salida por tiempo a las 4 h.
- Respeta el stop diario y el tope de spread de la Mesa, como cualquier otra familia.

## Decisión

- Pasa los 8 pasos → `EXPERIMENTAL` en demo, riesgo 0,10 %, con la regla de corte de `vigilancia.py` activa.
- No los pasa → se queda en `SOMBRA` y se documenta por qué. Igual que PA, que no aprobó y por eso
  solo opera por petición expresa del usuario y con aviso.


## Primera pasada sobre velas reales (7-dic-2026)

Embudo de detección sobre ~29 días de velas H4 + M1 reales de MT5, con los parámetros de partida:

| instrumento | velas H4 | contexto | barrido recuperado | BOS | **señal** |
|---|---:|---:|---:|---:|---:|
| GOLD | 173 | 47 (27 %) | 23 (49 %) | 21 (91 %) | **4** (19 %) |
| US100Cash | 173 | 60 (35 %) | 24 (40 %) | 23 (96 %) | **4** (17 %) |
| EURUSD | 166 | 60 (36 %) | 20 (33 %) | 18 (90 %) | **1** (6 %) |

**El dato del paso 7 ya está: en torno al 40 % de los barridos se recuperan, y de esos solo el 6-19 %
llega a una entrada válida.** El filtro que más corta es, como se quería, el segundo retroceso: 53 de los
62 barridos con desplazamiento se caen ahí.

Esta primera pasada encontró tres defectos del detector, los tres corregidos:

1. **El barrido solo miraba el nivel H4.** El encargo dice «rompe el mínimo del RANGO **o** el mínimo
   relevante H4» y faltaba el primero, que es el caso común: con solo el nivel H4 salían **0 barridos en
   168 oportunidades**. Añadido `rango_inicial()`.
2. **La búsqueda del desplazamiento no tenía tope**, así que recorría las 4 h enteras y acababa encontrando
   algo siempre: el 100 % de los barridos daban BOS. Acotada a `desplaza_max` velas.
3. **Señales con el stop pegado a la entrada** (EURUSD 16-nov: entrada 1,1006 y stop 1,1006). 1 R valía
   casi nada y el lote que habría salido del sizing era enorme. Añadido `sl_min_atr`.

### Lo que esto todavía no dice

Frecuencia: **9 señales en 29 días entre los tres instrumentos**, ~0,1 al día por instrumento. A ese ritmo
reunir las 200 operaciones por instrumento que pide este protocolo llevaría **años**. Antes de medir
rentabilidad hay que decidir una de dos:

- **aflojar la detección** (mecha mínima, tamaño del desplazamiento, banda del retroceso) y volver a medir
  el embudo, o
- **ampliar la muestra**: más instrumentos y más historia M1.

No se toca ningún parámetro para «conseguir» señales sin volver a pasar por aquí: ese fue exactamente el
error del 7-dic con el consenso —aflojar hasta que disparara, sin comprobar si disparaba mejor—.


## Detección aflojada y embudo definitivo (7-dic-2026)

Barrido de 5 configuraciones, midiendo el embudo completo en cada una (29 días de muestra):

| config | qué afloja | señales |
|---|---|---:|
| A base | — | 9 |
| B +tiempo | recuperación 15→25, ventana de barrido 90→150, retroceso 25→60 | 18 |
| **C +contexto** | **B + mecha 25 %→15 %, cuerpo 15 %→10 %** | **31** |
| D +retroceso | C + banda del retroceso 20 %→12 %, desplazamiento 1,0→0,8 ATR | 37 |
| E +estructura | D + ventana de estructura 12→20, retroceso máx 85 %→90 % | 46 |

**Elegida C.** D y E dan más señales, pero aflojan la banda del retroceso, el tamaño del desplazamiento y la
ventana de estructura — que **son la hipótesis que se está probando**. Aflojar lo que se mide es exactamente
como se engañaron las decisiones del consenso esta mañana. C relaja solo el contexto H4 (qué cuenta como
mecha significativa, el umbral más arbitrario de todos) y los plazos.

Embudo con C sobre **toda** la historia M1 que tiene el bróker:

| instrumento | días | velas H4 | contexto | barrido | BOS | **señal** | señ/día | compras/ventas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GOLD | 82 | 345 | 176 (51 %) | 90 (51 %) | 87 (97 %) | **21** | 0,26 | 9 / 12 |
| US100Cash | 82 | 346 | 187 (54 %) | 92 (49 %) | 83 (90 %) | **23** | 0,28 | 11 / 12 |
| EURUSD | 77 | 331 | 185 (56 %) | 75 (41 %) | 70 (93 %) | **17** | 0,22 | 3 / 14 |

**61 señales en 82 días**, ~0,25 al día por instrumento (~90 al año).

### Dos problemas que esto deja al descubierto

**1. La muestra tiene techo.** El bróker solo guarda **82 días de M1** (80.000 velas, desde mediados de
septiembre). Para las 200 operaciones por instrumento que pide este protocolo harían falta **~2,2 años** de
historia M1. No se puede, con estos datos. Hay que elegir:

- bajar el n exigido y aceptar menos potencia estadística (con n≈20 por instrumento, un t≥2 es mucho pedir);
- agrupar los tres instrumentos (n≈61) y validar la familia, no cada instrumento;
- conseguir historia M1 de otra fuente;
- dejarla en SOMBRA y acumular hacia delante (~22 señales al mes entre los tres: un año da ~260).

**2. El desplazamiento no filtra.** Pasa el **90-97 %** de los barridos recuperados. Como fase discriminante
no está haciendo nada; los filtros reales son el contexto (≈53 %), el barrido recuperado (≈47 %) y el
segundo retroceso (≈25 %). O se endurece o se reconoce que es decorativo.

**3. EURUSD está desequilibrado**: 3 compras contra 14 ventas. El paso 6 (COMPRA vs VENTA por separado) no
se podrá responder para ese instrumento con esta muestra.


## Primera medición de rentabilidad (7-dic-2026) — PRELIMINAR

61 señales sobre los 82 días de M1 disponibles. Entrada al cierre de la vela de confirmación, simulación
M1 hacia delante, el SL manda si una vela toca los dos, salida por tiempo a 4 h, spread real descontado.

| TP | n | acierto | PF | R medio | total R | caída | racha | t | regla de corte |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0,5 R | 61 | 75,4 % | 1,23 | +0,053 | +3,2 | 8,5 R | 4 | +0,65 | **CORTA** (caída > 6 R) |
| 1,0 R | 61 | 70,5 % | 1,64 | +0,225 | +13,7 | 4,2 R | 2 | +1,85 | pasa |
| **1,5 R** | 61 | 62,3 % | **1,81** | **+0,349** | **+21,3** | 4,5 R | 4 | **+2,25** | pasa |

**El TP corto es peor, y es justo lo que avisaba el encargo.** Con 0,5 R el acierto sube al 75,4 % —suena
muy bien— pero el empate está en el 67 %, así que el margen es mínimo: PF 1,23 y una caída de 8,5 R que
dispara la regla de corte. La modalidad «conservadora» es la única de las tres que no sobreviviría.

### Por instrumento y lado (TP 1 R)

| instrumento | n | acierto | PF | R medio | t |
|---|---:|---:|---:|---:|---:|
| **US100Cash** | 23 | 78,3 % | **3,06** | **+0,500** | **+2,75** |
| GOLD | 21 | 71,4 % | 1,89 | +0,298 | +1,42 |
| **EURUSD** | 17 | 58,8 % | **0,54** | **−0,236** | −1,05 |

Partido por lado, aparece el patrón: **las ventas sostienen el resultado y las compras no**. GOLD ventas
PF 3,46 / t +2,15 frente a GOLD compras PF 0,96 (plano). US100Cash ventas PF 4,36 frente a compras 2,24.
EURUSD ventas PF 0,43 es el lastre, y sus compras son n=3 (no dicen nada).

### Por sesión (TP 1 R)

| sesión (hora de servidor) | n | acierto | R medio |
|---|---:|---:|---:|
| Asia 00-08 | 21 | 76,2 % | +0,371 |
| **Londres 08-16** | 22 | 59,1 % | **−0,073** |
| NY 16-24 | 18 | 77,8 % | +0,419 |

### Veredicto

Con TP 1,5 R la estrategia **pasa 4 de los 5 umbrales** de este protocolo: PF 1,81 (≥1,25), expectativa
+0,349 R con t 2,25 (≥2,0), caída 4,5 R (≤6) y racha 4 (≤8). **Falla el quinto, y es el que más importa:
n = 61 frente a los 200 por instrumento exigidos.**

Tres razones para no deducir de aquí que la estrategia funciona:

1. **La muestra es un solo régimen.** 82 días en los que todo caía. Que las ventas vayan bien y las compras
   no es exactamente lo que cabría esperar de un mercado bajista: puede ser el régimen, no la ventaja.
2. **Es todo in-sample.** No hay separación IS/OOS: con n=61 un 60/40 daría 37/24, demasiado poco para que
   signifique algo. Además la configuración C se eligió mirando estos mismos datos —por número de señales,
   no por rentabilidad, lo que limita el sesgo, pero no lo elimina—.
3. **Por instrumento el n es de 17 a 23.** Cualquier t calculado sobre eso es frágil.

### Qué hacer con esto

- **No pasa a EXPERIMENTAL.** Sigue en SOMBRA. Es un resultado prometedor, no una ventaja demostrada.
- **Quitar EURUSD** de la lista: PF 0,54, expectativa negativa y un lado (compras) con n=3.
- **TP 1,5 R**, no 0,5 R, si algún día opera. Los datos contradicen la preferencia inicial del encargo.
- **Acumular hacia delante en SOMBRA**: ~22 señales al mes entre los tres instrumentos; en un año se llega
  a una muestra con la que esta medición significaría algo de verdad.
- Vigilar si el resultado aguanta cuando el mercado deje de caer. Es la prueba que falta.
