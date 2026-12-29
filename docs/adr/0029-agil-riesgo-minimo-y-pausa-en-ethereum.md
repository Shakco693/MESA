# ADR-0029 · AGIL baja al riesgo mínimo y se pausa en ETHUSD

**Estado:** aceptada (29-dic-2026) · **Grado:** C — ningún activo llega a t 2

## Contexto

AGIL hace la mayoría de las operaciones reales y era la familia que más arriesgaba: 0,15 % en señales normales y 0,25 % en las A+,
frente al 0,10 % de DON, que sí tiene evidencia.

## Decisión

Reglas fijadas antes de medir: pausar con 300 o más operaciones y ganancia neta ≤ 0; riesgo normal solo con t ≥ 2 y percentil ≥ 95; el
resto, riesgo mínimo. Al aplicarlas:

- **ETHUSD: pausada.** Las posiciones abiertas se siguen gestionando.
- **BTCUSD, GOLD (con SWEEP) y US100Cash: 0,10 % como máximo**, también en A+ y aunque el `.env` pida más.

## Evidencia

Señales del código de producción, neto de spread y swap (`research/revision_20261229`, `agil_*.py` y `sweep_*.py`):

| Activo | Periodo | n | PF | R total | t | Percentil azar |
|---|---|---:|---:|---:|---:|---:|
| ETHUSD | dic-21 a nov-26 | 789 | 1,00 | −1 | −0,02 | 98 |
| BTCUSD | dic-21 a nov-26 | 769 | 1,12 | +67 | 0,93 | 95 |
| GOLD | jun-25 a oct-26 | 151 | 1,63 | +63 | 1,88 | 92 |
| US100Cash | jun-25 a oct-26 | 116 | 1,01 | +1 | 0,04 | 76 |
| GOLD, SWEEP | jun-25 a oct-26 | 72 | 1,02 | +1 | 0,06 | — |

**A+ frente a normales:** +0,317 R (n 194) y +0,042 R (n 1.631); t de la diferencia 1,25. En GOLD y US100Cash las A+ perdieron
12,7 R en 18 operaciones. No justifica arriesgar un 67 % más.

**Descartado** por no mejorar 2021-23 y 2024-26 a la vez en BTCUSD y ETHUSD: solo PULLBACK, ADX H1 ≥ 25, y spread ≤ 10 % del stop.

## Lo que cuesta

Se renuncia a ganancia si AGIL funciona: con el riesgo anterior, los cuatro activos habrían dado +11,5 % al año desde jun-2025
con 6,9 % de caída, frente a +5,7 % con 3,4 %. ETHUSD ganó 27 R en 2024-26 después de perder 28 R en 2021-23. Y las A+ de ETHUSD
suman +29 R (t 1,05): es una pista vista a posteriori, no una razón para operarlas.
GOLD y US100Cash solo tienen 17 meses de velas M15. Con el histórico M15 completo de XM hay que repetirlo.

## Cómo se revierte

`AGIL_SIMBOLOS_DESACTIVADOS` en `runner.py` y `RIESGO_MAX_PCT` en `estrategia_agil.py`. Para subir el riesgo de un activo: t ≥ 2 y percentil ≥ 95.
