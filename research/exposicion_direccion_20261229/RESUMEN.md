# Límite de exposición simultánea en la misma dirección — MESA (29-dic-2026)

Solo investigación. Sin cambios en producción y sin conexión a MT5.

**Veredicto: RECHAZAR todas las variantes.** Ninguna mejora de forma robusta en IS y OOS sin reducir golazos.

## Método
- Mismo motor, datos y corte de `research/rentab_20261229/` (ad6093c): `/workspace/cierre_positivo/lab2.py` + `/workspace/mesa_blocks/port.py`.
  La base reproduce exactamente IS n=938, PF 1.175, +112.4R, +$18,433 y OOS n=620, PF 1.331, +132.3R, +$15,039.
- Corte IS/OOS por símbolo: GOLD y US100Cash 7-oct-2025; BTCUSD y ETHUSD 19-oct-2025. Datos hasta 10-dic-2026.
  (Las investigaciones 945a691 y 1892d64 usaron 26-may-2025; aquí se mantiene el corte de la base de referencia.)
- Simulación cronológica entre símbolos: una señal bloqueada se descarta (sin entradas tardías) y libera el símbolo para señales posteriores,
  conservando pausas por pérdidas, topes diarios y anti-cobertura del motor.
- Compras y ventas se cuentan por separado. En empates de hora: BTCUSD, ETHUSD, GOLD, US100Cash.
- Todas las variantes limitan solo nuevas entradas de MESA; no cierran posiciones ni cambian a los EA.
- (d): si MESA + EA ya tienen el máximo de posiciones abiertas en esa dirección, MESA no abre otra.
- (e2) es una variante extra que cuenta también EA dentro del grupo cripto.
- EA reconstruidos con `/workspace/aprender_ganadoras/ea_trades.pkl` (todos los motores simulados de GOLD, BTC, ETH y US100;
  USD con el tamaño propio de cada EA, guardado en esa investigación). Se tratan como fijos. Si un EA abre en la misma vela, se considera anterior a MESA.
- PF = sobre R, como en la investigación anterior; PF $ = sobre dólares. Días en UTC-6; % días positivos sobre días con cierres.
  Golazo = operación > +$100; golazos/día sobre días calendario (626 IS, 417 OOS). Drawdown sobre resultados cerrados.

## Principal: base original

### MESA sola

| Variante | Periodo | Trades | Neto $ | Neto R | PF | PF $ | Max DD $ | Días + % | Golazos/día | Peor día $ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| (a) Base | IS | 938 | +18,433 | +112.4 | 1.175 | 1.222 | 4,881 | 31.9 | 0.243 (152) | -652 |
| (a) Base | OOS | 620 | +15,039 | +132.3 | 1.331 | 1.287 | 6,673 | 37.4 | 0.269 (112) | -676 |
| (b) MESA máx 2 | IS | 777 | +18,268 | +112.1 | 1.211 | 1.267 | 5,124 | 33.6 | 0.204 (128) | -652 |
| (b) MESA máx 2 | OOS | 542 | +14,660 | +132.2 | 1.380 | 1.323 | 7,402 | 38.1 | 0.233 (97) | -676 |
| (c) MESA máx 3 | IS | 900 | +18,899 | +122.4 | 1.199 | 1.238 | 4,905 | 32.4 | 0.235 (147) | -652 |
| (c) MESA máx 3 | OOS | 615 | +13,732 | +123.6 | 1.309 | 1.261 | 6,993 | 36.4 | 0.264 (110) | -676 |
| (d) MESA+EA máx 2 | IS | 500 | +8,174 | +37.7 | 1.104 | 1.175 | 3,585 | 31.8 | 0.120 (75) | -613 |
| (d) MESA+EA máx 2 | OOS | 341 | +5,660 | +53.0 | 1.234 | 1.194 | 5,237 | 35.8 | 0.129 (54) | -531 |
| (d) MESA+EA máx 3 | IS | 712 | +12,599 | +72.9 | 1.148 | 1.199 | 5,491 | 33.7 | 0.176 (110) | -613 |
| (d) MESA+EA máx 3 | OOS | 459 | +17,177 | +134.6 | 1.456 | 1.456 | 5,222 | 38.2 | 0.201 (84) | -490 |
| (d) MESA+EA máx 4 | IS | 814 | +18,115 | +115.0 | 1.206 | 1.252 | 4,386 | 34.1 | 0.216 (135) | -652 |
| (d) MESA+EA máx 4 | OOS | 550 | +14,714 | +124.0 | 1.352 | 1.325 | 6,463 | 38.1 | 0.240 (100) | -595 |
| (e) Cripto MESA máx 1 | IS | 725 | +20,044 | +122.5 | 1.251 | 1.320 | 3,848 | 35.3 | 0.193 (121) | -652 |
| (e) Cripto MESA máx 1 | OOS | 481 | +11,486 | +102.4 | 1.325 | 1.279 | 4,993 | 37.9 | 0.206 (86) | -613 |
| (e2) Cripto MESA+EA máx 1 (extra) | IS | 655 | +7,995 | +43.5 | 1.094 | 1.136 | 5,880 | 31.3 | 0.158 (99) | -652 |
| (e2) Cripto MESA+EA máx 1 (extra) | OOS | 421 | +7,871 | +75.3 | 1.259 | 1.212 | 5,478 | 35.0 | 0.175 (73) | -520 |

### Combinado MESA + EA

| Variante | Periodo | Trades | Neto $ | Neto R | PF | PF $ | Max DD $ | Días + % | Golazos/día | Peor día $ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| (a) Base | IS | 3899 | +38,964 | +118.8 | 1.049 | 1.144 | 11,957 | 41.3 | 1.110 (695) | -1,634 |
| (a) Base | OOS | 2605 | +35,088 | +234.0 | 1.147 | 1.180 | 12,603 | 39.6 | 1.451 (605) | -1,204 |
| (b) MESA máx 2 | IS | 3738 | +38,799 | +118.5 | 1.051 | 1.151 | 12,553 | 42.2 | 1.072 (671) | -1,634 |
| (b) MESA máx 2 | OOS | 2527 | +34,709 | +233.9 | 1.152 | 1.185 | 13,027 | 40.5 | 1.415 (590) | -1,204 |
| (c) MESA máx 3 | IS | 3861 | +39,430 | +128.8 | 1.053 | 1.147 | 11,223 | 41.7 | 1.102 (690) | -1,634 |
| (c) MESA máx 3 | OOS | 2600 | +33,780 | +225.4 | 1.142 | 1.173 | 13,206 | 39.6 | 1.446 (603) | -1,204 |
| (d) MESA+EA máx 2 | IS | 3461 | +28,704 | +44.1 | 1.020 | 1.122 | 10,495 | 41.9 | 0.987 (618) | -1,634 |
| (d) MESA+EA máx 2 | OOS | 2326 | +25,709 | +154.8 | 1.109 | 1.150 | 10,531 | 40.3 | 1.312 (547) | -1,136 |
| (d) MESA+EA máx 3 | IS | 3673 | +33,129 | +79.3 | 1.035 | 1.132 | 12,720 | 42.0 | 1.043 (653) | -1,634 |
| (d) MESA+EA máx 3 | OOS | 2444 | +37,226 | +236.3 | 1.159 | 1.206 | 11,190 | 41.3 | 1.384 (577) | -1,258 |
| (d) MESA+EA máx 4 | IS | 3775 | +38,645 | +121.4 | 1.051 | 1.149 | 11,426 | 42.2 | 1.083 (678) | -1,634 |
| (d) MESA+EA máx 4 | OOS | 2535 | +34,763 | +225.8 | 1.146 | 1.185 | 12,088 | 41.2 | 1.422 (593) | -1,204 |
| (e) Cripto MESA máx 1 | IS | 3686 | +40,575 | +128.9 | 1.056 | 1.162 | 11,397 | 42.5 | 1.061 (664) | -1,634 |
| (e) Cripto MESA máx 1 | OOS | 2466 | +31,535 | +204.2 | 1.136 | 1.172 | 11,046 | 40.5 | 1.388 (579) | -1,278 |
| (e2) Cripto MESA+EA máx 1 (extra) | IS | 3616 | +28,526 | +49.9 | 1.022 | 1.116 | 13,266 | 41.7 | 1.026 (642) | -1,652 |
| (e2) Cripto MESA+EA máx 1 (extra) | OOS | 2406 | +27,920 | +177.1 | 1.120 | 1.155 | 9,945 | 40.4 | 1.357 (566) | -1,156 |

## Secundario: aplicando también las reglas actuales de MESA frente a EA

MESA no abre si un EA ya tiene una posición en el mismo símbolo (anti-cobertura y BLOQUEADO_APILAMIENTO_SIMBOLO). Los EA siguen siendo fijos.

### MESA sola

| Variante | Periodo | Trades | Neto $ | Neto R | PF | PF $ | Max DD $ | Días + % | Golazos/día | Peor día $ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| (a) Base | IS | 701 | +2,492 | +10.8 | 1.022 | 1.039 | 5,556 | 30.2 | 0.171 (107) | -695 |
| (a) Base | OOS | 447 | +7,466 | +69.3 | 1.238 | 1.198 | 6,337 | 35.1 | 0.177 (74) | -640 |
| (b) MESA máx 2 | IS | 618 | +4,523 | +26.7 | 1.061 | 1.081 | 4,446 | 31.7 | 0.155 (97) | -695 |
| (b) MESA máx 2 | OOS | 406 | +8,404 | +80.5 | 1.303 | 1.245 | 5,824 | 36.8 | 0.168 (70) | -640 |
| (c) MESA máx 3 | IS | 688 | +3,238 | +16.2 | 1.033 | 1.052 | 5,189 | 30.6 | 0.168 (105) | -695 |
| (c) MESA máx 3 | OOS | 444 | +7,360 | +68.5 | 1.236 | 1.195 | 6,215 | 35.2 | 0.175 (73) | -640 |
| (d) MESA+EA máx 2 | IS | 457 | +1,159 | -6.1 | 0.982 | 1.027 | 4,562 | 28.7 | 0.107 (67) | -613 |
| (d) MESA+EA máx 2 | OOS | 283 | +2,609 | +30.6 | 1.160 | 1.106 | 4,378 | 36.3 | 0.108 (45) | -940 |
| (d) MESA+EA máx 3 | IS | 604 | +2,362 | +7.6 | 1.018 | 1.043 | 5,379 | 29.5 | 0.142 (89) | -695 |
| (d) MESA+EA máx 3 | OOS | 372 | +10,770 | +87.9 | 1.361 | 1.346 | 4,334 | 36.3 | 0.158 (66) | -640 |
| (d) MESA+EA máx 4 | IS | 658 | +3,836 | +19.1 | 1.041 | 1.064 | 4,691 | 30.3 | 0.160 (100) | -695 |
| (d) MESA+EA máx 4 | OOS | 418 | +7,866 | +74.2 | 1.275 | 1.226 | 5,047 | 36.3 | 0.168 (70) | -640 |
| (e) Cripto MESA máx 1 | IS | 560 | +7,930 | +46.5 | 1.120 | 1.163 | 3,179 | 34.2 | 0.145 (91) | -490 |
| (e) Cripto MESA máx 1 | OOS | 352 | +4,421 | +47.9 | 1.207 | 1.148 | 5,414 | 38.9 | 0.144 (60) | -595 |
| (e2) Cripto MESA+EA máx 1 (extra) | IS | 505 | +3,442 | +17.6 | 1.049 | 1.077 | 4,084 | 32.0 | 0.123 (77) | -490 |
| (e2) Cripto MESA+EA máx 1 (extra) | OOS | 320 | +3,756 | +37.9 | 1.171 | 1.133 | 5,114 | 33.5 | 0.129 (54) | -472 |

### Combinado MESA + EA

| Variante | Periodo | Trades | Neto $ | Neto R | PF | PF $ | Max DD $ | Días + % | Golazos/día | Peor día $ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| (a) Base | IS | 3662 | +23,023 | +17.2 | 1.007 | 1.091 | 10,869 | 40.2 | 1.038 (650) | -1,530 |
| (a) Base | OOS | 2432 | +27,515 | +171.0 | 1.115 | 1.152 | 12,679 | 39.9 | 1.360 (567) | -1,136 |
| (b) MESA máx 2 | IS | 3579 | +25,054 | +33.1 | 1.015 | 1.103 | 10,606 | 40.7 | 1.022 (640) | -1,530 |
| (b) MESA máx 2 | OOS | 2391 | +28,453 | +182.2 | 1.125 | 1.161 | 11,863 | 40.6 | 1.350 (563) | -1,136 |
| (c) MESA máx 3 | IS | 3649 | +23,769 | +22.6 | 1.010 | 1.095 | 10,275 | 40.4 | 1.035 (648) | -1,530 |
| (c) MESA máx 3 | OOS | 2429 | +27,409 | +170.2 | 1.115 | 1.152 | 13,004 | 39.7 | 1.357 (566) | -1,136 |
| (d) MESA+EA máx 2 | IS | 3418 | +21,690 | +0.3 | 1.000 | 1.094 | 12,804 | 40.8 | 0.974 (610) | -1,407 |
| (d) MESA+EA máx 2 | OOS | 2268 | +22,658 | +132.3 | 1.096 | 1.135 | 10,502 | 41.1 | 1.290 (538) | -1,136 |
| (d) MESA+EA máx 3 | IS | 3565 | +22,893 | +14.1 | 1.006 | 1.094 | 12,904 | 40.7 | 1.010 (632) | -1,530 |
| (d) MESA+EA máx 3 | OOS | 2357 | +30,819 | +189.6 | 1.132 | 1.177 | 10,999 | 40.8 | 1.341 (559) | -1,258 |
| (d) MESA+EA máx 4 | IS | 3619 | +24,366 | +25.5 | 1.011 | 1.098 | 11,278 | 40.6 | 1.027 (643) | -1,530 |
| (d) MESA+EA máx 4 | OOS | 2403 | +27,914 | +175.9 | 1.120 | 1.157 | 11,406 | 40.3 | 1.350 (563) | -1,136 |
| (e) Cripto MESA máx 1 | IS | 3521 | +28,461 | +52.9 | 1.024 | 1.120 | 10,334 | 41.4 | 1.013 (634) | -1,530 |
| (e) Cripto MESA máx 1 | OOS | 2337 | +24,470 | +149.6 | 1.105 | 1.142 | 10,996 | 41.1 | 1.326 (553) | -1,156 |
| (e2) Cripto MESA+EA máx 1 (extra) | IS | 3466 | +23,973 | +24.0 | 1.011 | 1.103 | 11,407 | 41.1 | 0.990 (620) | -1,407 |
| (e2) Cripto MESA+EA máx 1 (extra) | OOS | 2305 | +23,805 | +139.6 | 1.099 | 1.139 | 9,926 | 40.6 | 1.312 (547) | -1,156 |

## Sensibilidad (cambio del neto de MESA en $ frente a la base de cada escenario, IS / OOS)
- reverse_order: orden inverso de símbolos en empates.
- sensitivity_gold429: GOLD_NEXUS v4.29 de `gold_protection_20261229` (usado en 945a691) y ETH S6 apagado.
- sensitivity_no_us100_ea: anterior, sin EA de US100 (en vivo no ha abierto operaciones automáticas).
- live_*: igual, aplicando las reglas actuales de MESA frente a EA.

| Variante | primary | reverse_order | sensitivity_gold429 | sensitivity_no_us100_ea | live_existing_ea_rules | live_gold429 | live_no_us100_ea | live_reverse_order |
|---|---|---|---|---|---|---|---|---|
| (b) MESA máx 2 | -165 / -378 | +347 / -226 | -165 / -378 | -165 / -378 | +2,031 / +938 | +910 / -2,060 | +419 / -69 | +2,700 / +1,472 |
| (c) MESA máx 3 | +466 / -1,307 | +1,053 / -1,193 | +466 / -1,307 | +466 / -1,307 | +746 / -106 | +1,218 / -351 | +474 / -923 | +1,170 / -106 |
| (d) MESA+EA máx 2 | -10,259 / -9,379 | -9,542 / -8,477 | -11,550 / -7,522 | -12,572 / -8,182 | -1,333 / -4,857 | -1,402 / -4,972 | -1,785 / -1,129 | -1,286 / -4,939 |
| (d) MESA+EA máx 3 | -5,835 / +2,139 | -5,602 / +2,299 | -7,104 / -2,713 | -6,486 / -1,545 | -130 / +3,304 | -555 / -1,017 | -1,346 / -375 | +654 / +3,544 |
| (d) MESA+EA máx 4 | -318 / -324 | +176 / +936 | -2,544 / -1,314 | -749 / -1,953 | +1,344 / +400 | +493 / -645 | +1,650 / -1,034 | +2,031 / +2,361 |
| (e) Cripto MESA máx 1 | +1,611 / -3,553 | +2,207 / -2,891 | +1,611 / -3,553 | +1,611 / -3,553 | +5,438 / -3,045 | +4,854 / -2,800 | +4,854 / -2,800 | +5,217 / -1,730 |
| (e2) Cripto MESA+EA máx 1 (extra) | -10,438 / -7,168 | -10,863 / -5,293 | -11,002 / -7,149 | -11,002 / -7,149 | +950 / -3,710 | +424 / -3,569 | +424 / -3,569 | +525 / -1,917 |

## Conclusión
- (b) máx 2: casi el mismo neto en la prueba principal, más drawdown y 13–16% menos golazos.
  En el escenario secundario con reglas actuales mejora IS y OOS, pero ese efecto desaparece en OOS al usar GOLD_NEXUS v4.29.
- (c) máx 3: mejora algo en IS y empeora en OOS.
- (d): reduce mucho la cantidad de operaciones y de golazos.
- (e): reduce el drawdown, pero baja el neto de OOS y pierde alrededor de 20–23% de los golazos.
- En producción, `MAX_POSICIONES_POR_GRUPO` tiene valor predeterminado 2, lo que permite BTC y ETH a la vez.

## Límites
Solo módulo AGIL de MESA, igual que la base de referencia. Los EA son reconstrucciones y no reaccionan a MESA.
Drawdown sin pérdida flotante. No se implementa ninguna regla en `mesa/risk.py`.

Reproducir en el box: `python3 -B research/exposicion_direccion_20261229/backtest.py && python3 -B research/exposicion_direccion_20261229/report.py`.
