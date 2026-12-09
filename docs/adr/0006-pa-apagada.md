# ADR-0006 · PA se apaga

**Estado:** sustituida por [ADR-0011](0011-pa-reactivada-sin-ep.md) el mismo 9-dic · **Grado:** A

> El diagnóstico de este ADR **sigue siendo válido**: PA no tiene ventaja. Lo que cambió es la
> decisión de operarla igualmente, por la política de «nada en sombra» y porque el usuario pidió
> varias operaciones al día. ADR-0011 la reactiva sin el patrón EP.

## Contexto

Bitcoin perdía todas las operaciones y el usuario pidió validar por qué: «¿está viendo mal, qué error
está presentando?».

## Decisión

`research/pa/despliegue.json` → **SOLO_ANALIZA**. Mide y no opera.

## Evidencia

**20 de 20 operaciones en cinco días fueron VENTA, mientras Bitcoin subía un 3,8 %.**

No es un fallo de código. PA filtra por `signo(EMA50 − EMA200)` en H1 y **solo opera a favor** de esa
tendencia. Con la EMA50 en 47.439 y la EMA200 en 50.118, la tendencia marcó bajista en **400 de las
últimas 400 velas M15**: PA no es que eligiera mal, **no podía comprar**. Vendía cada rebote dentro de
una estructura bajista que va con retraso.

- En vivo: 20 operaciones, **−182,82 USD**, 45 % de aciertos.
- En backtest: 5.221 operaciones, PF **0,67**, R medio −0,195, **t −12,53**.

## Lo que cuesta

**Menos operaciones, y se notará.** PA era la única familia que abría en Bitcoin con regularidad: 19 de
21 señales ejecutadas en tres días. Con ella apagada, Bitcoin depende solo de DON, que necesita régimen
alcista y ruptura de canal.

El usuario verá la Mesa más quieta. Es el precio de que lo que abra tenga ventaja medida detrás.

## La lección

Que una familia **abra muchas operaciones no la hace útil**. PA parecía la más activa del sistema y era
la que más dinero perdía. La actividad no es una métrica.

## Cómo se revierte

`research/pa/despliegue.json` → `EXPERIMENTAL`. No se recomienda sin una hipótesis nueva que explique
por qué debería funcionar, y una medición que la respalde.
