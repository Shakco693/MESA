# ADR-0025 · ORB de oro opera en la hora en que se validó

**Estado:** propuesta (29-dic-2026) · **Grado:** B — t 2,0 desde 2022 y percentil ≥99 desde 2016, pero pierde en 2001-2016

## Contexto

`research/gold_lab` lee un CSV en hora de **servidor** (Europe/Athens) y sus comentarios dicen «UTC». Producción creyó el comentario y convirtió a UTC: el rango 00-06 y la ventana 07-11 quedaron 2-3 horas corridos. Es la trampa 4 de `trampas-conocidas`.

## Decisión

`estrategia_orb_gold` usa las horas del servidor, tal cual llegan las velas de MT5. Los parámetros pasan a llamarse `asia_horas` y `londres_horas`.

## Evidencia

Neto de spread y swap, `research/revision_20261229/orb_hora.py`:

| Hora | PF 2016-22 | PF 2022-26 | Percentil azar |
|---|---:|---:|---:|
| servidor (validada) | 1,39 | 1,47 | 100 |
| servidor +1 / +2 / +3 h | 1,35 / 1,32 / 1,21 | 1,51 / 1,54 / 1,70 | 99 / 99 / 97 |
| UTC (producción) | 1,05 | 1,06 | 27 |

Sin swap, la hora de servidor da 1,45 / 1,50: reproduce el 1,473 / 1,553 publicado.

## Lo que cuesta

En 2001-2016 pierde en cualquiera de las dos horas (PF 0,82): la ventaja, si existe, es de la última década. Debería estar en EXPERIMENTAL hasta tener historial real.

## Cómo se revierte

Volver a convertir el índice a UTC en `_indice_servidor`.
