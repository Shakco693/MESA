# ADR-0010 · La frecuencia diaria no es alcanzable

**Estado:** aceptada (9-dic-2026) · **Grado:** D (refutado)

## Contexto

El usuario señaló que la expectativa de ~97 operaciones **al año** debería ser **diaria**. Son 98 al día
entre cuatro instrumentos: ~24 por instrumento, es decir disparar en el 100 % de las velas H1, el 25 %
de las M15 o el 8 % de las M5.

## Decisión

**No se persigue esa frecuencia.** La expectativa se mantiene en ~97 al año.

## Evidencia

### La física: el spread no encoge con el marco

El stop es 1,5 ATR. El ATR se reduce al bajar de temporalidad; **el spread no**. El coste de entrada
medido en R se dispara:

| | H1 | M15 | M5 | M1 |
|---|---|---|---|---|
| BTCUSD | 14,9 % | 18,1 % | **33,4 %** | **66,9 %** |
| ETHUSD | 15,9 % | 29,9 % | **81,4 %** | — |
| GOLD | 5,1 % | 5,7 % | 6,1 % | 19,1 % |
| US100Cash | 3,9 % | 5,7 % | 8,4 % | 17,2 % |

En Bitcoin a M1 **dos tercios de cada operación se los lleva el spread antes de empezar**.

### Y se confirma al medirlo

DON en M5 acortando el canal al máximo (20 velas):

| | ops/día | PF | t |
|---|---|---|---|
| BTCUSD | 3,16 | **0,62** | **−5,28** |
| ETHUSD | 3,17 | **0,44** | **−9,34** |
| GOLD | 1,98 | 1,00 | +0,04 |
| US100Cash | 1,43 | 1,07 | +0,54 |

Techo medido: **~10 operaciones al día en total**, y a ese ritmo las criptos pierden con fuerza y los
índices quedan en ruido.

Reproducible: `research/montecarlo/frecuencia_diaria.py`.

## Lo que cuesta

Aceptar que la Mesa está quieta la mayor parte del tiempo. La mediana entre operaciones de cartera es
1,2 días, el 28 % de las esperas pasan de 3 días y el 9 % de una semana.

## Qué haría falta para esa frecuencia

Otra cosa, no un ajuste: muchos más instrumentos, spreads de bróker institucional (no un CFD con 40
puntos en Bitcoin) y probablemente otro modelo de negocio. No es un parámetro que se pueda mover.

## Cómo se revierte

No aplica: es una decisión de no hacer. Para reabrirla haría falta cambiar de bróker o de universo, y
remedir el coste en R con los spreads nuevos.
