# ADR-0002 · El universo se cierra en cuatro instrumentos

**Estado:** aceptada (8-dic-2026) · **Grado:** A

## Contexto

La diversificación está medida: 108,8 R de caídas sueltas se quedan en 39,7 R de cartera. El camino
obvio para mejorar era aplicar la misma regla validada a más mercados — no hace falta descubrir nada y
no hay riesgo de sobreajuste.

## Decisión

**No se añade ningún instrumento.** El universo queda en BTCUSD, GOLD, US100Cash y ETHUSD.

## Evidencia

14 candidatos con 15-24 años de historia del bróker. Solo JP225Cash pasó el filtro absoluto
(R +0,389 · t +2,27 · percentil 95), y **no sobrevive al control de falsos positivos**: Benjamini-Hochberg
con q = 0,10 le pide p ≤ 0,029 y tiene 0,05. Con 14 pruebas al 5 % se esperan 0,7 aciertos por azar.

Aunque se ignorara la estadística, **diluía** la cartera: R medio +0,607 → +0,559 con la misma caída.

### El hallazgo que vale más que la decisión

**LTCUSD queda en el percentil 98 contra el azar y pierde 1,195 R por operación**, con 422 R de caída.
BCHUSD: percentil 100 con R medio −0,006.

No es contradicción. El percentil pregunta «¿bate a entradas al azar *en este activo*?», y en uno que
cae sin parar las compras al azar pierden aún más (−1,913 R en LTCUSD). **Batir una referencia peor no
es tener ventaja.** Por eso el filtro exige las tres cosas: percentil ≥95 **y** R > 0 **y** t ≥ 2.

Reproducible: `research/montecarlo/universo.py`.

## Lo que cuesta

Menos operaciones. Con cuatro instrumentos DON abre ~97 al año, una cada 3,8 días de media, y el 11 %
del tiempo ninguna. Un universo mayor habría dado más actividad — pero sin ventaja.

*Nota técnica:* el terminal rechaza peticiones de más de ~20.000 velas con «Invalid params» y devuelve
cero, no un error. El primer intento concluyó por eso que no había historia.

## Cómo se revierte

Añadir el símbolo a `SIMBOLOS` del `.env` y a `research/don/despliegue.json`. Antes, pasarlo por
`research/montecarlo/universo.py` y exigir los tres filtros.
