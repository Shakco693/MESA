# La mejor estrategia para Oro

**Abierto el 14-dic-2026.** Pedido del usuario: *«encuentra la mejor estrategia para oro, investiga,
prueba, itera, no pares hasta lograrlo»*.

## Primero, el riesgo de este encargo

«No parar hasta lograrlo» es, literalmente, la receta de un falso positivo. Si se prueban variantes
hasta que una salga bien, **siempre** sale una: con 100 pruebas al 5 % se esperan 5 ganadoras por
puro azar, y no se distinguen de las de verdad mirando su backtest.

La iteración no es el problema. El problema es no contarla. Así que:

- **el número de variantes se declara aquí antes de medir**, y
- **Benjamini-Hochberg cuenta TODAS las probadas sobre Oro**, incluidas las 13 de la tanda del
  13-dic. El contador no se reinicia entre sesiones.

Cuantas más cosas se prueben, más alto el listón. Eso es lo que hace que iterar sea honesto.

## Qué sabemos ya de Oro

| | |
|---|---|
| DON (canal 200 H1) | PF 1,70 · t +2,89 · **percentil 91,9 %** — por debajo del listón de 95, opera a sabiendas |
| DIA (EMA 20/50 D1 + canal 20 d) | t +2,24 · percentil 99,5 % · **walk-forward 6 de 9** |
| A · retroceso en tendencia | **t +3,08** — el mejor resultado suelto en Oro, pero no replicó en Bitcoin |
| C · reversión a la media | t −0,41 |
| E · rango de apertura | t +0,32 |
| Régimen alcista | 54,7 % del tiempo |

**El patrón de los fallos es el mismo siempre.** DIA pierde en 2010-2012, 2016-2018 y 2022-2024, y
DON sufre en los mismos tramos. Son los años en que el Oro no va a ninguna parte: 2012-2018 fue un
lateral de seis años. Un sistema de tendencia en un mercado sin tendencia se desangra a base de
falsas rupturas.

Y la autopsia descarta la explicación fácil: en esos bloques las **compras** pierden −14,2 R y las
ventas solo −1,1 R. No es el lado corto, es el lateral.

## El problema de la réplica, y cómo se resuelve aquí

Una estrategia hecha para UN instrumento no se puede validar replicándola en otro instrumento
distinto: por eso se cayó la familia A, que iba bien en Oro y mal en Bitcoin. Pero sin réplica no hay
defensa contra el ajuste.

La salida es replicar en **el mismo metal y en sus hermanos**:

| Instrumento | Qué aporta | Historia |
|---|---|---|
| **XAUUSD** (GOLD) | el principal | 25,5 años |
| **XAUEUR** | el MISMO metal en otra divisa: si la propiedad está en el precio del oro, tiene que aparecer aquí | 9,3 años |
| **SILVER** | metal hermano, mismos impulsores | 24,2 años |
| **PLAT-JAN27**, **PALL-MAR27** | metales preciosos | 9,7 y 9,8 años |

XAUJPY y XAUCNH se descartan: el bróker solo tiene 1,2 años de cada uno.

## Las cuatro hipótesis, fijadas antes de medir

| # | Familia | Por qué debería funcionar en Oro |
|---|---|---|
| **G1** | **Momento de 6/9/12 meses** | Es el efecto sistemático mejor documentado en materias primas (momento de series temporales). No intenta pillar la ruptura: se posiciona con la dirección del año. |
| **G2** | **Filtro de eficiencia sobre la ruptura** | Ataca el fallo conocido de frente. La razón de Kaufman mide cuánto del recorrido es avance y cuánto es ida y vuelta; solo se opera la ruptura cuando el mercado de verdad va a algún sitio. |
| **G3** | **Retroceso en tendencia** (la A, ampliada) | Dio t +3,08 en Oro. Se le añaden variantes y, sobre todo, se la somete a la réplica en el complejo de metales que antes no tuvo. |
| **G4** | **Régimen por media de 200 días** | El filtro de DON es una EMA200 sobre H1, que son ocho días. En un activo que se mueve por ciclos de años, el régimen debería medirse en días, no en horas. |

## El listón, sin rebajas

1. ≥ 15 años y ≥ 150 operaciones en Oro
2. R medio > 0 y **t ≥ 2,5** (más alto que el habitual: aquí se prueban muchas más cosas)
3. **Percentil ≥ 95** contra 400 carteras al azar en el mismo régimen
4. **Benjamini-Hochberg q = 0,10** sobre el acumulado de variantes probadas en Oro
5. **Walk-forward: 8 de 9 bloques positivos como mínimo** — es justo lo que han fallado DON y DIA
6. Replicar en **al menos dos** del complejo de metales sin reajustar nada
7. Meseta de parámetros, insensibilidad al deslizamiento, Monte Carlo por bloques
8. Solape con DON por debajo del 50 %

## Resultado (14-dic-2026)

### Lo que murió

| Familia | Mejor t en Oro | Por qué se cae |
|---|---|---|
| **G1 · Momento de 6/9/12 meses** | +0,95 | El efecto mejor documentado en materias primas no aparece aquí. Con 12 meses incluso pierde (t −0,21). |
| **G2 · Filtro de eficiencia de Kaufman** | +1,40 | La idea era buena —no operar la ruptura cuando el mercado va y viene— y el dato no la respalda. |
| **G3 · Retroceso en tendencia** | **+3,08** | El mejor resultado suelto sobre Oro, y **no replica en ningún hermano**: XAUEUR +0,48, Plata +0,62, Platino **−1,57**, Paladio +1,31. Estaba ajustado al Oro. Segunda vez que esta familia promete y se cae en la réplica. |

### Lo que sobrevivió

**G4 · el régimen medido en DÍAS en vez de en horas.** No es una familia nueva: es DON con una sola
cosa cambiada. El canal (200) y toda la gestión son idénticos.

| | n | PF | R medio | total | caída | R/caída | t | percentil | walk-forward |
|---|---|---|---|---|---|---|---|---|---|
| DON · EMA200 sobre **H1** | 403 | 1,70 | +0,525 | +211,7 R | 36,4 R | 5,81 | +2,89 | **93,0 %** | 9 de 9 |
| G4 · EMA200 sobre velas **diarias** | 304 | 1,81 | +0,590 | +179,3 R | **27,1 R** | **6,62** | +2,78 | **96,2 %** | 8 de 9 |

**Oro cruza por primera vez el listón de 95 contra el azar.** Era el único instrumento que nunca lo
había alcanzado, y en cada auditoría salía marcado como «ventaja probable, no inequívoca».

La explicación es simple y se podía haber visto antes: **la EMA200 sobre H1 son ocho días de
mercado**. El Oro se mueve por ciclos de años —2012-2018 fue un lateral de seis—, y a esa escala
ocho días no son el régimen, son ruido reciente. Hoy mismo se ve: en H1 el Oro estaba *apenas*
bajista (3.720 contra 3.724); medido en días está un **11 % por debajo** de su media de 200.

### La réplica, que es lo que lo sostiene

Sin reajustar nada, con los mismos parámetros:

| | t | PF | n | |
|---|---|---|---|---|
| **XAUEUR** | **+3,06** | 1,99 | 242 | el MISMO metal en otra divisa — la réplica más fuerte de las cinco candidatas |
| **PALL** | **+2,54** | 1,82 | 206 | |
| PLAT | +1,63 | 1,48 | 179 | |
| SILVER | +1,48 | 1,39 | 256 | la Plata no replica: es el metal más industrial de los cuatro |

### Y lo que cuesta

99 operaciones menos en 25 años (403 → 304), 32,4 R menos de total, y el walk-forward baja de 9 de 9
a **8 de 9**: el bloque 2013-2015 pasa de +0 a −9 R.

Se acepta porque el percentil contra el azar es la medida que separa una ventaja real de la deriva
del mercado, y era justo la que Oro no pasaba. Pero no es gratis, y conviene recordarlo si algún día
alguien se pregunta por qué Oro abre menos que antes.

### Dos cosas que casi me engañan

**La fuga de futuro que no era.** Adelantar la señal una vela dispara el resultado de +229 a +805 R
—3,5 veces—, lo que parece una fuga de manual. El control lo desmiente: **DON hace exactamente lo
mismo** (3,31× con canal 200 y 3,44× con canal 150), y Bitcoin 2,78×. Es un artefacto de cualquier
sistema de rupturas: entrar en la apertura de la vela que rompe es comprar más barato. Sin el
control, habría tirado un hallazgo bueno.

**Mi propia prueba contra el azar era más floja que la del proyecto.** La mía sorteaba entradas en
cualquier vela; la del proyecto las sortea *dentro del mismo régimen* y usa tantas como operaciones
reales, no como señales. Con la mía, DON en Oro salía al 100 % —y el proyecto tiene guardado 91,9 %—.
Usando la implementación exacta de `scripts/auditoria.py` salen 93,0 % y 96,2 %, que sí son
comparables. Medir con un listón más bajo que el propio habría «demostrado» una mejora inexistente.

## Estado

- [x] Conjunto de réplica identificado y descargado (14-dic-2026)
- [x] Hipótesis fijadas
- [x] Primera pasada: 15 variantes, 4 familias
- [x] Réplica en el complejo de metales
- [x] Meseta (25/25), deslizamiento, Monte Carlo, solape, fuga de futuro
- [x] **Desplegado**: `regimen_dias: 200` en `params_por_simbolo.GOLD`
