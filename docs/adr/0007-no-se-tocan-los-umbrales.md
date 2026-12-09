# ADR-0007 · No se bajan los umbrales del consenso

**Estado:** aceptada (9-dic-2026) · **Grado:** A

## Contexto

El usuario pidió ajustar el score para que Oro y Bitcoin abriesen más. El consenso de seis agentes
parecía el sitio natural: sus umbrales son 70 en cripto y 55-60 en índices, y solo se alcanzan el 3-28 %
de las velas.

## Decisión

**No se tocan.** Y el consenso sigue cortado por la vigilancia.

## Evidencia

Backtest con costes reales, partido en dos mitades:

| umbral | Oro (10 años, 58.648 velas) | Bitcoin (7,7 años, 58.562 velas) |
|---|---|---|
| 50 | −29,1 R | **−283,2 R** |
| 55 | −20,0 R | −250,0 R |
| 60 | −11,1 R | −45,4 R |
| 65 | +2,4 R | −14,9 R |
| 70 | +2,4 R | **−13,9 R** |

**Bajar el umbral empeora de forma monótona en los dos.** Bitcoin pierde en los cinco y el 70 actual
es el menos malo. El mejor caso del Oro, +2,4 R en diez años con 105 operaciones, es ruido.

Reproducible: `python -m research.consenso.umbral GOLD|BTCUSD`.

## Lo que cuesta

El Oro se queda sin su única fuente de señales —el consenso era quien le generaba las 5 de tres días— y
depende solo de DON, que abre 16 veces al año. **El Oro operará una vez cada 23 días.**

## Lo que también se descartó

- **Acelerar el filtro de régimen** (EMA 50/100/150 en vez de 200) para desbloquear Bitcoin, que estaba
  4,1 % bajo su EMA200: **cero operaciones extra**. Quien rompe el máximo de 200 velas ya está sobre
  cualquier media por construcción, así que el filtro casi nunca rechaza nada.
- **Temporalidades rápidas en el Oro**: M30 da 53 ops/año frente a 16, pero cae al **percentil 70**
  contra el azar (61 con canal 150). Lo que se gana en frecuencia se pierde entero en calidad.

## Cómo se revierte

`UMBRAL_CONSENSO_<SIMBOLO>` en el `.env`, y reactivar el consenso en
`research/instrumentos/despliegue.json`.
