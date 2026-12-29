# Lo que dice BRAIN, leído de verdad

**15-dic-2026.** El usuario preguntó: *«tienes un cerebro, ¿lo estás usando?»*. La respuesta honesta
era **no**: se usaba `quant_lab/market.db` solo como fuente de velas. BRAIN tiene mucho más, y lo que
dice importa — porque llega a las mismas conclusiones que esta Mesa **por un camino independiente**.

## Qué hay dentro

| base | contenido |
|---|---|
| `quant_lab/research.db` | **47.022 escaneos** de patrones · 162 hipótesis · 264 experimentos |
| `brain.db` | **666 autopsias de pérdidas** · 405 patrones · 38.648 decisiones de un agente de cierre · 97.698 resultados de vetos |

## 1 · Los 47.022 escaneos: la frecuencia mata

El cerebro ya calculó su propio control de falsos positivos (`q`, Benjamini-Hochberg). Filtrando por
resultado neto positivo, q ≤ 0,10, al menos 300 casos y que bata su propia línea base, quedan **168**.

**Y se reparten así por marco temporal:**

| marco | escaneos | positivos | **supervivientes** | tasa |
|---|---|---|---|---|
| M1 | 8.087 | 180 (2,2 %) | 10 | **0,12 %** |
| M3 | 5.689 | 137 (2,4 %) | 2 | 0,04 % |
| M5 | 11.025 | 816 (7,4 %) | 19 | 0,17 % |
| M15 | 8.125 | 467 (5,7 %) | 4 | 0,05 % |
| M30 | 4.674 | 446 (9,5 %) | 39 | 0,83 % |
| **H1** | 4.820 | 380 (7,9 %) | **49** | **1,02 %** |
| **H4** | 4.602 | 935 (**20,3 %**) | **45** | **0,98 %** |

**En M1, el 97,8 % de los patrones pierde dinero. En H4, gana el 20,3 %.** Un orden de magnitud de
diferencia, y la causa es el spread: cuanto más rápido se opera, más veces se paga.

Esto es exactamente lo que midió [ADR-0010](../docs/adr/0010-frecuencia-diaria-no-alcanzable.md) por
su cuenta —«a ritmo diario el spread se come el 33-81 % del riesgo»—, confirmado ahora con 47.022
pruebas que no sabían nada de esta Mesa.

## 2 · Y el mejor hallazgo del cerebro es, literalmente, DON

Los cinco mejores de los 168:

| instrumento | marco | condición | n | neto | base | q |
|---|---|---|---|---|---|---|
| **BTCUSD** | **H1** | **`breakout_up_50`** | 352 | **+0,7337** | −0,5476 | 0,0284 |
| BTCUSD | H1 | `ema50_slope=hi & regime=IMPULSE` | 404 | +0,6627 | −0,5476 | 0,0205 |
| NAS100 | M30 | `ret_atr_5=lo & BTCUSD_corr100=hi` | 321 | +0,6233 | −0,3878 | 0,0835 |
| BTCUSD | H1 | `pos_in_range50=hi & regime=TRENDING` | 458 | +0,6141 | −0,5476 | 0,0121 |
| BTCUSD | H1 | `momentum_up_strong` | 356 | +0,5635 | −0,5476 | 0,0213 |

**`breakout_up_50` es DON.** Ruptura al alza de 50 velas, en Bitcoin, en H1, solo compras. El cerebro
rastreó 47.022 patrones y el mejor que encontró es la estrategia que la Mesa ya opera.

Los otros cuatro son lo mismo con otro nombre: pendiente de la EMA50 con régimen de impulso, posición
alta en el rango con régimen de tendencia, momento fuerte al alza. **Los cinco son seguimiento de
tendencia con filtro de régimen** — que es DON y DIA.

Y el reparto por instrumento de los 168 supervivientes: **BTCUSD 95, NAS100 47, XAUUSD 26.** Ninguno
en divisas, coherente con el estudio de universo que probó 105 candidatos y cerró la lista.

## 3 · La trampa de la línea base, otra vez

Los escaneos que *más* baten a su línea base son todos de M1 en BTCUSD... **y pierden dinero igual**:

```
neto -1,2264  ·  base -2,8350  ·  «ventaja» +1,6086
```

Batir una línea base de −2,84 quedándose en −1,23 no es ganar: es perder menos. Es exactamente la
trampa de LTCUSD que este proyecto ya tiene anotada (percentil 98 con R medio −1,195). Filtrar solo
por «bate a la base» habría sacado quince estrategias ruinosas como si fueran hallazgos.

## 4 · El agente de cierre que ya existe

`apex_closers_decisions` tiene **38.648 decisiones** con una política explícita por instrumento:

```
XAUUSD: steps [(0,4 R → cerrar 5 %), (0,5 R → cerrar 25 %)] · trail (1,2 R, 0,4)
```

Es decir: **el cerebro ya implementó el gestor de cierre que se lleva una semana pidiendo**, y
protege desde +0,4 R. El reparto de sus decisiones: **37.439 HOLD contra 918 PROTECT**.

La razón se ve en sus propios registros: *«Tesis vigente profit −22,81 R −0,93 max 0,09R (protege
desde 0,4R)»*. La operación nunca llegó a +0,4 R, así que no hubo nada que proteger y acabó en el
stop. El 97 % de sus decisiones son «mantener» **por el mismo motivo que aquí**: el umbral casi nunca
se alcanza.

## 5 · Lo que sí aporta y hay que medir

`learning_patterns` tiene setups con nombre y resultado real:

| setup | n | acierto | USD | R |
|---|---|---|---|---|
| **LIQUIDITY_SWEEP_BULLISH** (régimen TRENDING) | 38 | **71 %** | +245,65 | +2,80 |
| **LIQUIDITY_SWEEP_BEARISH** (régimen TRENDING) | 16 | **75 %** | +172,01 | +2,11 |
| TREND_BEARISH | 49 | 78 % | −48,15 | +2,01 |
| ESTEROIDE | 21 | 62 % | −533,23 | −1,24 |
| TREND_BULLISH | 33 | 58 % | −143,27 | −1,89 |

La barrida de liquidez **en régimen de tendencia** acierta el 71-75 % y gana dinero. Y aquí está lo
interesante: ese es el patrón **BL de la familia PA**, que esta Mesa midió en PF 0,71 sobre 5.221
operaciones y apagó. **PA lo disparaba sin filtro de régimen.**

Es la misma estructura que arregló el Oro esta semana: la idea era buena y le faltaba saber *cuándo*.
Son 54 operaciones en vivo, muestra demasiado corta para decidir nada — pero es una hipótesis
concreta y comprobable, y la única del cerebro que esta Mesa no había medido.

### Medida. Y no se sostiene

`research/familias/barrida.py`, 15-dic. La barrida en M15 sobre los cuatro instrumentos, con y sin
filtro de eficiencia, entrando a tiempo (sin el retraso de PA) y con el spread real descontado:

| filtro | BTCUSD | ETHUSD | GOLD | US100Cash |
|---|---|---|---|---|
| sin filtro (como PA) | −2.285,4 R | −3.199,3 R | −925,4 R | −1.085,6 R |
| eficiencia ≥ 0,20 | −564,7 R | −824,9 R | −308,2 R | −415,1 R |
| eficiencia ≥ 0,30 | −234,4 R | −313,8 R | −102,2 R | −215,1 R |
| eficiencia ≥ 0,40 | −36,0 R | −95,5 R | **+2,6 R** | −103,5 R |
| eficiencia ≥ 0,50 | −1,8 R | −18,4 R | −10,1 R | −14,0 R |

**El filtro reduce el daño y no lo convierte en ventaja.** De 20 combinaciones, una sola acaba en
positivo: Oro con eficiencia ≥ 0,40, +2,6 R sobre 329 operaciones y t +0,12. Eso es cero.

Y el dato que lo cierra: **el acierto es del 38,4 %**, no del 71-75 %. Con filtro o sin él, la media
no se mueve del 38,4 %.

### Por qué el cerebro vio un 71 %

Por el tamaño de la muestra. Eran **54 operaciones**. Aquí hay **25.155** sobre cuatro instrumentos
y hasta 4,2 años. Y el cerebro no probó un setup: tiene **405 patrones** registrados. Con 405
candidatos, que alguno enseñe un 71 % en 54 operaciones es lo esperable por azar, no un hallazgo.

Es el mismo error que este proyecto tiene anotado tres veces, visto ahora desde fuera: **mirar el
resultado de una muestra corta elegida después de mirar los datos**.

Queda la salvedad honesta: la reconstrucción de aquí puede no ser idéntica a la del cerebro, que
añadía umbrales de puntuación y condiciones de sesión. Pero la diferencia entre 38,4 % y 71 % no es
un matiz de implementación.

## Conclusión

El cerebro no contradice nada de lo que esta Mesa ha medido. **Lo confirma desde fuera**, con 47.022
pruebas independientes:

- la ventaja está en los marcos lentos, y la frecuencia la destruye
- el mejor patrón de los 47.022 es una ruptura de 50 velas en H1 — o sea, DON
- su propio agente de cierre mantiene el 97 % de las veces, por el mismo motivo que aquí
- batir la línea base no es ganar dinero

Y su única pista nueva —la barrida de liquidez con filtro de régimen— **se midió y no se sostiene**:
38,4 % de acierto sobre 25.155 operaciones frente al 71 % que mostraban sus 54. El filtro reduce el
daño y no crea ventaja.

**Con esto no queda ninguna pista sin medir, ni aquí ni en el cerebro.**
