# La mejor estrategia para Bitcoin

**Abierto el 14-dic-2026.** Pedido del usuario: *«ahora busca la mejor estrategia para bitcoin y
oro»*. Oro quedó resuelto esa misma mañana ([ORO.md](ORO.md)); esto es la parte de Bitcoin.

## Lo primero: el hallazgo de Oro NO vale aquí

El régimen medido en días arregló Oro. La pregunta obvia era si valía para los demás, y es una
prueba honesta porque la idea se encontró en otro instrumento. Con el **mismo** parámetro de 200
días, sin ajustar nada por instrumento:

| | R por unidad de caída, antes → después | percentil |
|---|---|---|
| **GOLD** | 5,81 → **6,62** | 93,0 → **96,2** |
| US100Cash | 10,40 → 10,39 | 98,5 → 99,8 |
| **BTCUSD** | 7,04 → **5,51** | 98,5 → 99,8 |
| ETHUSD | 12,2 → 11,8 | 99,5 → 99,2 |

**No hay un plazo de régimen bueno para los cuatro.** En Bitcoin empeora un 22 %.

Y una tentación que hubo que resistir: en Oro y en Bitcoin **100 días** se ve mejor que 200 (8,66 y
7,81 de R por caída). Poner 100 en unos y 200 en otros sería fabricar tres parámetros nuevos con los
mismos datos con los que se juzgan. La forma honesta de decidirlo es la réplica, que es fuera de
muestra — y la réplica **no distingue**: XAUEUR da +3,09 con 100 días y +3,06 con 200, Paladio +2,32
y +2,54. La ventaja de 100 era solo en muestra. Oro se queda en 200.

## Qué está ya probado en Bitcoin, y no se repite

| | Veredicto |
|---|---|
| Longitud del canal | meseta de 25 celdas, 25 positivas |
| Trailing 6/8/10/14 ATR | trail 10 da más R, pero contra el azar la ventaja neta es plana y la caída sube un 16 % |
| H4 y M30 | H4 tiene mejor t, y el 86-91 % de sus señales caen dentro de una posición H1 abierta |
| Lado corto | t +0,90 sobre 999 ops |
| Proteger la ganancia | 14 variantes, las 14 pierden |
| Filtro de volatilidad ATR14/ATR100 | baja la caída de 35,8 a 16,9 R y **no** mejora contra el azar |
| Régimen en días | empeora (arriba) |
| Familias A/B/C/D/E (13-dic) | solo sobrevivió D, que opera como DIA |

## Los cuatro huecos, fijados antes de medir

Son cosas que **no aparecen por ningún lado** en el registro del proyecto.

| # | Hipótesis | Por qué debería funcionar |
|---|---|---|
| **B1** | **Anchura del stop inicial** | El SL de 1,5 ATR nunca se ha examinado, y es el parámetro más influyente que queda: fija a la vez el acierto, el tamaño de la posición y cuántas ganadoras sobreviven al primer retroceso. Un sistema que vive de la cola no puede permitirse que el stop mate a las ganadoras antes de que arranquen. |
| **B2** | **Pirámide sobre la ganadora** | Es lo más clásico del seguimiento de tendencia y aquí no se ha probado. Si el 3 % de las operaciones produce dos tercios del resultado, añadir una segunda unidad cuando la operación ya va a favor amplifica exactamente las que pagan. |
| **B3** | **Confirmación por volumen** | Una ruptura con participación real y una por falta de órdenes se ven igual en el precio. El volumen de ticks distingue la una de la otra. |
| **B4** | **Canal de salida más corto que el de entrada** | La salida de DON es un trailing de ATR. La alternativa clásica —salir al romper el canal de N velas en contra— se adapta a la estructura del mercado en vez de a su volatilidad. |

## El listón

El mismo de Oro, con el contador de Bitcoin: **Benjamini-Hochberg sobre el acumulado**, que en
Bitcoin son 13 variantes del 13-dic + 2 del régimen diario + las de aquí. No se reinicia.

1. ≥ 10 años y ≥ 150 operaciones
2. R medio > 0 y **t ≥ 2,5**
3. **Percentil ≥ 95** contra 400 carteras al azar en el mismo régimen, con la implementación de
   `scripts/auditoria.py` — no una propia más floja
4. Benjamini-Hochberg q = 0,10 sobre el acumulado
5. Walk-forward positivo en todos los bloques disponibles
6. **Mejorar el R por unidad de caída frente a lo desplegado**: no basta con ganar más, hay que
   ganar más por riesgo aguantado
7. Meseta de parámetros y réplica en ETHUSD sin reajustar

## Resultado (14-dic-2026)

### Primera pasada: dos ideas se ven muy bien y una se desploma

| variante | n | PF | total | caída | R/caída | t | wf | vs desplegado |
|---|---|---|---|---|---|---|---|---|
| **base: SL 1,5 · trail 6** | 325 | 1,87 | +252,1R | 35,8R | **7,05** | +3,36 | 5/5 | — |
| B1 SL 2,0 ATR | 295 | 1,93 | +204,6R | 23,1R | 8,86 | +3,67 | 5/5 | +25,7 % |
| B1 SL 2,5 ATR | 280 | 1,92 | +166,8R | 13,9R | **12,02** | +3,71 | 4/5 | **+70,6 %** |
| B2 pirámide +2R ×1 | 325 | 1,34 | +114,1R | 46,8R | 2,44 | +1,63 | 4/5 | −65,4 % |
| B2 pirámide +3R ×2 | 325 | 0,96 | **−14,9R** | 98,4R | −0,15 | −0,25 | 2/5 | −102,1 % |
| B4 salida canal 50 | 299 | 2,45 | **+409,1R** | 37,4R | 10,95 | +3,34 | 5/5 | +55,3 % |
| B4 salida canal 100 | 299 | 2,27 | +384,8R | 32,2R | 11,94 | +3,16 | 4/5 | +69,4 % |

**B2 · la pirámide queda refutada, y con daño.** Añadir una segunda unidad a la ganadora destroza el
resultado: la caída pasa de 35,8 a 98,4 R y el total se vuelve negativo. La razón es simple y vale
anotarla: la unidad añadida entra más cara y comparte el mismo stop, así que cuando la operación se
da la vuelta pierden las dos. En un sistema que acierta el 29 %, doblar en la minoría que va bien
significa doblar también en las que *parecían* ir bien y no lo estaban.

B3 no se pudo medir: la serie de investigación no trae volumen de ticks.

### La prueba que lo tumba casi todo

Un stop más ancho y una salida por canal dejan correr más a las ganadoras. Eso captura **más deriva
del mercado**, no necesariamente más ventaja. El proyecto ya aprendió esto con el trailing, y la
única forma de distinguirlo es comparar contra entradas **al azar gestionadas exactamente igual**:

| variante | R real | R azar | ventaja neta | percentil |
|---|---|---|---|---|
| **base (desplegada)** | +0,776 | +0,396 | +0,379R | **99,0 %** |
| B1 SL 2,0 ATR | +0,694 | +0,402 | +0,292R | **92,2 %** |
| B1 SL 2,5 ATR | +0,596 | +0,359 | +0,236R | **92,8 %** |
| B4 salida canal 50 | +1,368 | +0,748 | +0,620R | 95,2 % |
| B4 salida canal 100 | +1,287 | +0,740 | +0,547R | **92,5 %** |

**El «+70 % de mejora» del stop ancho era deriva.** Entradas al azar con el mismo stop ancho ganan
casi lo mismo, y la ventaja neta *baja* de +0,379 a +0,236 R. El percentil cae por debajo del listón.

B4 es el único que sube la ventaja neta (+0,620 frente a +0,379), pero su percentil baja a 95,2 %
—19 de 400 carteras aleatorias lo baten, frente a 4 de 400 que baten a lo desplegado—.

### Y la réplica lo cierra

| | trailing 6 ATR | canal 50 en contra | |
|---|---|---|---|
| **BTCUSD** | 7,05 | **10,95** | mejor |
| **ETHUSD** | 12,20 | **15,90** | mejor |
| GOLD | **5,81** | 4,10 | peor, y el t cae de +2,89 a +2,28 |
| US100Cash | **10,40** | 7,14 | peor |

Ayuda a las dos criptos y perjudica a Oro y al Nasdaq. **2 de 4 no es réplica.**

## Veredicto

**Para Bitcoin, la mejor estrategia es la que ya está desplegada.** DON canal 200 con SL 1,5 ATR y
trailing de 6 ATR tiene el percentil más alto de todo lo probado (99,0 %), más DIA como segunda
familia desde el 13-dic.

Es un resultado negativo, y es el bueno: cuatro huecos reales explorados, ninguno mejora lo que hay
cuando se mide contra el listón correcto. Tres de las cuatro ideas *parecían* mejoras grandes
mirando solo el backtest.

**Lo único que merece seguir:** la salida por canal en las dos criptos. Sube la ventaja neta un 64 %
y replica entre BTCUSD y ETHUSD, que son los dos instrumentos donde la tendencia es más limpia. No se
despliega porque su percentil (95,2 %) está dentro del ruido del listón y porque falla en los otros
dos. Para subirlo de grado haría falta más historia y más semillas, no más variantes.

## Estado

- [x] Régimen diario descartado para Bitcoin (14-dic)
- [x] Hipótesis fijadas
- [x] Primera pasada: 11 variantes medidas (B3 sin datos de volumen)
- [x] Contra el azar **con la misma salida** — la prueba que decide
- [x] Réplica en los otros tres instrumentos
- [x] **Veredicto: no se cambia nada. Lo desplegado es lo mejor medido.**
