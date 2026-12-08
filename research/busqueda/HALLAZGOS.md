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
