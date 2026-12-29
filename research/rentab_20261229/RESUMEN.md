# Rentabilidad MESA con historial MT5 — 29-dic-2026 (UTC-6)

Fuente de velas: historial M15/H1 de XM exportado (midas/*.csv, feb-2024 a 10-dic-2026) + laboratorio fiel a producción
(/workspace/mesa_blocks + /workspace/cierre_positivo, salida h1_golazo: BE +2R lock 0.15R, trail 5 ATR H1, TP 12R; tope diario,
pausa por pérdidas por símbolo, candado anti-cobertura, riesgo 0.15% / 0.25% A+). IS = feb-2024 a oct-2025, OOS = oct-2025 a 10-dic-2026.
Scripts en esta carpeta (se ejecutaron en el box del asistente; rutas /workspace/...).

## AGIL (85% de las operaciones reales)
Cartera base: IS n=938 PF 1.18 R +112.4 $+18,433 verdes 31.9% golazos/día 0.243 | OOS n=620 PF 1.33 R +132.3 $+15,039 verdes 37.4% golazos/día 0.269 (~1.5 ops/día).

| símbolo × patrón | IS n / PF / R / $ | OOS n / PF / R / $ |
|---|---|---|
| BTC PULLBACK | 179 / 1.16 / +20.6 / +2,870 | 114 / 0.77 / -18.6 / -2,504 |
| BTC RUPTURA | 49 / 0.54 / -16.2 / -1,848 | 42 / 2.25 / +29.9 / +3,423 |
| BTC GIRO | 54 / 1.28 / +9.5 / +1,164 | 33 / 2.33 / +23.9 / +2,930 |
| ETH PULLBACK | 169 / 1.10 / +12.3 / +2,834 | 119 / 1.17 / +13.3 / +1,960 |
| ETH RUPTURA | 103 / 0.58 / -32.3 / -4,118 | 47 / 1.47 / +12.9 / +1,583 |
| ETH GIRO | 29 / 2.03 / +21.6 / +2,645 | 31 / 0.95 / -1.1 / -132 |
| GOLD PULLBACK | 204 / 1.40 / +54.2 / +9,110 | 129 / 1.76 / +63.4 / +7,114 |
| US100 PULLBACK | 116 / 1.46 / +33.7 / +4,628 | 66 / 1.29 / +13.2 / +1,477 |
| US100 GIRO | 35 / 1.39 / +8.9 / +1,149 | 39 / 0.81 / -4.6 / -812 |
Ninguna combinación es negativa en IS y OOS a la vez → no se desactiva ninguna.

Filtros probados en la cartera completa (sustitución de turnos incluida), ninguno mejora IS y OOS de forma material:
- Asia 18:00-01:59 UTC-6 (todos): IS R 98.4 (-14) / OOS 146.8 (+14) → contradictorio. Por símbolo también mixto.
- Pre-Londres 00:00-01:59 UTC-6: todos IS +10.9R / OOS +0.7R; ETH sola IS +7.8R / OOS +1.9R, pero corriendo una vela (06-07 UTC por apertura) OOS empeora (-7.8R) → frágil, no se aplica.
- Primera hora tras la pausa (02:00 UTC-6): IS -5.1R / OOS -14.1R.
- Persecución (extensión > 1.0/1.3/1.6 ATR M15 de EMA20): todas bajan R.
- H1 50/200 en contra (tend_h1 de MESA), todos/cripto/ventas/por símbolo: neutras o negativas (ETH contra H1 suma +16R IS).
- Cierre H1 vs EMA20: negativo. Pausa por pérdida 1 en ETH: IS -17.8R.
- Salidas (504+216 combinaciones del 28-dic): ninguna robusta. Parcial 50% a +2R: verdes 46.6%/52.1% y golazos/día 0.47/0.53, pero $ IS +6,621 (vs +18,433) y OOS +9,711 (vs +15,039) → decisión del usuario.

## Reconciliación con las 30 operaciones AGIL reales (22-29 dic)
Real: R -5.4, acierto 47%, ganancia media +0.57R, pérdida media -0.84R. Backtest: acierto 33-36%, ganancia media 2.4R.
Bootstrap de 30 operaciones del backtest: P(resultado <= real) = 21-25%; 37% de las ventanas de 30 operaciones del backtest terminan negativas.
Las ganadoras reales se cortaron: 10 de 15 las cerraron a mano o el EA de cierre ya retirado; 5 cerradas por perfiles viejos (parcial a ~1.1R, time-stop 8 velas).
Pérdidas reales hoy bloqueadas por reglas ya en producción: GOLD RUPTURA en Asia (-207, -127), ventas US100 PULLBACK (-199, -5), ventas GIRO US100 contra H1+H4 (-128, -124).

## Familias H1 (código de producción mesa.estrategia_*.evaluar + gestión calcular_stop_gestion, velas H1 XM 2023-2026, 70/30)
- MOM_H1 BTC: IS n402 PF 1.24 R +60.2 | OOS n172 PF 1.29 R +26.0 → mantener.
- MOM_H1 ETH: IS n419 PF 1.09 R +24.3 | OOS n180 PF 0.95 R -5.3 | 2026 -9.0R → débil, decisión del usuario.
- MOM_H1 GOLD (solo compras): IS n160 PF 1.64 R +56.7 | OOS n69 PF 1.46 R +17.3 (2º sem. 2026 PF 0.72) → mantener.
- SQUEEZE_H1 BTC: IS n338 PF 1.36 R +71.3 | OOS n145 PF 1.50 R +39.5 → mantener.
- SQUEEZE_H1 ETH: IS n381 PF 1.05 R +12.7 | OOS n164 PF 1.26 R +25.0 → mantener.
- DON / ORB_LON_GOLD / SWEEP_M15: validados en research/don, gold_lab y sweep_golazo_lab; sin cambios.

## Cambios en producción: ninguno (ningún candidato pasó IS y OOS de forma robusta).
