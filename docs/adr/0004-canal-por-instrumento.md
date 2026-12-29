# ADR-0004 · Canal Donchian por instrumento

**Estado:** aceptada (8-dic-2026, corregida el 9-dic) · **Grado:** B

## Contexto

El usuario pidió más operaciones. Acortar el canal de 200 a 150 daba +13 % de operaciones y +44 R de
total, y el agregado contra el azar salía en 96 %.

## Decisión

Canal **150 en US100Cash y ETHUSD**, **200 en GOLD y BTCUSD**. `params_por_simbolo` en el despliegue.

## Evidencia

El agregado del 96 % era **una media que tapaba la diferencia**. Por instrumento, a canal 150 GOLD caía
al percentil 91 y BTCUSD al 93, por debajo del listón de 95.

Percentiles **remedidos el 9-dic** (3 semillas × 400 carteras), con el canal que usa cada uno:

| | canal | percentil | grado |
|---|---|---|---|
| ETHUSD | 150 | 99,4 % | A |
| US100Cash | 150 | 98,2 % | A |
| BTCUSD | 200 | 95,8 % | B (al filo) |
| **GOLD** | 200 | **91,9 %** | **B** |

Reproducible: `research/montecarlo/frecuencia.py`.

## Lo que cuesta

**GOLD no alcanza 95 en ningún canal** (91,0 a 150 · 91,9 a 200). Su ventaja sobre simplemente estar
largo en tendencia es *probable* —t +2,89 sobre 403 ops, PF 1,70— pero **no inequívoca**. Se mantiene
operando y queda marcado como B.

## La corrección del 9-dic

Los percentiles de canal 200 figuraban como **100 %** y venían heredados de ejecuciones antiguas. Al
remedirlos dieron 95,8 y 91,9. Una auditoría los había repetido **leyendo el JSON en vez de medir**.

Desde entonces: cada percentil guardado lleva `percentil_medido` con fecha, una prueba lo exige, y
`scripts/auditoria.py` tiene un bloque que **remide**. Ver [PUNTOS-EN-COMUN](../PUNTOS-EN-COMUN.md#los-valores-heredados-mienten).

## Cómo se revierte

Vaciar `params_por_simbolo` en `research/don/despliegue.json`.
