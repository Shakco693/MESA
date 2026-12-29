# ADR-0008 · No se trocea por sesión

**Estado:** aceptada (9-dic-2026) · **Grado:** A

## Contexto

El usuario pidió que la Mesa operase sobre todo en la sesión de Nueva York, creyendo que ahí no abría.

## Decisión

**No se restringe por sesión.** El horario sigue en 0-23 h.

## Evidencia

Nada bloqueaba Nueva York: ya se opera ahí el 18 % de las veces. Y es **la peor sesión**:

| sesión | hora SV | n | PF | R medio | total |
|---|---|---|---|---|---|
| Tarde/noche | 15:00-18:00 | 211 | **2,14** | **+0,915R** | +193,2R |
| Londres | 01:00-07:30 | 367 | **2,06** | **+0,842R** | **+308,9R** |
| Solape Lon-NY | 07:30-10:30 | 384 | 1,52 | +0,416R | +159,6R |
| Asia | 18:00-01:00 | 295 | 1,50 | +0,419R | +123,5R |
| **Nueva York** | **10:30-15:00** | 268 | 1,57 | +0,452R | **+121,1R** |

Por instrumento, Nueva York es **negativa** en Oro (−0,230R) y el solape lo es en Bitcoin (−0,234R).

Restringir a Nueva York y su solape: **+280,6 R** frente a **+625,6 R** del resto del día.

Reproducible: `research/montecarlo/sesiones.py`.

## Lo que cuesta

Nada. Es la decisión de **no hacer** un cambio.

## Por qué tampoco se restringe a Londres, que sale mejor

Son **20 celdas** (5 sesiones × 4 instrumentos) miradas **a posteriori**, y alguna saldría bien por puro
azar. Las cinco sesiones son positivas en conjunto. Trocear después de mirar los datos es la definición
de ajustar a la muestra. Si alguna vez se restringe, hará falta una hipótesis *previa* y una
comprobación fuera de muestra.

## Cómo se revierte

`HORA_INICIO` y `HORA_FIN` en el `.env`. Antes, exigir hipótesis previa y prueba fuera de muestra.
