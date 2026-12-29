# Copiar patrones ganadores de GOLD_NEXUS y NEXUS_BTC_V858 a MESA (29-dic-2026, 10:11 AM UTC-6)

Pedido: copiar a MESA las entradas de las ventas ganadoras abiertas (#659390744 GOLD H1R426, #659430950 GOLD TENDENCIA S76,
#659208758 BTCUSD S8). Regla de implementacion: solo si es positiva en IS y OOS, sola y sumada a los modulos actuales de MESA.
Resultado: NO se implementa ninguna. Sin cambios en produccion.

## Reglas leidas
- GOLD_NEXUS v4.29 H1R426 (NEXUS_R426.mqh): al abrir cada H1, con la H1 cerrada: alcista = cierre > SMA800 H1 y EMA20 > EMA50
  (bajista al reves). Ruptura del maximo/minimo de 24 H1 a favor, o retroceso: minimo <= EMA20 + 0.30 ATR14, cierre > EMA20 y
  vela verde (venta en espejo). Anti-tarde: |cierre - SMA20| <= 2.5 ATR y precio <= 0.65 ATR del cierre H1. SL 1.5 ATR,
  TP 10R. Gestion por cierre H1: en +1.5R SL a +0.10R; trailing cierre -/+ 4 ATR; cierre a 120 h. 1 runner, max 3/dia, riesgo 0.20%.
  Compras y ventas.
- GOLD_NEXUS TENDENCIA (motor score M15): TP 2R, parcial 45% en +1.5R + SL +0.10R, trailing 60% desde +1.8R.
- NEXUS_BTC_V858 v8.74 S8: cierre M15 fuera del canal Donchian 32 M15; EMA20/EMA50 H1 alineadas; no vender contra H1
  alcista con ADX >= 25 (compra en espejo); vela M15 <= 2.5 ATR14 M15; anti-tarde extension <= 0.65 ATR H1 y <= 2.5 ATR de SMA20 H1;
  SL 2 ATR14 H1, sin TP; BE +0.10R en +1.0R; trailing cierre M15 +/- 2.5 ATR H1 desde +1.5R; salida por estancamiento a 6 h si
  < 0.5R y H1+M15 giran en contra; cierre a 72 h. Max 2 abiertas, 4/dia, riesgo 0.15%.

## Resultados (riesgo MESA 0.25% de $81,495.50 = $203.74 por R; golazo = trade > $100)
Corte IS/OOS 2025-05-26. GOLD solo: XM M15 2023-01-03 -> 2026-12-29 (lab gold_protection_20261229).
Incremental: simulaciones ea_audit_lab y mesa_blocks (GOLD 2024-01 -> 2026-12, BTC 2024-02 -> 2026-12), 1 posicion por simbolo.

| Patron | Periodo | Trades | USD | PF | Golazos | Dias + / activos | Trades/dia | Max DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| GOLD H1R426 sola | IS | 345 | +10,667 | 1.24 | 73 | 111/282 | 0.39 | 5,203 |
| GOLD H1R426 sola | OOS | 227 | +15,708 | 1.53 | 49 | 73/184 | 0.39 | 2,679 |
| GOLD TENDENCIA sola | IS | 1,699 | -25,238 | 0.89 | 621 | 284/683 | 1.94 | 31,570 |
| GOLD TENDENCIA sola | OOS | 1,287 | -9,815 | 0.94 | 496 | 211/460 | 2.21 | 12,007 |
| MESA GOLD actual | IS | 163 | +7,235 | 1.32 | 28 | 49/138 | 0.33 | 4,074 |
| MESA GOLD + H1R426 | IS | 209 | +8,296 | 1.30 | 37 | 63/171 | 0.41 | 5,088 |
| MESA GOLD actual | OOS | 168 | +16,509 | 1.74 | 38 | 55/142 | 0.30 | 3,003 |
| MESA GOLD + H1R426 | OOS | 216 | +15,772 | 1.56 | 43 | 68/175 | 0.39 | 2,743 |
| BTC S8 sola | IS | 229 | +255 | 1.01 | 54 | 93/205 | 0.51 | 5,260 |
| BTC S8 sola | OOS | 323 | +5,773 | 1.17 | 79 | 136/285 | 0.58 | 4,333 |
| MESA BTC actual | IS | 208 | +5,541 | 1.19 | 37 | 58/169 | 0.46 | 3,892 |
| MESA BTC + S8 | IS | 300 | +5,109 | 1.13 | 63 | 93/240 | 0.66 | 5,156 |
| MESA BTC actual | OOS | 262 | +4,444 | 1.12 | 44 | 75/208 | 0.47 | 5,017 |
| MESA BTC + S8 | OOS | 388 | +6,938 | 1.14 | 79 | 127/303 | 0.69 | 4,262 |

- H1R426: positiva sola, pero sumada a MESA: IS +1,061 y OOS -737 (PF 1.74 -> 1.56). Rechazada.
- TENDENCIA: negativa en ambos periodos. Rechazada.
- S8: IS casi plana (PF 1.01); sumada a MESA: IS -432 y OOS +2,494. Rechazada.

## Solapamiento y regla de misma direccion
- risk.py (conflictos de cuenta, commit 4782df5 del 23-dic, "control de correlacion cripto y presupuesto global de cuenta"):
  anti-cobertura + BLOQUEADO_APILAMIENTO_SIMBOLO: no abre si ya hay en el simbolo una posicion de un bot (magic != 0, propio o
  ajeno) en la misma direccion; las manuales (magic 0) no bloquean. Fue lo que salto a las 08:00 con la venta AGIL de GOLD.
- Una copia fiel dispara en la misma vela que el EA, que abre en el primer tick; MESA evalua segundos despues y la regla la
  salta: en vivo, ~100% de las senales copiadas quedarian bloqueadas (solo duplicaria exposicion si se quitara la regla).
- Ademas, 66% (IS) / 71% (OOS) de las senales H1R426 y 52% / 53% de las S8 coinciden con una operacion que MESA ya tiene o abre en 2 h.
- Efecto actual de la regla sobre MESA (simulado): 116/163 (IS) y 121/168 (OOS) operaciones de MESA GOLD caen con GOLD_NEXUS
  en la misma direccion; valen +$6,361 y +$14,909 (22 y 31 golazos). En BTC: 41/208 y 46/262, +$792 y +$5,008.
  Por slot GOLD: legacy M15 74/86 trades (+$7,464 / +$14,951); H1runner 64/71 (+$1,776 / +$6,002). La frecuencia del legacy M15
  simulado es mayor que la vista en vivo; tomar como cota superior.
- Logs MT5 de diciembre: H1R426 abrio 1 vez (05:00 de hoy); omitio 2 por "ya hay un runner H1" y 1 por anti-tarde.

Scripts: analisis.py, bloqueo_ea.py.
