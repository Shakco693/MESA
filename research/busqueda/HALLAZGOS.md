# Búsqueda de una estrategia para Oro, Nasdaq y EURUSD (7-dic-2026)

**396 backtests** sobre ~10 años de velas H1: 11 familias clásicas × 12 combinaciones SL/TP × 3 instrumentos.
Reglas fijadas antes de mirar nada: IS = 65 % más antiguo, OOS = 35 % final, se elige mirando **solo IS**,
entrada al *open* de la vela siguiente, el SL manda si una vela toca los dos, spread real descontado.

## Respuesta corta

**No existe una estrategia que funcione en los tres.** Ninguna de las 132 configuraciones pasa el listón
(n≥100, PF>1, t>1) en dos instrumentos a la vez dentro de muestra.

Pero la búsqueda sí encontró algo: **la ruptura Donchian con filtro de tendencia funciona en el Nasdaq y,
más flojo, en el Oro. En EURUSD no funciona nada.**

## El candidato: ruptura Donchian con filtro de tendencia

Entrar cuando el precio cierra por encima del máximo de las últimas N velas H1 (o por debajo del mínimo),
**solo a favor del régimen EMA200**. SL a 1,5–2,0 ATR, TP a 3–4 R.

### Vecindario de parámetros — 27 combinaciones

Lo que convierte esto en candidato no es una celda buena, es que **el barrio entero funciona**:

| instrumento | combinaciones positivas | PF | mejor t |
|---|---|---|---|
| **US100Cash** | **27 de 27** | 1,01 – 1,17 | **+2,76** |
| **GOLD** | 22 de 27 | 0,96 – 1,11 | +1,81 |
| **EURUSD** | **0 de 27** | 0,77 – 0,93 | −1,32 (el «mejor») |

### Año a año (N=50, SL 1,5 ATR, TP 3 R)

| | años positivos |
|---|---|
| US100Cash | **7 de 11** |
| GOLD | **7 de 11** |
| EURUSD | **1 de 10** |

El resultado no sale de un año con suerte: está repartido.

### Confirmación fuera de muestra

Las tres mejores configuraciones de US100Cash en IS **mejoran** fuera de muestra:

| configuración | IS | OOS |
|---|---|---|
| DON50-tend SL1,5 TP3 | PF 1,11 · t +1,50 · n 1030 | **PF 1,20 · t +1,88** |
| DON20-tend SL1,5 TP3 | PF 1,09 · t +1,46 · n 1417 | **PF 1,16 · t +1,81** |
| DON20-tend SL2,0 TP3 | PF 1,07 · t +0,97 · n 1193 | **PF 1,18 · t +1,83** |

Y el backtest no es ruido: la correlación entre la expectativa IS y la OOS de la misma configuración es
**+0,55**, y el 77 % de las configuraciones positivas en IS siguen siéndolo fuera, frente al 33 % de las
negativas.

## Lo que la búsqueda dice y va en contra de lo que veníamos haciendo

1. **Lo que funciona es seguir tendencia con objetivos LEJOS.** Las positivas tienen TP de 3–4 R y aciertan
   solo el **30 %**. Todas las configuraciones con TP 2 R son mucho peores. Llevamos el día entero empujando
   en la dirección contraria: más operaciones, objetivos más cerca.
2. **La reversión a la media pierde en los tres.** RSI libre: 0 de 36 positivas en IS. Pullback a EMA20:
   1 de 36. Bollinger reversión: 3 de 36. En estos instrumentos y en H1, comprar barato no funciona.
3. **EURUSD es el peor de los tres, con diferencia.** No aparece ni una vez entre las 10 mejores de 396.

## Lo que esto NO es

- **No es una ventaja demostrada.** PF 1,11–1,17 es fino, y t≈2 después de probar 396 combinaciones tiene
  riesgo de comparación múltiple. Lo que lo sostiene es la coherencia del vecindario (27/27 en Nasdaq) y el
  reparto por años, no un t aislado.
- **Pierde 4 de cada 11 años.** Con 30 % de acierto, las rachas de pérdidas son largas por construcción.
- **No está medido con deslizamiento**, solo con spread.

## Siguiente paso propuesto

Convertirlo en familia `DON` bajo el mismo protocolo que LH: módulo con paridad investigación↔vivo, estado
SOMBRA, walk-forward, por sesión, compras y ventas por separado, y los umbrales de corte de
`mesa/vigilancia.py`. **Desplegar en Nasdaq y Oro; EURUSD fuera.**


---

# Investigación de las operaciones (8-dic-2026): Oro y Nasdaq

## 1. Toda la ventaja está en las COMPRAS

Partiendo las operaciones por lado (Donchian 50, SL 1,5 ATR, TP 4 R, 10 años):

| | compras | ventas |
|---|---|---|
| **US100Cash** | n 843 · PF **1,33** · R **+0,235** · t **+3,39** | n 589 · PF 0,96 · R −0,033 · t −0,41 |
| **GOLD** | n 775 · PF **1,18** · R +0,135 · t +1,88 | n 558 · PF 1,02 · R +0,016 · t +0,20 |

Las ventas no aportan nada en ninguno de los dos, en ninguna configuración. Solo compras, con IS/OOS:

| | positivas en IS | positivas en OOS | PF OOS medio |
|---|---|---|---|
| US100Cash | **12 / 12** | **12 / 12** | 1,21 |
| GOLD | 9 / 12 | **12 / 12** | 1,46 |

## 2. Pero la prueba contra el azar los separa

Una estrategia solo-compras en un activo que sube puede estar capturando la deriva del mercado, no una
ventaja. Se comparó con **400 carteras de compras al azar**, entrando solo cuando el régimen EMA200 también
era alcista —para aislar lo que aporta la ruptura en sí—:

| | R real | azar medio | azar p95 | percentil | veredicto |
|---|---|---|---|---|---|
| **US100Cash** | **+0,235** | +0,079 | +0,167 | **100 %** | **la ruptura APORTA** |
| **GOLD** | +0,135 | +0,106 | +0,190 | 70 % | **indistinguible del azar** |

**El Oro no tiene ventaja de ruptura.** Su buen resultado es la deriva alcista: entrar al azar dentro del
mismo régimen da lo mismo. Y encaja con el otro aviso: su IS es flojo (t ≈ 1) y su OOS fuerte (t ≈ 3), que
es la firma de un régimen favorable reciente, no de una ventaja estable.

**El Nasdaq sí.** Bate a las 400 carteras aleatorias. La ruptura aporta por encima de la deriva.

## 3. Anatomía de las operaciones (US100Cash, Donchian 50 SL 1,5 TP 4)

- **18 % toca TP, 72 % toca SL, 10 % sale por tiempo.** Aciertos 27,5 %: es seguimiento de tendencia puro.
- Las que salen **por tiempo son rentables** (+1,65 R de media): el tope de 48 velas está **cortando
  ganadoras**. Hay que probar topes más largos.
- Duración mediana 13 velas H1; el 11 % llega al tope.
- **Las 5 mejores operaciones son solo el 11 % del total.** No depende de un par de aciertos.
- **El 37 % de las perdedoras llegó a estar +1 R o más** antes de perder: un break-even o un trailing podría
  recuperar parte, y es lo siguiente que hay que medir.
- Por sesión: **Nueva York aporta +163 R de los +179 R**. Londres es negativo (−8 R). Asia +24 R.

## Conclusión

- **Nasdaq: candidato real.** Ruptura Donchian **solo compras**, SL 1,5 ATR, TP 4 R. PF 1,33, t +3,39 en
  10 años, positivo en las dos mitades y por encima de 400 carteras aleatorias.
- **Oro: descartado como ruptura.** No bate al azar. Lo que funcionaba era estar largo en un mercado alcista,
  y eso no es una estrategia: es una apuesta direccional.
- Falta medir, antes de desplegar nada: tope de tiempo más largo, break-even/trailing, filtro de sesión y
  deslizamiento.


---

# Revalidación con la historia larga de BRAIN (8-dic-2026)

`Miniverso/BRAIN/quant_lab/market.db` tiene **3,4 millones de velas**: Oro **25,5 años** de H1 y Nasdaq
**15,2**, frente a los 10,2 que yo estaba usando. (`symbol_specs` mapea XAUUSD→GOLD y NAS100→US100Cash.)

## Solo compras, Donchian con filtro de tendencia

| | n | PF | R medio | t |
|---|---:|---:|---:|---:|
| **GOLD** (25,5 años) | 957 – 1 423 | 1,20 – 1,23 | +0,133 a +0,168 | **+2,46 a +3,13** |
| **NASDAQ** (15,2 años) | 844 – 1 246 | 1,19 – **1,31** | +0,127 a **+0,212** | **+2,62 a +3,38** |

Las cuatro configuraciones de cada uno pasan de t = 2. Y por bloques de 5 años, **todos positivos**:
Oro 4 de 4 (incluido 2010-2014, su mercado bajista), Nasdaq 3 de 3.

## Pero la prueba contra el azar no cambia de veredicto

| | ops | R real | azar medio | azar p95 | percentil | veredicto |
|---|---:|---:|---:|---:|---:|---|
| **GOLD** | 1 024 | +0,165 | +0,110 | +0,176 | **90 %** | indistinguible del azar |
| **NASDAQ** | 904 | +0,212 | +0,080 | +0,157 | **100 %** | **la ruptura APORTA** |

Con 10 años el Oro salía en el percentil 70; con 25 sube al 90, pero **sigue sin pasar del 95 %**. Más datos
lo han acercado, no lo han salvado: entrar largo al azar dentro del mismo régimen alcista rinde casi lo
mismo que esperar la ruptura. **Lo que gana en el Oro es estar largo, no la señal.**

El Nasdaq lo confirma en 15 años y 904 operaciones: bate a las 400 carteras aleatorias.

## Veredicto final

- **NASDAQ — candidato sólido.** Ruptura Donchian 50, **solo compras**, SL 1,5 ATR, TP 4 R.
  PF 1,29, R +0,212, t +3,20 sobre 15 años; positivo en los tres bloques de 5 años; percentil 100 contra
  el azar. Es lo mejor que ha salido de todo lo probado hoy.
- **ORO — no como ruptura.** La señal no aporta sobre la deriva. Si se quiere oro en cartera, la decisión
  honesta es «estar largo en régimen alcista», que es otra cosa y hay que llamarla por su nombre.

## Qué más hay en BRAIN que sirve

- **`strategies/registry.json`**: 9 estrategias con hipótesis, evidencia y reglas de corte. La más relevante
  es `BTC_H1_BREAKOUT` (LIVE): *«Donchian 200 + pendiente SMA800 + ATR14/ATR100>1,2, SL 1,5 ATR, **trail
  6 ATR**, 120 velas»*. Es la misma familia que acabo de encontrar para el Nasdaq, pero con **trailing en
  vez de TP fijo** y **120 velas de tope en vez de 48** — justo lo que la anatomía decía que falta (las
  salidas por tiempo eran rentables, +1,65 R: el tope corta ganadoras).
- **Los motores M5 están documentados como SIN ventaja**: *«Sin filtro: −11,7 $/señal»*, *«oro ~−0,05 R,
  NAS ~−0,4 R por señal»*. Coincide con lo que medí hoy del consenso.
- **`research.db`**: 162 hipótesis, 264 experimentos, 185 clasificaciones y una tabla de descubrimientos.
- **M5 de 1,4 años** para Oro y Nasdaq: 6 veces más muestra que los 82 días de M1 con los que se quedó
  atascada la familia LH.

### Siguiente paso recomendado

Probar la variante del `BTC_H1_BREAKOUT` en el Nasdaq: **trailing ATR en lugar de TP fijo y tope de 120
velas**. La anatomía dice que ahí hay R sin recoger.


---

# Minería del BRAIN y validación cruzada (8-dic-2026)

## Los filtros mineados del BRAIN: ninguno entra

`quant_lab/research.db` tiene **162 hipótesis y 264 experimentos**, 106 clasificados como DISCOVERY con
control FDR sobre miles de tests. Son reglas mineadas del tipo «rasgo_A=hi AND rasgo_B=hi → BUY en N velas».

El primer dato ya avisa: **los mismos rasgos aparecen en las descubiertas y en las rechazadas**
(`vol_ratio=hi` 15 vs 8, `regime=EXHAUSTION` 27 vs 8). Ninguno discrimina por sí solo. Y el propio BRAIN
registró el veredicto **«0 filters add value; 7 hurt»**.

Probados los siete rasgos más frecuentes como filtros sobre DON, con IS/OOS en los tres instrumentos:

| filtro | mejora el PF fuera de muestra | por qué no entra |
|---|---|---|
| `pos_in_range50` alto | 2/3 | 1,31→1,32: es tautológico, romper el máximo ya implica estar arriba del rango |
| `er20` alto | 2/3 | ganancias marginales y empeora Bitcoin |
| sesión NY | 2/3 | parte la muestra por la mitad y empeora el Oro |
| `vol_ratio` alto | 1/3 | deja el Nasdaq en n=37: ruido |
| `ema50_slope` alto | 1/3 | — |
| `ret_atr_5` alto, sesión Londres | 0/3 | — |

**Ninguno mejora en los tres.** Se confirma el hallazgo del BRAIN: en una estrategia ya validada, los
filtros quitan muestra sin añadir ventaja.

## Lo que sí salió: la familia funciona en instrumentos nuevos

El BRAIN tiene 7 instrumentos y DON estaba validada en 3. Probar **la misma regla, sin tocar un parámetro**,
en instrumentos que nunca se usaron para diseñarla es la prueba fuera de muestra más limpia que existe.

| instrumento | años | n | PF | acierto | R medio | caída | racha | t | **vs azar** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSD | 13,9 | 325 | 1,87 | 29,2 % | +0,776 | 35,8 R | 21 | +3,36 | 99 % |
| XAUUSD | 25,5 | 403 | 1,70 | 26,1 % | +0,525 | 36,4 R | 14 | +2,89 | 99 % |
| NAS100 | 15,2 | 382 | 1,68 | 28,5 % | +0,493 | 18,7 R | 12 | +3,29 | 100 % |
| **ETHUSD** | 10,0 | 328 | **1,81** | 30,2 % | **+0,694** | **17,9 R** | **10** | **+3,25** | **100 %** ← entra |
| SILVER | 24,2 | 380 | 1,32 | 23,9 % | +0,299 | 58,8 R | 21 | +1,58 | 100 % ← fuera |
| US500 | 15,3 | 403 | 1,26 | 24,3 % | +0,197 | 26,8 R | 16 | +1,44 | 85 % ← fuera |

**Ethereum entra.** PF 1,81, t +3,25, percentil 100 contra 400 carteras aleatorias — y **el mejor perfil de
riesgo de los seis**: caída 17,9 R y racha de 10, frente a 35,8 R y 21 de Bitcoin. El spread del backtest
(3,31 USD mediano) es incluso más conservador que el que cobra el bróker ahora (3,00).

**Plata fuera**: t +1,58 y una caída de 58,8 R, inasumible. **S&P 500 fuera**: percentil 85, no bate al azar.

Que cuatro instrumentos muy distintos —una cripto, un metal, un índice y otra cripto— den PF 1,68-1,87 con
la misma regla sin ajustar nada es el mejor argumento de que DON captura algo real y no una casualidad de
los datos con que se diseñó.
