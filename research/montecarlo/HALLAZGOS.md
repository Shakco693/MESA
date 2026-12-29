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

## 9. Ampliar el universo: 14 instrumentos probados, ninguno entra

La diversificación está medida (108,8 R de caídas individuales → 39,7 R de cartera), así que el camino
obvio era aplicar la MISMA regla ya validada a más mercados: no hace falta descubrir nada y no hay riesgo
de sobreajuste. Se bajó la historia del bróker —15 a 24 años— de 14 candidatos.

*Nota técnica: el terminal rechaza peticiones de más de ~20.000 velas con «Invalid params» y devuelve cero,
no un error. El primer intento concluyó por eso que no había historia. Hay que paginar hacia atrás.*

| | años | n | PF | R medio | caída | t | vs azar |
|---|---|---|---|---|---|---|---|
| JP225Cash | 15,2 | 325 | 1,50 | **+0,389R** | 25,5R | **+2,27** | 95 % |
| GER40Cash | 15,4 | 329 | 1,47 | +0,343R | 41,7R | +2,04 | 92 % |
| SILVER | 24,2 | 380 | 1,30 | +0,283R | 58,8R | +1,50 | 99 % |
| US500Cash | 15,3 | 403 | 1,25 | +0,191R | 26,8R | +1,40 | 72 % |
| US30Cash | 15,3 | 399 | 1,26 | +0,198R | 30,6R | +1,38 | 54 % |
| XRPUSD | 10,0 | 258 | 1,10 | +0,103R | 67,8R | +0,43 | 94 % |
| OILCash | 16,3 | 347 | 1,12 | +0,093R | 60,7R | +0,65 | 61 % |
| FRA40Cash | 15,4 | 232 | 1,09 | +0,070R | 24,8R | +0,40 | 43 % |
| EU50Cash | 16,0 | 263 | 1,04 | +0,032R | 31,5R | +0,20 | 65 % |
| BCHUSD | 9,3 | 243 | 0,99 | −0,006R | 62,5R | −0,03 | **100 %** |
| BRENTCash | 9,3 | 280 | 0,95 | −0,044R | 68,7R | −0,31 | 23 % |
| UK100Cash | 15,3 | 342 | 0,81 | −0,163R | 92,0R | −1,40 | 33 % |
| AUS200Cash | 12,5 | 349 | 0,66 | −0,314R | 137,0R | −2,83 | 13 % |
| LTCUSD | 10,1 | 340 | 0,33 | **−1,195R** | **422,1R** | **−6,22** | **98 %** |

### La lección: batir al azar no es ganar dinero

Mírense las dos últimas columnas de LTCUSD: **percentil 98 contra el azar y −1,195 R por operación.**
Y BCHUSD: percentil 100 con R medio −0,006.

No es una contradicción. La prueba del percentil pregunta «¿bate a entradas al azar *en este mismo
activo*?», y en un activo que cae sin parar las compras al azar pierden todavía más (−1,913 R en LTCUSD).
Batir una referencia peor no es tener ventaja.

**Es exactamente el error de `research.db` de BRAIN** (punto 8), reproducido aquí dentro del propio marco.
La prueba contra el azar es necesaria pero NO suficiente: hay que exigir además R medio > 0 y t ≥ 2.

### Y el único que pasa el filtro absoluto no sobrevive al control de falsos positivos

Benjamini-Hochberg sobre las 14 pruebas, q = 0,10: JP225Cash (p ≈ 0,05, rango 4) necesitaría p ≤ 0,029.
**No pasa.** Con 14 pruebas al 5 % se esperan 0,7 falsos positivos por puro azar, y un candidato justo en
el límite es indistinguible de eso.

Además, aunque se ignorara la estadística, añadirlo **diluía** la cartera:

| | ops/año | PF | R medio | caída |
|---|---|---|---|---|
| los 4 actuales | 131 | 1,75 | **+0,607** | 39,7 R |
| los 4 + JP225 | 161 | 1,70 | +0,559 | 39,9 R |

Más operaciones, peor calidad, misma caída. Dos razones independientes para decir que no.

**Conclusión: BTCUSD, GOLD, US100Cash y ETHUSD son los cuatro correctos.** No por suerte: son los que
tienen tendencias largas y limpias que una ruptura de 200 velas puede capturar. Los índices europeos y
australianos pasan demasiado tiempo en rango, y las criptos pequeñas caen con demasiada violencia.

## 10. Qué está pasando en vivo (8-dic-2026, 10:30)

### La Mesa es el 5 % de lo que ocurre en la cuenta

| sistema | ops (30 días) | resultado |
|---|---|---|
| **Mesa** (magic 7700000) | **15** | **−110,41** |
| todo lo demás | **5.180** | **−41.958,85** |

*Aviso sobre el magic 777001:* no es de la Mesa. Lo usa QuantBrain/Miniverso (`QB AUTO XAUUSD SELL`,
`QB BRAIN XAUUSD SELL`, `QB close`): 94 de 137 órdenes con ese magic en 30 días. El código de la Mesa
filtra correctamente por `s.magic == 7700000`, así que su contabilidad interna no está contaminada —
pero cualquier informe que agrupe por «magic de la Mesa» incluyendo 777001 está mal.

### Por familia, 30 días

| familia | n | resultado | acierto |
|---|---|---|---|
| PA | 11 | +41,74 | 36 % |
| F2/BTC | 2 | −0,53 | 0 % |
| CONSENSO | 2 | **−151,62** | **0 %** |
| **DON** | **0** | — | — |

### DON no ha abierto nada, y hace bien

| instrumento | cierre | EMA200 | régimen | falta |
|---|---|---|---|---|
| BTCUSD | 46.355 | 50.718 | **bajista** | no compra |
| US100Cash | 26.486 | 26.891 | **bajista** | no compra |
| ETHUSD | 1.410 | 1.512 | **bajista** | no compra |
| GOLD | 3.775 | 3.705 | alcista | 2,77 ATR |

Tres de cuatro mercados en tendencia bajista. DON solo compra: quedarse fuera **es** la estrategia.

**Qué esperar, con números:** DON abre ~97 operaciones al año entre los cuatro, una cada 3,8 días de
media. Pero el 11 % del tiempo los cuatro están bajistas a la vez y entonces no abre nada; ahora mismo
solo uno está alcista (banda del 20,1 % del tiempo). Días o semanas de silencio en este régimen son lo
normal, no un fallo.

### El problema que esto deja a la vista

En el tramo bajista las únicas familias que abren son las que **no** tienen ventaja demostrada: PA, con
ventaja negativa medida sobre 5.221 operaciones de backtest (PF 0,67 · t −12,53), y CONSENSO, que lleva
0 % de acierto. La familia confirmada espera correctamente mientras las no confirmadas operan.

El +41,74 de PA en 11 operaciones no contradice su t −12,53: once operaciones no miden nada. Es
exactamente el tipo de «funciona por ahora» que el protocolo existe para distinguir de una ventaja.

## 11. «Llegan a positivo y cierran en negativo»

Observación del usuario, repetida varias veces. Es cierta, y merece una medida, no una opinión.
Probado sobre las 1.438 operaciones de DON (24 años, costes reales).

### Sí ocurre, y no es trivial

| las perdedoras llegaron a... | cuántas | % de las perdedoras |
|---|---|---|
| +0,00 R | 1.018 | 99 % |
| +0,25 R | 797 | 77 % |
| +0,50 R | 633 | 61 % |
| **+1,00 R** | **413** | **40 %** |
| +1,50 R | 279 | 27 % |
| +2,00 R | 185 | 18 % |

**Mejor momento medio de una perdedora: +1,08 R.** No es «rozó el cero»: llegan a estar bien colocadas.

### Pero protegerlo destruye el sistema

Stop movido a la entrada al alcanzar +X R:

| regla | n | PF | R medio | acierto | caída | t | total | vs actual |
|---|---|---|---|---|---|---|---|---|
| **sin regla** | 1438 | **1,76** | **+0,612R** | 28,4 % | 36,4R | **+6,36** | **+879,7R** | — |
| +0,5 R | 3698 | 0,39 | −0,264R | 3,2 % | 1013,6R | −11,46 | −976,3R | **−1.855,9R** |
| +1,0 R | 2195 | 0,98 | −0,012R | 11,8 % | 124,3R | −0,26 | −27,3R | −906,9R |
| +1,5 R | 1723 | 1,41 | +0,262R | 18,3 % | 53,5R | +3,72 | +451,5R | −428,2R |
| +2,0 R | 1567 | 1,58 | +0,409R | 22,1 % | 44,1R | +4,97 | +641,3R | −238,4R |
| +3,0 R | 1465 | 1,70 | +0,550R | 26,3 % | 44,1R | +5,95 | +805,6R | −74,1R |

Cerrar media posición al alcanzar +X R:

| regla | PF | R medio | acierto | t | total | vs actual |
|---|---|---|---|---|---|---|
| 50 % en +1,0 R | 1,55 | +0,297R | 33,0 % | +5,40 | +426,8R | −452,8R |
| 50 % en +1,5 R | 1,53 | +0,323R | **45,5 %** | +5,55 | +465,1R | −414,6R |
| 50 % en +2,0 R | 1,51 | +0,345R | 40,3 % | +5,60 | +495,8R | −383,9R |
| 50 % en +3,0 R | 1,51 | +0,390R | 33,2 % | +5,77 | +560,8R | −318,9R |

**Las catorce variantes pierden dinero.** La de media posición es la trampa más cruel: sube el acierto
del 28 % al 45,5 % —se siente mucho mejor— y gana 415 R menos.

### Por qué

La ganadora media vale **+4,98 R**; la perdedora media cuesta −1 R. El **100 %** de las ganadoras pasa
por +1 R camino de +4,98 R. En el instante en que una operación marca +1 R es **indistinguible** de una
perdedora que va a devolverlo: se ven exactamente igual. Proteger ahí salva 413 perdedoras de −1 R y
mata 408 ganadoras de +4,98 R.

Esa es la aritmética de una estrategia que acierta el 28 %: no gana acertando, gana dejando correr. Todo
mecanismo de protección cobra su prima en la cola que paga el resto.

El daño además **disminuye de forma monótona** al alejar el umbral (−1.856 → −907 → −428 → −238 → −74 R).
El límite de esa serie es no hacerlo en absoluto — la forma más limpia de cerrar la línea.

### Lo que sí se puede arreglar

La Mesa ya hace una versión de esto: el trailing de DON sigue al máximo a 6 ATR. La diferencia es la
distancia, lo bastante lejos para no ahogar la operación (ver punto 6: ensancharlo tampoco ayuda).

La fuga real es el **deslizamiento**, no la devolución: 35,53 USD sobre un resultado de +41,74 en Bitcoin
los días 7 y 8 de diciembre. Eso no es estadística, es ejecución.

## 12. El deslizamiento sí se puede tapar: distancia mínima del SL

La devolución de ganancias no tiene arreglo (punto 11), pero el deslizamiento sí. Medido en las salidas
por stop reales de la Mesa:

| stop / spread | 74,8× | 54,5× | 16,4× | 16,1× | 15,5× | 8,6× | 8,0× | **5,8×** | **4,3×** |
|---|---|---|---|---|---|---|---|---|---|
| desliza (R) | +0,01 | +0,01 | +0,01 | +0,01 | +0,02 | +0,02 | +0,03 | **+0,12** | **+0,25** |

Monótono y con mecanismo claro: en R duele el doble si el stop mide la mitad, porque **R ES el stop**. Y
un stop ceñido salta en movimientos rápidos, que es cuando el libro se vacía — el deslizamiento medido
fue de 1,07 spreads a 4,3× frente a 0,22 en los amplios.

### La regla aguanta las tres hipótesis de coste

Sobre las 1.438 operaciones de DON, con el deslizamiento modelado como `k × spread / stop`:

| k (spreads deslizados) | sin regla | con mínimo 4× |
|---|---|---|
| 0,5 (optimista) | +770,0 R · caída 55,3 R | +755,4 R · caída **38,0 R** |
| **1,0 (el medido)** | +660,3 R · caída 75,9 R | **+713,3 R · caída 39,5 R** |
| 1,5 (pesimista) | +550,6 R · caída 100,1 R | +671,2 R · caída **41,1 R** |

Con el coste real la regla **no cuesta rendimiento: lo añade**, y además parte la caída por la mitad. Y
cualquier umbral de 3× en adelante da la misma caída, así que el 4 no es un valor delicado.

### Qué se desplegó

`MIN_SL_SPREADS=4` (configurable; 0 lo desactiva). Filtro duro en `risk.puede_operar`, justo detrás del
tope de spread. DON pone el stop a 1,5 ATR —~15 spreads en Bitcoin— y no lo roza nunca; a quien afecta es
a los patrones de stop ceñido, que son los que se estaban comiendo el deslizamiento.

La operación que motivó la regla (8-dic 04:00, stop a 4,3×, deslizó 0,25 R) queda **justo por encima** del
umbral y se seguiría operando. Es deliberado: es un filtro estadístico, no una garantía por operación, y a
4,3× el backtest dice que todavía compensa.

## 13. El tercero que cierra nuestras posiciones

Llevaba días avisando de «ruido de Miniverso en la cuenta» sin concretarlo. Concretado.

### Qué es

`BOT_Cierre_Positivo` — fichero `CLOSED.ex5` en `MQL5/Experts` del terminal XM Global. Su configuración:

```
InpMagicFiltro  = -1      // Magic (-1 = TODOS)   <- también las de la Mesa
InpMinProfitUSD = 10.00   // cierra en cuanto gana 10 USD
InpCerrarAlTick = true    // revisa cada tick
```

El log del terminal lo confirma: `[BCP v2] Detenido Acumulado=2817.72 Cierres=76`.

En 30 días cerró **12 de las 28 posiciones de la Mesa (43 %)**. El 7-dic cerró 10, cinco de ellas de
golpe a las 23:45.

### Por qué es incompatible con DON, no solo molesto

Al 0,10 % de riesgo con balance 84.520, **1 R ≈ 85 USD**. Un techo de 10 USD corta toda ganadora en
**+0,12 R**, mientras las perdedoras siguen costando 1 R entera. Sobre las 1.438 operaciones de 24 años:

| | PF | R medio | total | t | en dinero |
|---|---|---|---|---|---|
| sin el bot | **1,76** | +0,612 | +880 R | +6,36 | **+74.349 USD** |
| con el bot | **0,04** | −0,767 | −1.103 R | −46,95 | **−93.185 USD** |

La ganadora media pasa de **+4,98 R a +0,12 R**. DON gana dejando correr: un techo le quita exactamente
aquello de lo que vive. No rinde menos — no puede funcionar.

### Lo que se hizo, y lo que no se puede hacer

**No hay defensa a nivel de MT5.** Cualquier proceso con acceso al terminal puede cerrar cualquier
posición. La Mesa no puede impedirlo; solo puede darse cuenta y dejar de alimentar la fuga.

Desplegado: `MAX_CIERRES_AJENOS=2`. Si otro sistema cierra dos posiciones nuestras en un día, la Mesa
deja de abrir y avisa por Telegram nombrando el fichero a revisar. Un cierre suelto no cuenta (puede ser
el usuario a mano) y los SL/TP propios nunca cuentan: eso es la estrategia funcionando.

Probado contra el histórico real: el 7-dic habría parado tras el segundo cierre, evitando los ocho
siguientes.

### Lo que queda en manos del usuario

El EA está **detenido y sin adjuntar a ningún gráfico** ahora mismo, y no hay procesos de Miniverso
corriendo: solo la Mesa. Pero el fichero sigue ahí y basta arrastrarlo a un gráfico para que vuelva.

No se ha borrado nada: es un fichero del usuario y puede querer usarlo en otra cuenta. Pero mientras la
Mesa opere en la 345557367, **ese EA no puede estar adjunto**. No es una preferencia: con él activo, la
única estrategia confirmada del proyecto tiene PF 0,04.

## 14. Por qué la Mesa abre pocas operaciones

El usuario observa que se abren pocas operaciones pese a tener seis agentes analizando. Investigado.

### Primero, una corrección: el registro engaña

El CSV de decisiones apunta **una fila por evaluación**, y la Mesa reevalúa la misma señal cada 30 s.
Leer «185 señales, 9 ejecutadas» es un error de lectura: eran 185 filas de **13 señales distintas**.

| día | señales distintas | ejecutadas | % |
|---|---|---|---|
| 6-dic | 4 | 3 | 75 % |
| 7-dic | 22 | 17 | **77 %** |
| 8-dic | 13 | 9 | **69 %** |

**La Mesa ejecuta el 70-77 % de lo que genera.** El cuello de botella no es la ejecución: es que los
agentes producen pocas señales distintas al día.

### Por qué hay pocas señales

- **DON (la única con ventaja): 0 señales.** Tres de los cuatro mercados están bajo su EMA200 y DON solo
  compra. Es el diseño funcionando, no un fallo. Abre ~97 al año entre los cuatro y el 11 % del tiempo
  los cuatro están bajistas a la vez.
- **CONSENSO: cortado por la vigilancia a las 08:53** del 8-dic (10 operaciones, R medio −0,488, t −3,45).
  Los seis agentes siguen analizando y su resultado se descarta. Eso explica el `conf=0` de los logs.
- **PA: 8 señales, todas ventas en Bitcoin, 5 cerradas y 5 perdidas** (−446 USD).

### Pero sí había un fallo real: la ventana de edad

La regla anti-entrada-tardía fecha cada señal por SU VELA, pero la ventana no era proporcional a esa vela:

| familia | nace en | su vela dura | ventana | usable |
|---|---|---|---|---|
| PA | vela M5 | 5 min | 5 min | 100 % ✓ |
| CONSENSO | cierre H1 | 60 min | **5 min** | **8 %** |
| F2 | cierre D1 | 1.440 min | **60 min** | **4 %** |

El propio docstring decía la intención correcta —«CONSENSO: un ciclo de su vela»— y el código ponía 5
minutos fijos. Peor: `config.py` **recortaba** el valor a 5 y 60, así que no se podía corregir desde el
`.env`.

El 8-dic las 177 evaluaciones rechazadas lo fueron **todas por edad y ninguna por movimiento**: media
+0,00 ATR en consenso y +0,04 en F2, contra un tope de persecución de 0,25. Se descartaban señales que
no perseguían nada.

**Corregido:** la ventana es la vida de la vela que creó la señal (M5 → 5 min, H1 → 60, D1 → 1.440). Del
«tarde» protege el filtro de MOVIMIENTO; el reloj solo impide que una señal sobreviva a su vela.

**Pero no es la causa del poco volumen:** esas 177 evaluaciones eran 4 señales distintas, y simuladas
contra el precio real habrían dado **−0,05 R (−3,93 USD)**. Es una corrección de corrección, no de
volumen.

### La única palanca medida para más operaciones CON ventaja

Acortar el canal de DON. Medido sobre 24 años con la prueba contra el azar:

| canal | ops/año | PF | R medio | caída | total | vs azar |
|---|---|---|---|---|---|---|
| 100 | 97 | 1,64 | +0,516 | 51,8R | +999,1R | 94 % ✗ |
| **150** | **81** | 1,70 | +0,568 | 40,9R | **+923,8R** | **96 % ✓** |
| **200 (actual)** | 72 | **1,76** | **+0,612** | **36,4R** | +879,7R | **98 %** |
| 300 | 61 | 1,75 | +0,600 | 24,6R | +735,7R | 95 % ✓ |

Canal 150 da **+13 % de operaciones y +44 R más de total**, y sigue batiendo al azar (96 %). El precio:
la caída sube de 36,4 a 40,9 R y el R medio baja de 0,612 a 0,568. Por debajo de 150 el percentil cae a
94 % o menos y deja de calificar.

Es la única forma medida de subir el número de operaciones sin perder la ventaja. Bajar umbrales del
consenso o soltar PA sube el número y baja el resultado: hoy esas dos familias abrieron 7 y perdieron 7.

## 15. Las sesiones: Nueva York es la PEOR, no la mejor

El usuario pidió que la Mesa operase sobre todo en la sesión de Nueva York. Antes de forzarlo había
que saber si ahí está la ventaja. Medido sobre las 1.525 operaciones de DON, canal desplegado de cada
instrumento, con el índice de BRAIN en UTC:

| sesión | hora SV | n | % | PF | R medio | total |
|---|---|---|---|---|---|---|
| Tarde/noche | 15:00-18:00 | 211 | 14 % | **2,14** | **+0,915R** | +193,2R |
| Londres | 01:00-07:30 | 367 | 24 % | **2,06** | **+0,842R** | **+308,9R** |
| Solape Lon-NY | 07:30-10:30 | 384 | 25 % | 1,52 | +0,416R | +159,6R |
| Asia | 18:00-01:00 | 295 | 19 % | 1,50 | +0,419R | +123,5R |
| **Nueva York** | **10:30-15:00** | 268 | 18 % | 1,57 | +0,452R | **+121,1R** |

Por instrumento, Nueva York es **negativa** en Oro (−0,230R) y el solape lo es en Bitcoin (−0,234R).

### Restringir a Nueva York costaría más de la mitad

| | n | PF | total | caída |
|---|---|---|---|---|
| solo NY + solape | 652 | 1,54 | +280,6 R | 27,6 R |
| el resto del día | 873 | **1,89** | **+625,6 R** | 27,3 R |
| todo el día (actual) | 1525 | 1,74 | **+906,3 R** | 36,4 R |

**No se restringe nada.** Y tampoco se restringe a Londres aunque salga mejor: son 20 celdas
(5 sesiones × 4 instrumentos) miradas a posteriori, y alguna saldría bien por azar. Las cinco sesiones
son positivas en conjunto; trocear invita al sobreajuste.

Nada bloqueaba Nueva York: el horario de la Mesa es 0-23 h y ya opera ahí el 18 % de las veces. Lo que
impedía abrir era el régimen, no la hora.

### Sobre el supuesto desfase de 2 h en el CSV

No existe. El `ts_utc` de `decisiones.csv` coincide con el UTC real al segundo. La confusión vino de
comparar ese sello correcto contra un `deal.time` de MT5 renderizado con `fromtimestamp`, que devuelve
**hora de servidor** (+2 h sobre la máquina). Es la misma trampa que ya obligó a escribir `runner._utc()`
en su día. Cualquier script de diagnóstico que cruce MT5 con los registros de la Mesa tiene que restar
ese desplazamiento.
