# ADR-0018 · PA se apaga: la entrada llega tarde por construcción

**Estado:** aceptada (12-dic-2026) · **Grado:** A

## Contexto

PA se apagó el 9-dic ([ADR-0006](0006-pa-apagada.md)) y el usuario la reactivó ese mismo día pidiendo
*«todo en ambiente real nada en sombra»*, sin el patrón EP ([ADR-0011](0011-pa-reactivada-sin-ep.md)).
Desde entonces ha seguido operando BTCUSD con RR, BL e IB.

El 12-dic el usuario señaló la última perdedora de Bitcoin: *«abrió tarde, identificar el motivo y
corregir»*. Tenía razón, y esta vez el mecanismo se pudo nombrar con precisión, que es lo que faltaba
en diciembre 9: entonces se supo *que* perdía; ahora se sabe *por qué llega tarde*.

## Decisión

**PA pasa a `CORTADA`** en `research/pa/despliegue.json`. Opera solo DON.

Las posiciones PA ya abiertas se mantienen: `gestionar_pa` se llama mientras haya `pa_abiertas` en el
estado, sin mirar el despliegue, así que conservan su break-even a 1 R y su salida por tiempo a 8 h.

**No se despliega el tope de tardanza** que se midió. Razón en «evidencia».

## Evidencia

El caso, BTCUSD #645952440, −82,26 USD:

```
09:20  la vela M5 barre el máximo y marca 47.766,15   ← el extremo de la señal
09:30  cierra la M15 de señal en 47.605,65
09:35  confirma la M5 y ENTRA en 47.566,65            ← 199,50 puntos más abajo (1,38 ATR)
```

**El stop se ancla al extremo barrido; la entrada no.** El stop quedó en 47.838,55 (extremo + 0,5 ATR)
mientras la entrada flotaba hacia abajo esperando la confirmación M5. R pasó de los 72,40 puntos que
serían entrando en el extremo a **271,90: 3,75 veces más**.

Eso importa porque **el recorrido posterior a una barrida mide lo que mide en precio, no en R**.
Inflar R encoge el múltiplo alcanzable en la misma proporción:

| entrada | R (puntos) | recorrido | en R | |
|---|---|---|---|---|
| en el extremo | 72,40 | 344,70 | **+4,76** | objetivo cumplido |
| 0,50 ATR tarde | 144,80 | 272,30 | **+1,88** | objetivo cumplido |
| cierre de la M15 | 232,90 | 184,20 | +0,79 | no llega |
| **la real (1,38 ATR)** | **271,90** | **145,20** | **+0,53** | **no llega** |

El mismo movimiento del mercado. El stop se tocó a las 11:10 por **1,30 puntos**.

No fue mala suerte. Sobre **1.376 entradas confirmadas** en un año de M5, la tardanza es la norma:
mediana **1,19 ATR**, p90 **2,12**. Y solo el primer tramo deja de perder:

| tardanza | n | aciertos | R medio |
|---|---|---|---|
| **hasta 0,50 ATR** | 135 | **36,3 %** | **+0,022** |
| 0,50–0,75 | 164 | 25,0 % | −0,207 |
| 0,75–1,00 | 217 | 27,6 % | −0,219 |
| 1,00–1,50 | 428 | 29,4 % | −0,120 |
| más de 1,50 | 432 | 28,9 % | −0,131 |

**Por qué no se despliega el tope.** Poner el corte en 0,50 ATR pasa de −186,4 R a −64,5 R en el año
—ahorra 121,9 R— y deja PA en **PF 0,61 y t −3,15**: sigue perdiendo. Además el umbral se eligió
*después* de mirar la tabla, sobre un instrumento y un año, lo que por las reglas de este proyecto es
**grado C**, y nada se despliega por debajo de B. Arreglar el defecto no crea una ventaja que no está.

El registro real lo confirma: 60 días, **25 operaciones cerradas, 40 % de aciertos, −255,03 USD** —
más pérdida que el consenso con menos de la mitad de operaciones. Y el backtest largo seguía donde
estaba: 5.221 operaciones, PF 0,67, **t −12,53**.

Reproducible: `research/pa/tardanza.py`.

## Lo que cuesta

PA era la única familia que operaba en el intradía de BTCUSD, ~5 operaciones al día. Con esto y con el
consenso apagado ([ADR-0017](0017-consenso-apagado.md)), **la Mesa queda solo con DON**: ~97
operaciones al año entre los cuatro instrumentos, una cada 3,8 días. Días enteros sin abrir son lo
normal.

**La trampa a vigilar:** encontrar el mecanismo de un fallo es muy convincente, y aquí el mecanismo es
real y está medido. Pero explicar por qué pierde una estrategia no la convierte en rentable. Es la
segunda vez en dos días que un defecto de entrada se identifica, se mide y resulta insuficiente —la
primera fue la ruptura en contra del consenso, +27,4 R sobre −2.230,4 R.

## Cómo se revierte

`estado: "EXPERIMENTAL"` en `research/pa/despliegue.json`. Antes, lo que nunca tuvo: una hipótesis
nueva que explique por qué debería funcionar, y una medición que la respalde con percentil ≥95 contra
el azar. El tope de tardanza está medido y disponible en `research/pa/tardanza.py` si algún día se
quiere subir a grado B con más instrumentos y más historia.
