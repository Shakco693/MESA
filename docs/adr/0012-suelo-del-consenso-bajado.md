# ADR-0012 · El suelo del consenso baja de 50/25 a 35/15

**Estado:** aceptada (9-dic-2026) · **Grado:** D (se opera a sabiendas de que no tiene ventaja)

## Contexto

El usuario quiere **ver a los agentes abrir operaciones**. Con el suelo en 50/25 no disparaban: las
puntuaciones del día pedían umbrales de 35-45 y márgenes de 15-25, por debajo de lo que el `.env` podía
configurar.

El suelo existía precisamente para impedir esto. Es una decisión suya, repetida y explícita, y se toma
en cuenta demo.

## Decisión

`SUELO_UMBRAL_CONSENSO, SUELO_MARGEN_CONSENSO = 35, 15`, y por instrumento:

| | umbral | margen | antes |
|---|---|---|---|
| US100Cash | 35 | 25 | 55 / 35 |
| GOLD | 45 | 15 | 60 / 40 |
| ETHUSD | 35 | 25 | 70 / 45 (global) |
| BTCUSD | **70** | **45** | sin cambios |

Con esto, tres de los cuatro disparaban en el momento de aplicarlo: Nasdaq VENTA conf 45, Oro VENTA
conf 45, Ethereum VENTA conf 35.

## Evidencia — y va en contra

El backtest dice que bajar el umbral **empeora de forma monótona**:

| umbral | Oro (10 años) | Bitcoin (7,7 años) |
|---|---|---|
| 70 | +2,4 R | −13,9 R |
| 60 | −11,1 R | −45,4 R |
| 55 | −20,0 R | −250,0 R |
| 50 | −29,1 R | −283,2 R |

**35 y 45 están por debajo del nivel más bajo medido.** No hay dato que respalde este despliegue; hay
dato que lo desaconseja. Se hace igualmente, por petición expresa y en demo.

## Lo que cuesta

Dinero, según todo lo medido. La extrapolación de la tendencia sugiere que el Oro a umbral 45 pierde
más de los 29,1 R que pierde a 50.

Lo que se gana es **visibilidad**: ver a los seis agentes producir señales y poder juzgar su trabajo en
vivo, que es lo que el usuario pidió.

## Lo que esto NO arregla

**Bitcoin sigue sin poder disparar por consenso.** Puntuaba 10 compra / 10 venta: un empate exacto no
tiene lado ganador y ningún umbral lo cambia. Está además en `SIN_AJUSTE_CONSENSO`, así que usa 70/45
siempre. Para Bitcoin las vías son PA ([ADR-0011](0011-pa-reactivada-sin-ep.md)) y DON.

## El suelo sigue existiendo

Bajó, no desapareció. Una prueba exige que `SUELO_UMBRAL_CONSENSO > 0`: el `.env` nunca podrá dejar el
consenso sin listón.

## Cómo se revierte

`SUELO_UMBRAL_CONSENSO, SUELO_MARGEN_CONSENSO = 50, 25` en `mesa/config.py`, y devolver los umbrales
del `.env` a 55/35 (US100Cash) y 60/40 (GOLD), quitando los de ETHUSD.
