# ADR-0005 · No se protege la ganancia

**Estado:** aceptada (8-dic-2026) · **Grado:** A

## Contexto

Observación repetida del usuario: «abrimos operaciones que llegan a positivo y cerramos en negativo».
Es cierta y no es trivial: el mejor momento medio de una operación perdedora es **+1,08 R**, y el 40 %
de ellas alcanza +1,00 R.

## Decisión

**No se mueve el stop a la entrada ni se cierra parcialmente.** El trailing de 6 ATR se queda como está.

## Evidencia

Las 14 variantes probadas sobre 1.438 operaciones **pierden dinero**:

| stop a entrada en | vs actual | | cerrar 50 % en | vs actual |
|---|---|---|---|---|
| +0,5 R | **−1.855,9 R** | | +1,0 R | −452,8 R |
| +1,0 R | −906,9 R | | +1,5 R | −414,6 R |
| +1,5 R | −428,2 R | | +2,0 R | −383,9 R |
| +2,0 R | −238,4 R | | +3,0 R | −318,9 R |
| +3,0 R | −74,1 R | | | |

**La razón:** la ganadora media vale **+4,98 R** y la perdedora cuesta −1 R. El **100 %** de las
ganadoras pasa por +1 R camino de ahí. En el instante en que una operación marca +1 R es
**indistinguible** de una perdedora que va a devolverlo. Proteger ahí salva 413 perdedoras de −1 R y
mata 408 ganadoras de +4,98 R.

El daño **decrece de forma monótona** al alejar el umbral: el límite de la serie es no hacerlo.

Reproducible: `research/montecarlo/devolver.py`.

## Lo que cuesta

Seguir viendo operaciones que llegan a +1 R y acaban en −1 R. Es psicológicamente caro y no tiene
arreglo: es la aritmética de una estrategia que acierta el 28 % y vive de la cola.

**La trampa a vigilar:** cerrar media posición en +1,5 R sube el acierto del 28 % al **45,5 %** y gana
415 R menos. Cualquier propuesta que «mejore el acierto» merece desconfianza inmediata.

## Cómo se revierte

Añadir `be_r` o `parcial_r` a `ParamsDON` y usarlos en `gestionar_don`. Antes, remedir.
