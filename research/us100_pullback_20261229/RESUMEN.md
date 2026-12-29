# US100 PULLBACK_M15 — pérdida 29-dic-2026 y filtros (generado 29-dic ~04:30 UTC-6)

Operación: MESA #659234932 US100Cash COMPRA 1.0, AGIL PULLBACK_M15 [ESTANDAR | TRANSICION], conf 78.
Señal de la vela M15 08:00 UTC (02:00 UTC-6), ejecutada 08:15:30 UTC con entrada de señal 27958.05 y fill 27961.08. SL 27849.24 (1.5×ATR H1 74.6), TP 12R. Cerró en SL a las 03:50 UTC-6 con −$112.28 (−1R).

## Causa raíz
- No persiguió el precio: la vela señal cerró en 27962.43 con la EMA20 M15 en 27956.50 (+0.20 ATR M15), y el fill quedó 3 pts sobre la señal.
- Horario: el bloque asiático de US100 NO aplica a las compras PULLBACK, que ya están desbloqueadas de 03 a 07 UTC. Las 08:15 UTC coinciden con la apertura de Londres y Frankfurt (08:00 UTC), no es pre-Londres.
- D1: MESA tenía tend_d1 = 0 (neutro) y tend_h4 = +1. El veto H4/D1 en contra ya aplica a AGIL (runner.veta_tendencia). En el laboratorio no hay ningún PB elegible con D1 en contra.
- EXPERIMENTAL es solo la etiqueta de toda la familia AGIL (riesgo ESTANDAR 0.15%); no es una causa.
- Causa real: la tendencia H1 se estaba agotando. El ADX H1 bajó de 33 (28-dic 13:00 UTC) a 16.7 en la entrada, contra 18.6 cuatro horas antes. El ATR H1 se contrajo de 98 a 75. El precio llevaba unas 5 h en un rango de 27,938 a 27,997, y la vela previa (01:45 UTC-6) rompió el piso del rango con 1.2 ATR. El "pullback" fue un rebote dentro de un rango que estaba techando. Con la apertura europea se rompió el rango a la baja (vela de las 03:00 UTC-6, 2.26 ATR) y no volvió.

## Backtest (lab MESA AGIL réplica de producción: /workspace/cierre_positivo lab2 + /workspace/mesa_blocks hist.pkl; salida PROD BE 2R/+0.15, trail 5 ATR H1, TP 12R; spread ×1.5; 60/40 IS/OOS; M15 2024-01 → 2026-12-10)
Ver bt_filters.txt (todos los filtros, US100 / cartera / generalización por símbolo) y sens.txt (sensibilidad del filtro ADX y semestres).

US100 BASE: IS n151 PF1.45 R+42.6 verdes 41.7% gol 30 | OOS n105 PF1.12 R+8.6 verdes 36.0% gol 17

Recomendado: solo US100, compras PULLBACK_M15 bloqueadas si ADX H1 < 20 y ADX < ADX de 4 velas H1 antes.
IS n143 PF1.50 R+45.5 verdes 40.7% gol 29 | OOS n102 PF1.18 R+11.9 verdes 38.4% gol 17. Quita 29 IS / 12 OOS (10 / 4 ganadoras, 6 / 1 golazos, pero sus huecos los ocupan otras: los golazos totales pasan de 30 a 29 y de 17 a 17).
Cartera: R +112.4 → +115.2 IS y +132.3 → +135.6 OOS; golazos/día 0.243 → 0.241 IS y 0.269 = 0.269 OOS.
Las 9 variantes probadas (ADX < 18/20/22, caída vs 2/4/6 h) mejoran tanto IS como OOS; es una meseta robusta. No generaliza: en GOLD, OOS baja de R+63 a R+47, así que queda solo para US100.
Comprobación en vivo: bloquea la compra del 29-dic (ADX 16.68 vs 18.55) y deja pasar las compras del 24-dic y del 28-dic (ADX 32–38).

## Extender el bloqueo de US100 hasta Londres (pedido 29-dic 03:57 UTC-6)
Contexto en vivo: 7 compras PB en US100 (+$418, 5 ganadoras, un golazo de +$420); las 2 entradas antes de Londres perdieron (muestra de solo 2).
Backtest (london.py / london.txt), US100 IS | OOS:
- BASE: R+42.6 PF1.45 gol30 | R+8.6 PF1.12 gol17
- Bloquear PB de 08:00 a 08:59 UTC: R+42.9 | R+8.6 (neutro; quita 5 + 1 operaciones)
- Bloquear PB de 03 a 08 UTC (hasta las 03:00 UTC-6): R+41.8 gol30 | R+1.2 PF1.02 gol16 (quita 3 golazos OOS; 2025b de −1.1 a −10.9)
- Bloquear hasta 08:00 hora de Londres: R+39.8 | R+6.8
- Bloquear hasta 09:00 hora de Londres: R+43.8 | R+1.2
- Bloquear solo los primeros 30 min tras Londres: R+44.6 | R+6.9
- ADX H1 < 20 y cayendo vs 4 h (recomendado): R+45.5 | R+11.9
- Bloqueo 03 a 08 UTC + ADX: R+44.9 | R+7.6
Conclusión: extender el bloqueo hasta Londres empeora el OOS y quita golazos. No se recomienda. El filtro ADX ya bloquea la entrada del 29-dic.
