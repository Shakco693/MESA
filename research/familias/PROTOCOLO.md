# Búsqueda de una segunda familia para Oro y Bitcoin

**Abierto el 13-dic-2026.** Pedido del usuario: *«busca nuevas familias, empieza investigación,
quiero que operen oro y bitcoin»*.

## Por qué hace falta

DON es la única familia validada y **solo compra en régimen alcista**. Oro y Bitcoin pasan el 47 % y
el 45 % del tiempo en régimen bajista, y hoy los dos lo están: por eso la Mesa lleva cinco días sin
abrir. Añadir instrumentos ya no es una vía — el estudio de 105 candidatos la cerró el 13-dic. Lo que
queda es una familia **distinta**, que opere cuando DON no puede.

## Lo que ya está medido y descartado (no se vuelve a probar)

| Familia | Veredicto | Dónde |
|---|---|---|
| PA — patrones de acción del precio | PF 0,67 · t −12,53 | [ADR-0018](../../docs/adr/0018-pa-apagada-por-entrada-tardia.md) |
| CONSENSO — votación de agentes | PF 0,56 · t −18,68 | [ADR-0017](../../docs/adr/0017-consenso-apagado.md) |
| Espejo corto de DON | t +0,90 cartera · +1,21 solo cripto | `research/montecarlo/ventas.py` |
| DON en H4 | t +5,61 pero 86-91 % solapa con H1 | ADR en CONOCIMIENTO |
| Trocear por sesión | la de Nueva York es la peor | [ADR-0008](../../docs/adr/0008-no-se-trocea-por-sesion.md) |
| Más instrumentos | 105 probados, ninguno entra | `research/montecarlo/universo2.py` |

## Las cinco hipótesis, fijadas ANTES de medir

Cada una tiene que traer una razón económica de por qué debería funcionar. «El backtest sale bien» no
es una razón: es el resultado que hay que explicar.

| # | Familia | Por qué debería funcionar | Cuándo opera |
|---|---|---|---|
| **A** | **Retroceso en tendencia** | DON entra en la ruptura, que es el punto más caro. Comprar el retroceso dentro de una tendencia ya establecida es la entrada complementaria: mismo régimen, precio mejor. | régimen alcista, igual que DON |
| **B** | **Ruptura de compresión** | La volatilidad se agrupa: tras un periodo de rango estrecho viene una expansión. El disparador es la compresión previa, no un máximo nuevo. | cualquier régimen |
| **C** | **Exceso y vuelta** | Tras N velas seguidas en la misma dirección o un movimiento de varios ATR, hay sobrerreacción de corto plazo. Es reversión, no tendencia: por construcción se correlaciona poco con DON. | cualquier régimen |
| **D** | **Tendencia en D1** | Más lento es menos ruido. H4 ya daba mejor t que H1 pero solapaba el 86-91 %; D1 debería solapar menos por ser mucho más lento. | cualquier régimen |
| **E** | **Ruptura del rango nocturno** | El Oro acumula información mientras el mercado está cerrado y la resuelve al abrir. Bitcoin no cierra, así que aquí se espera que funcione en uno y no en el otro — y eso es parte de la prueba. | apertura de sesión |

## El listón, el mismo de siempre

1. ≥ 10 años y ≥ 100 operaciones
2. R medio > 0 y **t ≥ 2,0**
3. **Percentil ≥ 95** contra 400 carteras de entradas al azar en el mismo régimen
4. **Benjamini-Hochberg q = 0,10** sobre TODAS las variantes probadas, no solo las que lleguen al final
5. Replicar en los dos instrumentos **sin reajustar**
6. Walk-forward positivo por bloques
7. **Solape con DON por debajo del 50 %**: si abre cuando DON ya está dentro, no es una familia nueva,
   es la misma operación vista de otra forma. Esto fue lo que tumbó a H4.

Nada se despliega por debajo del grado B. Una familia que pase 6 de 7 no pasa.

## Resultado de la primera tanda (13-dic-2026)

De las cinco hipótesis, **cuatro mueren y una sobrevive**.

| Familia | GOLD | BTCUSD | Veredicto |
|---|---|---|---|
| A · Retroceso en tendencia | t **+3,08** | t −0,28 | **no replica**: funciona en Oro y no en Bitcoin |
| B · Ruptura de compresión | t +1,77 | t +2,01 | no llega en ninguno de los dos a la vez |
| C · Exceso y vuelta | t −0,41 | t **−3,93** | **refutada**: la reversión pierde, y mucho, en Bitcoin |
| **D · Tendencia en D1** | **t +2,24** | **t +3,63** | **pasa en los dos sin reajustar** |
| E · Ruptura del rango de apertura | t +0,32 | t +0,90 | refutada en los dos |

La asimetría de A es instructiva: comprar retrocesos funciona en Oro, que retrocede y continúa, y no
en Bitcoin, donde el retroceso suele ser el principio de la caída. Y la E, que se diseñó esperando
que funcionara en Oro y no en Bitcoin por la sesión nocturna, **falla en los dos**: la hipótesis era
razonable y el dato la tumba.

## La superviviente: D · tendencia en velas diarias

Cruce de EMA 20/50 en D1 más ruptura del canal de 20 días. La señal del día se opera a la apertura
del día siguiente. **Opera los dos lados**, que es lo que DON no puede hacer.

| Prueba del protocolo | GOLD | BTCUSD |
|---|---|---|
| ≥ 10 años · ≥ 100 operaciones | 25,5 años · 312 ops | 13,9 años · 228 ops |
| R medio > 0 · t ≥ 2,0 | +0,381 · **+2,24** | +1,187 · **+3,63** |
| Percentil ≥ 95 contra 400 carteras al azar | **99,5 %** | **100 %** |
| Benjamini-Hochberg q=0,10 sobre 24 pruebas | **sobrevive** | **sobrevive** |
| Replica sin reajustar | sí, el mismo 20/50/20 | sí |
| Solape con DON < 50 % | **45,5 %** de ops · 36,3 % de horas | **44,7 %** · 27,3 % |
| Meseta de parámetros | **24 de 24 celdas positivas** | **24 de 24** |
| Deslizamiento | aguanta hasta 20 % ATR; a 50 % se queda en +0,042 | robusto: +0,849 a 50 % ATR |
| Monte Carlo p99 de caída | 52,4 R · prob. negativo 0,6 % | 38,0 R · prob. negativo 0,0 % |
| Sin fuga de futuro | retrasarla 1-4 velas no la destruye | ídem |
| **Walk-forward por bloques de 3 años** | **6 de 9 positivos** ⚠ | **5 de 5 positivos** |

### Dónde flojea, dicho sin adornos

1. **El walk-forward de Oro.** Tres bloques negativos de nueve: 2010-2012 (−1,5 R), 2016-2018
   (−12,1 R) y 2022-2024 (−1,7 R). DON exigió 6 de 6 para pasar a ACTIVA. Oro no llega a eso.
2. **El lado corto, que es la parte verdaderamente nueva, es el flojo.** En Bitcoin las compras dan
   t +3,40 y las ventas +1,32; en Oro, +2,22 y +0,69. Lo que aporta de diversificación es
   justamente lo que menos sostiene la medida.
3. **Oro es sensible al deslizamiento.** A 20 % de ATR el R medio cae de +0,381 a +0,246.
4. **El solape del 45 % no es cero.** Casi la mitad de sus operaciones nacen con una de DON abierta.
   Pasa el listón, pero no es una familia independiente: es una prima lejana de DON.

### Grado propuesto

**B para BTCUSD** (pasa todo el protocolo) y **C para GOLD** (le falta el walk-forward). Nada se
despliega por debajo de B, así que la lectura honesta es: Bitcoin sí, Oro todavía no.

## Estado

- [x] Hipótesis fijadas (13-dic-2026)
- [x] Primera pasada de descubrimiento — 13 variantes × 2 instrumentos
- [x] Contra el azar — 400 carteras por variante
- [x] Walk-forward, solape con DON, meseta, deslizamiento, Monte Carlo, fuga de futuro
- [ ] **Decisión del usuario sobre desplegar en Bitcoin**
- [ ] Oro: o se acepta el grado C, o se busca por qué falla 2016-2018 y 2022-2024
