# ADR-0031 · DON, MOM y ORB arriesgan menos con el activo agitado

**Estado:** propuesta (29-dic-2026) · **Grado:** B — percentil 99 y réplica parcial, pero no funciona en índices

## Contexto

De ocho ideas sacadas de `goldmansachs/gs-quant`, solo una aguantó: ajustar el tamaño a la volatilidad diaria. El stop en ATR H1 ya
corrige el tamaño, pero no el hecho de que las rupturas con el activo agitado rinden mucho menos.

## Decisión

Riesgo × (volatilidad normal / volatilidad de ayer), **entre 0,5 y 1**. Nunca sube el riesgo. Volatilidad exponencial diaria (β 0,94);
«normal» es su mediana de 252 días. Solo en las familias medidas: DON, MOM y ORB. Va en `mesa/volatilidad.py`, en pandas:
**gs-quant no entra como dependencia** (486 MB instalado). Si faltan velas o si el lote mínimo no permite recortar, se opera como antes.

## Evidencia

H1 real de XM, neto de spread y swap (`research/gs_quant_20261229`):

| | Calma | Agitado | t | Sharpe | Caída |
|---|---:|---:|---:|---|---|
| Seis activas (donde se eligió) | +0,38 R | +0,04 R | 3,4 | 1,34 → 1,41 | 58,9 → 55,5 R |
| Seis que no se usaron para elegir | +0,16 R | -0,09 R | 3,3 | 0,37 → 0,47 | — |

Percentil 99,0 contra los mismos pesos desplazados en el tiempo. El R total queda igual (803 → 805) con un 8 % menos de riesgo.

## Lo que cuesta

- **La mejora es pequeña** (intervalo del 90 %: de +0,01 a +0,11 de Sharpe), y en R/caída el percentil es solo 83.
- **La regla original no pasó.** Subir y bajar el tamaño empeoraba la caída de 2013-2020; «solo recortar» se eligió después de mirar.
- **La réplica no es del todo independiente:** cuatro de las seis comparten activo con las originales.
- **En índices ocurre lo contrario:** US100Cash y US500Cash rinden más agitados. No se excluyen para no trocear a posteriori.
- **Con 10.000 USD no hace casi nada:** el lote mínimo lo anula (cambia el 6 % de las órdenes). Con 50.000 o más, sí.

## Cómo se revierte

`VOL_RECORTE=0` en el `.env`.
