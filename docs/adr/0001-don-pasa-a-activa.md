# ADR-0001 · DON pasa a ACTIVA

**Estado:** aceptada (8-dic-2026) · **Grado:** A

## Contexto

DON —ruptura del canal Donchian con filtro de régimen EMA200, solo compras y trailing ATR— nació como
EXPERIMENTAL: tenía superada la prueba contra el azar pero le faltaba lo que de verdad decide si una
estrategia se puede operar. Tres preguntas sin responder: ¿la ventaja sigue viva?, ¿cuánto se puede
llegar a perder?, ¿depende de haber acertado los parámetros?

## Decisión

Promoverla a ACTIVA **sin subir el riesgo**, que se queda en 0,10 % por operación.

## Evidencia

- **Walk-forward** por bloques de 3 años sobre 24 años: **6 de 6 bloques positivos**, 2026 incluido (+0,55 R).
- **Monte Carlo por bloques** de 10 operaciones, que conserva las rachas: caída de cartera p95 **55,5 R**,
  p99 **66,9 R**. Al 0,10 % son 5,6 % y 6,7 % de la cuenta. Probabilidad de acabar en pérdida: **0,0 %**.
- **Diversificación medida**: 108,8 R de caídas individuales se quedan en **39,7 R** juntas.
- **Deslizamiento**: con 4× lo que desliza el bróker sigue en +0,47 R.
- **Parámetros**: 25 de 25 celdas positivas. 200/6 está en medio de una meseta, no en un pico.
- Cartera: 1.301 ops · PF 1,75 · **t +5,98**.

Reproducible: `research/montecarlo/{riesgo,confirmar}.py`.

## Lo que cuesta

La promoción es de confianza, no de tamaño: **no se gana ni un euro más** por hacerla. Lo que cambia es
que deja de necesitar justificación cada vez que abre. El riesgo real sigue acotado por el 0,10 %.

Y DON solo compra: en mercado bajista **no opera**. El 11 % del tiempo los cuatro instrumentos están
bajo su EMA200 a la vez y la Mesa se queda quieta. Eso es el diseño, no un fallo.

## Cómo se revierte

`research/don/despliegue.json` → `"estado": "EXPERIMENTAL"`. Nada más depende de ello.
