# El agente que recoge: medido y descartado

10-dic-2026. Idea del usuario, con sus palabras: *«un agente que esté observando; si ve que va ganando
espera, si ve que gana pero comienza a retroceder, recoge»*.

Nació de una observación correcta: las operaciones llegan a positivo y lo devuelven. El mejor momento
medio de una operación es **+0,56 R** y el sistema solo captura **+0,051 R**. Se devuelve el 91 %.

## La regla

Se arma cuando la ganancia alcanza `mínimo` R; a partir de ahí sigue al máximo y cierra si devuelve
`devolución` de lo ganado. No es break-even —que solo protege el cero— ni objetivo fijo —que no se
adapta—: **recoge en proporción a lo que el mercado dio**.

## Lo que decían las 42 operaciones reales

| regla | R medio | ganan | total |
|---|---|---|---|
| sin recoger | +0,031 | 60 % | +1,29 R |
| desde +0,3 R, recoge al −50 % | **+0,114** | 76 % | **+4,77 R** |

Multiplicaba por 3,7, y subía acierto **y** total a la vez, cosa que ninguna otra regla logró.

## Lo que dicen 10 años y cuatro instrumentos

Diferencia frente a no hacer nada:

| vigila desde / recoge al | GOLD | US100Cash | BTCUSD | ETHUSD |
|---|---|---|---|---|
| **+0,2 R / −25 %** | **+66,7** | −92,0 | −118,1 | −407,6 |
| +0,3 R / −25 % | **+24,5** | −153,1 | −123,9 | −410,7 |
| +0,5 R / −25 % | −54,6 | −176,2 | −131,2 | −399,6 |
| +0,8 R / −25 % | −79,3 | −167,4 | −167,5 | −283,8 |
| +0,2 R / −40 % | −130,8 | −264,7 | −295,4 | −599,9 |
| +0,3 R / −40 % | −182,2 | −329,1 | −303,8 | −605,9 |
| +0,5 R / −40 % | −245,2 | −337,9 | −302,2 | −584,0 |
| +0,8 R / −40 % | −238,3 | −283,8 | −306,5 | −426,0 |
| +0,2 R / −50 % | −262,8 | −377,5 | −412,0 | −723,0 |
| +0,3 R / −50 % | −314,7 | −432,3 | −422,4 | −733,0 |
| +0,5 R / −50 % | −362,1 | −417,9 | −403,7 | −694,5 |
| +0,8 R / −50 % | −293,4 | −314,7 | −365,5 | −492,8 |

**No valida, por los tres criterios:**

1. **No mejora en los cuatro.** Solo en Oro, y solo con recogida al 25 %. En los otros tres empeora en
   las doce combinaciones.
2. **No es meseta.** En Oro, +0,2/−25 % da +66,7 R y +0,2/−40 % da −130,8: un parámetro voltea 197 R.
3. **El patrón contrario sí es consistente**: cuanto más tarde se recoge, peor, en los cuatro.

## Por qué el acierto sube y el dinero baja

El acierto pasa del 33 % al **72-78 %** en los cuatro. La intuición de «así se gana más veces» es
**correcta**. Y aun así el total empeora, porque se recogen muchas ganancias pequeñas mientras las
perdedoras siguen costando 1 R entera.

Es la tercera vez que aparece el mismo mecanismo: el cierre parcial en DON
([ADR-0005](../../docs/adr/0005-no-se-protege-la-ganancia.md)), el break-even en el consenso
([ADR-0014](../../docs/adr/0014-gestor-del-consenso.md)) y ahora esto.

## Por qué sí le funciona al usuario

Sus 42 operaciones daban +4,77 R. La diferencia es que **él no aplica una regla mecánica**: mira el
mercado, el contexto y la hora, y decide. Eso es criterio, y el criterio no se copia a una constante.

## El hallazgo que vino de rebote

El usuario preguntó por qué se medían dos instrumentos si el consenso opera cuatro. Al añadir los que
faltaban aparecieron dos cosas:

- **ETHUSD no se había medido nunca**: no tenía fichero de velas H1 ni especificaciones. Se descargan
  10,1 años.
- **Su línea base es PF 0,29 · −1.754,5 R · −0,883 R por operación**, frente a 0,90 en Oro y 0,82 en
  Bitcoin. Es, con diferencia, donde más dinero pierde el consenso.

Ese hallazgo vale más que el agente que lo destapó.
