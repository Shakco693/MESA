# ADR-0015 · La geometría del consenso: SL 2,5 ATR y TP 4,5 ATR

**Estado:** aceptada (10-dic-2026) · **Grado:** B (mejora medida, pero la familia sigue sin ventaja)

## Contexto

El usuario pidió auditar las pérdidas: «¿perseguiste el precio? ¿entraste mal? ¿qué falló?».

**No fue la entrada.** Las 18 entradas de la madrugada tenían `edad 0,3-1,0 min` y `movimiento
+0,00 ATR`: entraron al nacer la señal, sin que el precio se hubiera movido. Los filtros anti-tardía y
anti-persecución funcionaron.

**Tampoco la dirección.** Las 18 fueron VENTA y los cuatro mercados bajaron: Bitcoin −4,32 %,
Ethereum −2,49 %, Oro −1,84 %, Nasdaq −1,14 %.

Y aun así Oro perdió 251,08 USD y Nasdaq 157,62. Las ocho se cerraron **por stop entre las 07:20 y las
08:37** —un pico adverso común— y después el mercado hizo lo que la señal predecía:

| | llegó tras sacarnos |
|---|---|
| GOLD 00:00 | **+1,22 R** |
| GOLD 03:00 | +0,99 R |
| US100Cash 01:00 | +0,82 R |
| las otras cinco | +0,61 a +0,79 R |

Ninguna alcanzó su TP, que estaba a 2 R. **El stop estaba dentro del ruido y el objetivo fuera de
alcance.**

## Decisión

`SL_ATR, TP_ATR = 2.5, 4.5` (antes 1,5 / 3,0). R:R pasa de 2,00 a 1,80.

## Evidencia

Barrido de 16 combinaciones sobre 10 años (`research/consenso/geometria.py`):

| SL / TP | R:R | Oro: total · caída | Nasdaq: total · caída |
|---|---|---|---|
| **1,5 / 3,0** (antes) | 2,00 | **−237,5 R · 264,6** | **−742,0 R · 747,0** |
| 2,0 / 4,5 | 2,25 | −83,4 R · 118,8 | −334,0 R · 352,6 |
| **2,5 / 4,5** (nueva) | **1,80** | **−82,9 R · 106,6** | **−253,5 R · 260,2** |
| 3,0 / 4,5 | 1,50 | −72,3 R · 88,3 | −186,1 R · 188,8 |

El patrón es **monótono en los dos instrumentos**: cuanto más ancho el stop, mejor. Confirma el
diagnóstico de la auditoría.

Mejora conjunta: de **−979,5 R a −336,4 R**, y la caída máxima de ~1.010 R a ~367 R.

## Por qué no se usa 3,0 / 4,5, que es la mejor

Su R:R teórico es **exactamente 1,50**, y el Escéptico veta cuando el R:R **efectivo** —que resta el
spread de los dos lados— cae por debajo de `min_rr = 1,5`. Se vetaría **siempre** y el consenso dejaría
de operar por completo.

2,5 / 4,5 da 1,80 y deja margen. Hay una prueba que impide volver a ponerla sin darse cuenta.

## Lo que cuesta

Menos operaciones: de 2.311 a 1.243 en Oro y de 2.564 a 1.377 en Nasdaq, casi la mitad. Un stop más
ancho también significa **lote más pequeño** para el mismo riesgo, así que cada acierto renta menos en
términos absolutos aunque el R sea el mismo.

## Lo que NO arregla

**Ninguna de las 16 geometrías hace rentable al consenso.** Todas tienen PF por debajo de 1 (la nueva:
0,90 en Oro, 0,75 en Nasdaq). Esto hace que pierda **tres veces menos**, no que gane.

El problema de fondo sigue siendo la falta de ventaja a umbral 35
([ADR-0012](0012-suelo-del-consenso-bajado.md)), y la palanca para eso es el umbral, no la geometría.

## Cómo se revierte

`SL_ATR, TP_ATR = 1.5, 3.0` en `mesa/consenso.py`.
