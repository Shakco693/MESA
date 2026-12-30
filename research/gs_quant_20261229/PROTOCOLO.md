# gs-quant: protocolo, escrito antes de ver resultados (29-dic-2026)

Pregunta: ¿algo de `goldmansachs/gs-quant` 3.0.7 (Apache-2.0) mejora la Mesa? **«Nada funciona» es una respuesta válida.**

Base: lo que está activo en H1 tras ADR-0028: DON ×4, ORB de oro en hora de servidor y MOM en BTCUSD. Velas H1 de XM,
simulador `research/revision_20261229/banco.py`, neto de spread y swap. AGIL queda fuera (solo 4 años de M15).

## Hipótesis (8, ni una más en la primera ronda)

Los indicadores son diarios, calculados con gs-quant y con el día ANTERIOR a la entrada.

| | Qué | Regla fija | Función de gs-quant |
|---|---|---|---|
| A | Tamaño por volatilidad | w = mediana 252 d / vol, entre 0,5 y 1,5 | `exponential_volatility` β 0,94 |
| B | Tamaño por correlación | w = 1 / (1 + Σ ρ⁺ con lo ya abierto) | `correlation` 90 d |
| C | Frenar en caída | w = 0,5 si la cartera cerrada va > 10 R bajo su máximo | idea de `max_drawdown` |
| D | Paridad de riesgo entre patas | w ∝ 1 / desviación de R diaria, 365 d, entre 0,5 y 2 | `volatility`/cestas |
| E | No comprar sobrecomprado | fuera si RSI14 > 70 (corto: < 30) | `relative_strength_index` |
| F | Impulso a favor | fuera si MACD 12/26 va contra su señal de 9 | `macd` |
| G | No perseguir | fuera si el cierre está fuera de la banda 20/2 | `bollinger_bands` |
| H | Veto por dato macro | fuera si se entra de 1 h antes a 2 h después de empleo EE. UU. o Fed | `event_study` |

## Listón

1. Sube el Sharpe diario **y** R/caída de la cartera.
2. Percentil ≥ 95 contra 400 placebos: el MISMO filtro o los mismos pesos, desplazados en el tiempo al azar (conserva rachas y
   cuánto se recorta; solo rompe el momento). Benjamini-Hochberg q = 0,10 sobre las 8.
3. Mejora en las dos mitades: hasta 2020 y desde 2021.
4. Si pasa: meseta con parámetros vecinos antes de proponer nada.

Segunda ronda: como mucho un ajuste por hipótesis que roce el listón, y se suma al recuento de comparaciones.

## Aparte, sin listón de rentabilidad

- Contraste: ¿los indicadores de `mesa/indicators.py` dan lo mismo que los de gs-quant?
- ¿Alguna función de gs-quant mira el futuro? Prueba de truncado: el valor en t no cambia al borrar lo posterior.
- Costes por componente (modelo de costes y de devengo de gs-quant): el simulador común `montecarlo/base.py` no descuenta swap.

## Segunda ronda, escrita antes de correrla

A rozó el listón (percentil 100, BH sí) y **no lo pasa**: R/caída baja en 2013-2020. Ajuste único: **solo recortar** (peso entre
0,5 y 1). Como se eligió mirando la meseta, tiene que replicar en lo que NO se usó para elegirla: MOM GOLD, MOM ETHUSD,
SQUEEZE BTCUSD, SQUEEZE ETHUSD (pausadas) y DON en US500Cash y EURUSD. Replica si, juntando las seis, la entrada en calma rinde más
que la agitada con t ≥ 2 y el recorte sube el Sharpe conjunto. Los activos comparten días: el t se calcula agrupando por semana.
