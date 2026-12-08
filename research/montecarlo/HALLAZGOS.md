# Confirmación de DON — Monte Carlo, walk-forward y robustez

8-dic-2026. Datos: BRAIN `quant_lab/market.db`. Costes: spread real del bróker descontado en cada
operación. Todo lo de aquí es reproducible con los scripts de esta carpeta.

## Por qué hacía falta

DON nació como EXPERIMENTAL porque tenía la prueba contra el azar superada pero le faltaban tres cosas:
walk-forward, deslizamiento y una medida honesta del riesgo. «PF 1,80» no dice cuánto se puede llegar a
perder, y una ventaja medida sobre toda la historia puede venir entera de una época que ya pasó.

## 1. La ventaja sigue viva — walk-forward por épocas de 3 años

| época | BTCUSD | GOLD | US100Cash | ETHUSD | CARTERA |
|---|---|---|---|---|---|
| 2011-2013 | · | +0,91R/11 | +0,51R/6 | · | **+1,10R** n19 |
| 2014-2016 | +6,57R/6 | +0,11R/72 | −0,17R/24 | · | **+0,41R** n103 |
| 2017-2019 | +1,27R/86 | +0,64R/84 | +0,53R/115 | +1,09R/93 | **+0,86R** n378 |
| 2020-2022 | +0,45R/90 | +0,16R/85 | +0,47R/104 | +0,40R/108 | **+0,38R** n387 |
| 2023-2025 | +0,54R/111 | +0,72R/115 | +0,56R/110 | +0,63R/105 | **+0,61R** n441 |
| 2026 | −0,16R/30 | +1,13R/18 | +0,78R/23 | +0,83R/21 | **+0,55R** n92 |

**6 de 6 épocas positivas**, incluida la actual. No hay deterioro. Es el resultado que más peso tiene de
todo el estudio: una estrategia que solo funcionaba «antes» se delata aquí, y DON no lo hace.

## 2. Cuánto se puede perder — Monte Carlo

Dos remuestreos: el simple (iid) supone operaciones independientes; el **de bloques de 10** conserva el
agrupamiento de las rachas, que es lo que de verdad se sufre. Manda el de bloques.

| | caída observada | bloques p50 | p95 | **p99** |
|---|---|---|---|---|
| BTCUSD | 35,8 R | 28,8 | 50,5 | 62,6 |
| GOLD | 36,4 R | 25,9 | 44,3 | 55,0 |
| US100Cash | 18,7 R | 20,6 | 34,8 | 43,6 |
| ETHUSD | 17,9 R | 19,7 | 32,6 | 39,7 |
| **CARTERA** | **39,7 R** | 35,3 | 55,5 | **66,9** |

La diversificación es real: las caídas individuales suman 108,8 R y la cartera solo sufre 39,7 R.

**En dinero, con riesgo 0,10 % por operación:**

- caída típica 33,7 R = **3,4 %** de la cuenta
- mal año (p95) 55,5 R = **5,6 %**
- muy mal año (p99) 66,9 R = **6,7 %**
- ganancia esperada: +0,607 R × 131 ops/año = **+7,9 % anual**

La probabilidad de que la cartera termine la historia en pérdida, en 10.000 remuestreos: **0,0 %**.

## 3. Deslizamiento — insensible

| | +0 % ATR | +5 % | +10 % | +20 % |
|---|---|---|---|---|
| BTCUSD | +0,776R | +0,742 | +0,709 | +0,642 |
| GOLD | +0,525R | +0,492 | +0,459 | +0,392 |
| US100Cash | +0,493R | +0,460 | +0,426 | +0,360 |
| ETHUSD | +0,694R | +0,660 | +0,627 | +0,560 |

El bróker desliza por debajo del 5 % del ATR. Aun con 4× eso, los cuatro siguen claramente positivos.
Es la consecuencia de operar con un stop de 1,5 ATR: el coste de entrada es pequeño frente al riesgo.

## 4. Parámetros — meseta, no pico

R medio de la cartera, 25 combinaciones:

| donchian | trail 3 | trail 4 | trail 6 | trail 8 | trail 10 |
|---|---|---|---|---|---|
| 100 | +0,230 | +0,347 | +0,516 | +0,587 | +0,607 |
| 150 | +0,243 | +0,359 | +0,568 | +0,645 | +0,670 |
| **200** | +0,273 | +0,410 | **+0,612** | +0,649 | +0,732 |
| 250 | +0,269 | +0,404 | +0,614 | +0,675 | +0,755 |
| 300 | +0,254 | +0,399 | +0,600 | +0,654 | +0,742 |

Las 25 son positivas. 200/6 no es un pico afortunado: está en medio de una meseta. Un sobreajuste se vería
como una celda buena rodeada de celdas malas, y aquí no pasa.

## 5. La temporalidad: la ventaja crece cuanto más lenta

Misma regla exacta, distinto marco:

| | ops | PF | R medio | caída cartera | t |
|---|---|---|---|---|---|
| **H4** | 436 | **2,32** | **+0,904** | **19,2 R** | +5,61 |
| H1 (la desplegada) | 1301 | 1,75 | +0,607 | 39,7 R | +5,98 |
| M30 | 1375 | 1,36 | +0,291 | 35,1 R | +3,33 |

Monótono: más lento, mejor. Coherente con la teoría — menos ruido y menos coste relativo al movimiento.

**Pero H4 no sirve como segunda familia:** el 86-91 % de sus señales caen dentro de una posición H1 ya
abierta. No es diversificación, es la misma operación vista más despacio. Añadirla doblaría la apuesta
sobre el mismo movimiento en vez de repartirla.

## Lo que esto cambia

DON deja de ser una apuesta razonable y pasa a ser una estrategia medida: se sabe cuánto gana, cuánto se
puede perder, que la ventaja sigue viva este año y que no depende de haber acertado los parámetros.

## 6. El trailing ancho era un espejismo

La superficie del punto 4 sugería que trail 10 (+0,732 R) batía a trail 6 (+0,612 R). Un 20 % más, gratis.
No lo es. Al repetir la prueba contra 400 carteras aleatorias **con el mismo trailing**:

| | trail 6 | trail 8 | trail 10 | trail 14 |
|---|---|---|---|---|
| R medio DON | +0,350 sobre azar | +0,342 | +0,386 | +0,396 |
| caída media | **27,2 R** | 27,7 | 29,9 | 31,7 |

El R bruto sube, pero **el azar sube igual** (BTCUSD: el azar pasa de +0,386 a +0,564). La ventaja neta es
plana, y por instrumento es incoherente —ETHUSD mejora mucho, US100Cash empeora, GOLD no se mueve—, que
es la firma del ruido. Lo único consistente es que la caída crece un 16 %.

Un trailing más ancho mantiene la posición abierta más tiempo, y en activos que suben eso captura deriva
de mercado. Parece habilidad y es exposición. **Trail se queda en 6.**

Esto es exactamente el error que se cometió el 6-dic aflojando el filtro de persecución de 2,5 a 3,0 sin
pasarlo por el azar: costó 118,48 USD en dos operaciones.

## 7. El lado corto no existe

La imagen especular exacta de DON (ruptura del mínimo de 200 velas bajo la EMA200, solo ventas):

| | n | PF | R medio | caída | t | vs azar |
|---|---|---|---|---|---|---|
| BTCUSD | 241 | 1,15 | +0,137R | 27,0R | +0,63 | 96 % |
| GOLD | 297 | 1,14 | +0,112R | 55,3R | +0,64 | 71 % |
| US100Cash | 224 | 0,79 | −0,163R | 44,7R | −1,27 | 57 % |
| ETHUSD | 237 | 1,26 | +0,227R | 22,4R | +1,09 | 98 % |
| **CARTERA** | **999** | 1,10 | +0,084R | **74,0R** | **+0,90** | — |

t +0,90 sobre 999 operaciones no es ventaja. Y la caída de cartera (74,0 R) casi dobla la de las compras
(39,7 R) por una séptima parte del rendimiento. **El sistema no debe vender en corto.** Línea cerrada.

## 8. Las hipótesis minadas de BRAIN no sirven

`research.db` tiene 162 hipótesis y 264 experimentos, con 150 marcados `DISCOVERY`. Pero la tabla
`discoveries` está **vacía**: nada llegó a confirmarse nunca. Y de los 47.022 escaneos, los mejores que
pasan el control de falsos positivos con n≥100 tienen **todos rendimiento neto negativo** (−1,29 a −1,65);
solo baten a una referencia peor (−2,81). Son reglas M1 a 3 velas con 0,2 % de acierto: el coste se lo come
todo. Que el 31,7 % de 47.022 escaneos pase q<0,10 es en sí una alarma — un control bien hecho sobre ruido
no deja 14.905 supervivientes.

**Lo aprovechable de BRAIN son los datos (3,4 M de velas, hasta 25 años), no sus conclusiones.**
