# Investigación ORO (GOLD, XM) — protocolo pre-registrado

Fecha de registro: 2026-12-06, ANTES de ejecutar ninguna simulación de las familias nuevas.
Pedido del usuario: "empieza la investigación por instrumento, primero el oro".

## Datos
- `data/gold_h1_multi.csv`: velas H1 BID de XM, 2016-10-04 .. 2026-12-04 (60 000 velas), hora servidor (EET).
- D1 y H4 se construyen re-muestreando H1 por día/4 h de servidor (el día de XM cierra con NY).

## Costes (fijos, conservadores)
- Spread 0,53 (= mayor entre la mediana histórica y el actual) + deslizamiento 0,10 en cada entrada y en cada salida por stop.
- Swap actual XM: largo −0,7475 de precio por noche (miércoles ×3); corto: **0** (no se acredita el swap positivo).
- Si SL y TP caen en la misma vela H1: se asume SL. Gaps: se sale a la apertura si salta el stop.
- Decisión al cierre de vela; entrada a la apertura de la siguiente vela H1.

## Muestras
- **IS (diseño/selección)**: 2016-10 .. 2022-12-31.
- **OOS (una sola mirada)**: 2023-01-01 .. 2026-12-04. Solo se mira para candidatos que aprueben IS.

## Candidatos (parámetros FIJOS, clásicos, sin optimizar; largo y corto simétricos)
- **F0 control** — producción actual: cruce EMA20/80 H4, SL 1,5 ATR H4, TP 3 ATR H4.
- **F1 Donchian D1 (tortuga)** — entra al romper el máximo/mínimo de 20 días; sale al romper el canal contrario de 10 días; stop inicial 2 ATR(20) D1.
- **F2 Tendencia D1 + chandelier** — EMA50 > EMA200 D1 → largo (al revés corto) al cierre del día en que cambia el régimen o al iniciar; stop chandelier 3 ATR(22) D1 desde el extremo; reentrada en la dirección del régimen tras salir si el cierre hace nuevo máximo/mínimo de 20 días.
- **F3 Retroceso H4 (RSI2)** — régimen por EMA200 H4; largo si close > EMA200 y RSI(2) < 10; corto si close < EMA200 y RSI(2) > 90; sale cuando el cierre cruza la SMA5 o a las 10 velas H4; stop 2 ATR(14) H4.
- **F4 Reversión D1 (RSI2)** — igual que F3 pero en D1 con SMA200 D1; salida por SMA5 o 10 días; stop 2,5 ATR(14) D1.
- **F5 Ruptura del rango asiático** — rango 01:00–08:59 servidor; de 09:00 a 13:59 entra al romper máximo (largo) o mínimo (corto), una operación por día; SL en el lado contrario del rango; el día se descarta si el rango > 2 ATR(14) D1 o < 0,25 ATR(14) D1; TP 1,5 R; cierre forzado 22:00 servidor.

Se publican los resultados de TODOS los candidatos, aprueben o no.

## Criterio de aprobación (todos obligatorios)
IS:
1. ≥ 60 operaciones.
2. PF ≥ 1,20 y R medio > 0 con t-estadístico ≥ 2,3 (corrección por 5 candidatos nuevos ≈ Bonferroni, p unilateral ≈ 0,01).
3. R medio ≥ 0 en los años IS en que el oro bajó o quedó plano (|variación anual| < 5 % o negativa): evita "solo funciona porque el oro sube".
4. Vecindad: con TODOS los periodos ×0,75 y ×1,25, PF IS ≥ 1,0 en ambos.
5. Costes ×1,5: PF IS ≥ 1,05.
OOS (una mirada):
6. PF ≥ 1,15, R medio > 0, máx. drawdown ≤ 20 R.
7. Se informa largo vs corto por separado; si todo el beneficio OOS viene solo de largos, se marca "dependiente del rally".

Si varios aprueban: se elige el de mayor t IS (no OOS). Si ninguno aprueba: el oro NO opera en la mesa (solo analiza) hasta tener otra hipótesis pre-registrada.
