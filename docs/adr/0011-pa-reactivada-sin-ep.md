# ADR-0011 · PA vuelve a operar, sin el patrón EP

**Estado:** aceptada (9-dic-2026) · **Grado:** D (se opera a sabiendas de que no tiene ventaja)
**Sustituye a:** [ADR-0006](0006-pa-apagada.md)

## Contexto

[ADR-0006](0006-pa-apagada.md) apagó PA el 9-dic al medir que 20 de 20 operaciones fueron ventas
mientras Bitcoin subía (t −12,53 sobre 5.221 operaciones). Ese mismo día:

- Otra sesión la reactivó por la política del usuario «todo en ambiente real, nada en sombra», añadiendo
  el interruptor `VIGILANCIA_CORTA`.
- El usuario pidió explícitamente **varias operaciones al día**, tras comprobar que solo con DON la Mesa
  pasaba días quieta ([ADR-0010](0010-frecuencia-diaria-no-alcanzable.md)).

## Decisión

PA opera, pero **con tres patrones en vez de cuatro: RR, BL e IB. Se quita EP.**

## Evidencia

Los cuatro patrones no son iguales. EP es el peor en backtest **y** en vivo, y además el que más opera:

| patrón | PF | exp R | t | ops/día | en vivo (5 días) |
|---|---|---|---|---|---|
| IB | 0,82 | −0,096R | −2,11 | 1,63 | −10,42 USD · 50 % |
| BL | 0,71 | −0,169R | −4,36 | 2,24 | **+179,28 USD · 71 %** |
| RR | 0,69 | −0,186R | −3,67 | 1,38 | −59,77 USD · 33 % |
| **EP** | **0,57** | **−0,273R** | **−6,91** | **2,30** | **−413,01 USD · 12 %** |

**Sin EP las otras 14 operaciones en vivo suman +109,09 USD; con EP el total es −303,92.** Un solo
patrón se comía todo el resultado, y las dos mediciones independientes coinciden en señalarlo.

Quedan **~5,25 operaciones al día**, que es lo que se pidió.

## Lo que cuesta

**Quitar EP no hace rentable a PA.** Los tres que quedan siguen con expectativa negativa en backtest
(PF 0,69-0,82). Lo que se consigue es reducir el daño aproximadamente a la mitad conservando la
actividad.

Se opera **a sabiendas**: es una decisión de grado D, tomada por una razón que no es la ventaja
—ver movimiento en la cuenta demo— y no por una medición que la respalde. Queda escrito para que nadie
la confunda con una estrategia validada.

La única familia con ventaja medida sigue siendo DON ([ADR-0001](0001-don-pasa-a-activa.md)).

## Cómo se revierte

`research/pa/despliegue.json` → `"estado": "SOLO_ANALIZA"`. Y para devolver EP, añadirlo a `patrones`
—aunque las dos mediciones dicen que no.
