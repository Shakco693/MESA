# ADR-0003 · Distancia mínima del SL en spreads

**Estado:** aceptada (8-dic-2026) · **Grado:** A

## Contexto

El deslizamiento costó 35,53 USD sobre un resultado de +41,74 en Bitcoin los días 7 y 8: se comió casi
toda la ganancia del periodo.

## Decisión

`MIN_SL_SPREADS = 4`. Una orden cuyo stop esté a menos de 4 spreads de la entrada no se abre.

## Evidencia

El deslizamiento no es aleatorio: depende de lo ceñido que esté el stop.

| stop / spread | 15-75× | 8× | **5,8×** | **4,3×** |
|---|---|---|---|---|
| desliza | 0,01-0,02 R | 0,03 R | **0,12 R** | **0,25 R** |

En R duele el doble si el stop mide la mitad, porque **R *es* el stop**. Y un stop ceñido salta en
movimientos rápidos, que es cuando el libro se vacía.

Probado contra tres hipótesis de coste (`k` = spreads deslizados al saltar):

| k | sin regla | con mínimo 4× |
|---|---|---|
| 0,5 optimista | +770,0 R · caída 55,3 R | +755,4 R · caída **38,0 R** |
| **1,0 el medido** | +660,3 R · caída 75,9 R | **+713,3 R · caída 39,5 R** |
| 1,5 pesimista | +550,6 R · caída 100,1 R | +671,2 R · caída **41,1 R** |

Con el coste real **la regla no cuesta rendimiento: lo añade**, y parte la caída por la mitad.

Reproducible: `research/montecarlo/deslizamiento.py`.

## Lo que cuesta

Rechaza operaciones que habrían ganado. Y el umbral es estadístico, no una garantía: la operación que
motivó la regla (8-dic 04:00, stop a 4,3×, deslizó 0,25 R) queda **justo por encima** y se seguiría
operando. Fue deliberado: correr el umbral para tapar un caso concreto es ajustar a la muestra.

DON pone el stop a 1,5 ATR —unos 15 spreads en Bitcoin— y no lo roza nunca.

## Cómo se revierte

`MIN_SL_SPREADS=0` en el `.env`.
