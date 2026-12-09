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

**Medido después de desplegar** (9-dic, 10 años, 58.648 velas, costes reales):

| umbral | Oro: n · PF · total · caída | Nasdaq: n · PF · total · caída |
|---|---|---|
| 70 | 105 · 1,03 · **+2,4 R** · 13,7 R | 100 · 0,80 · −15,3 R · 25,3 R |
| 60 | 183 · 0,91 · −11,1 R · 19,0 R | 194 · 0,72 · −42,1 R · 48,8 R |
| 50 | 1.095 · 0,96 · −29,1 R · 124,1 R | 1.212 · 0,62 · −369,5 R · 373,5 R |
| **35-45** | **1.527 · 0,89 · −123,5 R · 182,7 R** | **1.651 · 0,65 · −457,3 R · 459,2 R** |

Dos cosas que este cuadro enseña y que no se sabían antes:

1. **35, 40 y 45 dan exactamente el mismo resultado.** Por debajo de 50 el umbral deja de filtrar: todas
   las señales pasan igual. No existe «bajar un poco» — se baja del todo o no se baja.
2. **El salto de 50 a 35 cuadruplica la pérdida en Oro** (−29,1 → −123,5 R) y **multiplica por 1,5 la
   caída máxima** (124,1 → 182,7 R). En Nasdaq la caída llega a 459,2 R.

En dinero sobre diez años y a 0,10 % por operación (1 R ≈ 82 USD): Oro −10.100 USD con caída de
15.000; Nasdaq −37.500 USD con caída de 37.700. A cambio de ~150 operaciones al año por instrumento.

No hay dato que respalde este despliegue; hay dato que lo desaconseja. Se hace igualmente, por petición
expresa y en demo.

## Lo que cuesta

Dinero, y ya no es extrapolación: **−123,5 R en Oro y −457,3 R en Nasdaq** sobre diez años, con caídas
máximas de 182,7 y 459,2 R. Peor de lo que se había extrapolado al decidirlo.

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
