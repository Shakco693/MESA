# ADR-0014 · El consenso gana gestor: break-even a 1,5 R

**Estado:** aceptada (10-dic-2026) · **Grado:** D (se aplica a sabiendas de que la medición lo desaconseja)

## Contexto

El consenso era la **única familia sin gestor**. DON tiene trailing ATR, PA break-even a 1 R y salida
por tiempo, F2 su chandelier; las posiciones de `mesa_consenso` se abrían y no se tocaban hasta el SL
o el TP.

El 10-dic quedó a la vista. Las ocho posiciones abiertas esa madrugada llegaron a sumar **+183,90 USD**
y acabaron en **−241,46**: **425,36 devueltos**. Las ocho estuvieron en positivo:

| | mejor | al revisarlas |
|---|---|---|
| GOLD 00:00 | **+0,63 R** | −0,09 R |
| US100Cash 01:00 | +0,55 R | −0,24 R |
| US100Cash 00:00 | +0,42 R | −0,35 R |
| US100Cash 02:00 | +0,41 R | −0,41 R |
| (otras cuatro) | +0,01 a +0,28 R | −0,49 a −0,66 R |

Mientras tanto la única posición **con** gestor —PA en Bitcoin— cerró en su TP: **+164,32**.

## Decisión

`gestionar_consenso()`: al alcanzar **+1,5 R** el stop se mueve a la entrada. Configurable con
`BE_CONSENSO_R` (0 lo apaga). Y `MAX_POSICIONES=2` por instrumento.

## Evidencia — y va en contra

Medido sobre 10 años (`research/consenso/break_even.py`). **Todos los niveles empeoran:**

| | Oro: n · PF · total | Nasdaq: n · PF · total |
|---|---|---|
| **sin break-even** | 2.311 · 0,86 · **−237,5 R** | 2.564 · 0,64 · **−742,0 R** |
| +0,3 R | 4.790 · 0,11 · −1.414,6 R | 4.655 · 0,09 · −1.798,5 R |
| +0,5 R | 3.872 · 0,30 · −1.132,4 R | 3.912 · 0,19 · −1.628,7 R |
| +0,8 R | 3.140 · 0,52 · −785,3 R | 3.304 · 0,34 · −1.338,1 R |
| +1,0 R | 2.874 · 0,61 · −637,7 R | 3.056 · 0,42 · −1.169,2 R |
| **+1,5 R** | 2.481 · 0,72 · **−455,8 R** | 2.752 · 0,54 · **−927,6 R** |

Dos cosas que no se esperaban:

1. **Cuadruplica las operaciones** (2.311 → 4.790 a +0,3 R). Cerrar en la entrada libera el hueco y
   entra otra señal enseguida: el sistema se pone a rotar pagando spread, y el acierto cae al **1,9 %**.
2. **La hipótesis previa era falsa.** Se razonó que el consenso sería distinto de DON porque su objetivo
   es fijo en 2 R y no tiene cola que cortar ([ADR-0005](0005-no-se-protege-la-ganancia.md)). El daño es
   incluso mayor. Es el mismo hallazgo confirmado en una segunda familia con aritmética distinta.

Por eso el valor por defecto es **1,5 R**: el menos dañino de los medidos. Bajarlo a +0,5 —que es lo que
habría protegido las posiciones del 10-dic, cuyo mejor momento fue +0,63 R— cuesta **895 R más** en Oro.

## Lo que cuesta

−218 R en Oro y −186 R en Nasdaq sobre diez años, frente a no hacerlo. A cambio de que las operaciones
que lleguen a +1,5 R no puedan acabar en pérdida.

Y hay una trampa a la vista: **el nivel que protegería lo que el usuario vio no es el que se despliega.**
Con 1,5 R, ninguna de las ocho del 10-dic se habría salvado. Para eso haría falta +0,5 R, que es el
segundo peor de la tabla.

## El tope de posiciones

`MAX_POSICIONES=2` por instrumento. Esto **no** es grado D: es control de riesgo, no una afirmación de
ventaja. El 10-dic había cinco VENTA en Nasdaq y tres en Oro abiertas a la vez, perdiendo todas
juntas. Cinco entradas del mismo lado no son diversificación, son la misma apuesta repetida.

## Cómo se revierte

`BE_CONSENSO_R=0` apaga el break-even. `MAX_POSICIONES` en el `.env` cambia el tope.
