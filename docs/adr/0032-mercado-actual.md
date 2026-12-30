# ADR-0032 · Mercado actual: dos estrategias por activo y LH apagada

**Estado:** propuesta (29-dic-2026) · **Grado:** B — mejora los dos tramos de 2024-26, pero es una sola ventana de tres años

## Contexto

Se pidió decidir con el mercado de hoy y aprovechar más señales. Se midió todo lo que abre y todo lo pausado entre ene-2024 y dic-2026,
con las reglas escritas antes ([protocolo](../../research/mercado_actual_20261229/PROTOCOLO.md)).

## Decisión

1. **Caben dos posiciones de la Mesa por activo** si son de estrategias distintas (DON, DIA, AGIL, MOM, ORB) y van en la misma dirección.
   Solo en demo. Siguen igual: 0,10 % por operación, 0,75 % de riesgo abierto en la cuenta, dos criptos y el bloqueo con otros bots.
2. **LH pasa a SOMBRA.** Su evidencia miraba el futuro, en vivo da cero señales y su objetivo de 1 R nunca pasaba el mínimo de 1,5 R.
3. **El CI rechaza** una estrategia anunciada como operativa cuyo objetivo no llegue al mínimo.
4. **No cambia nada más:** todo lo que abre gana en la ventana y ninguna pausada cumple para volver.

## Evidencia

| Por activo | Ops | 2024-25: Sharpe · R/caída | 2026: Sharpe · R/caída | R | Caída |
|---|---:|---|---|---:|---:|
| 1 (hasta hoy) | 1.396 | 1,65 · 5,6 | 1,81 · 4,0 | +262 | 31 |
| **2** | 2.025 | **2,02 · 6,4** | **2,17 · 5,2** | **+444** | **46** |
| 3 | 2.182 | 2,03 · 6,3 | 2,35 · 5,3 | +503 | 50 |

P(no mejora) = 0,027 en remuestreo pareado por meses. Se elige la variante menos laxa que cumple.

## Lo que cuesta

- **La caída máxima sube de 3,1 % a 4,6 %** de la cuenta, y puede haber 0,20 % en riesgo en un mismo activo.
- La hipótesis nació de ver cuánto costaban los bloqueos en estos mismos datos: el valor real será menor.
- Es una simulación: no incluye rachas, pausas diarias ni posiciones de otros bots, que bloquearán parte de las entradas.
- F2 y SWEEP no están en la simulación conjunta.

## Para que funcione

`MAX_POSICIONES` es otro tope por activo y manda sobre este. Si el `.env` lo tiene en 1, **no cambia nada**: hay que ponerlo en 2, en 0 o
quitarlo. La cuenta tiene que ser de tipo *hedging* (la demo de XM lo es); si no, se queda en una por activo.

## Cómo se revierte

`MAX_POSICIONES_POR_SIMBOLO=1` en el `.env`. LH: `estado` en `research/lh/despliegue.json`, con una medición nueva que no mire el futuro.
