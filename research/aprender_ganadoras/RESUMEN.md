# Aprender de las ganadoras de los EAs MT5 (2026-12-28, 10:25 PM UTC-6)

## Datos
- Reales: NEXUS_TRADES_FULL.csv (GOLD_NEXUS, 60 trades 16-28 dic): TENDENCIA auto 28 (20 ganadas, neto -$119), MOMENTO 3/3 (+$106), ZONA 0/3 (-$56), manuales 26 (+$293, 2 > $100).
  NEXUS_BTC_perf_ui: 20 trades, 7 ganadas, -9.55R (-$780); S6 5 trades -2.68R. ETH 1 trade (+$26). US100 0.
- Simulados (research/ea_audit_lab, versiones actuales GOLD v4.26 / BTC v8.72 / ETH v1.02 / US100 v1.01), 2024-01 a 2026-12, split 60/40.

## Patrones de las ganadoras grandes (>=2R)
| EA | slot | n | PF | big | % capturado por MESA |
|---|---|---|---|---|---|
| GOLD | H1runner (BE1.5, trail 4 ATR) | 427 | 1.50 | 61 | 54% |
| GOLD | legacy M15 | 2405 | 0.90 | 2 | 0% |
| BTC | S8 M15 Donchian | 561 | 1.09 | 49 | 31% |
| BTC | S1/S4 H1 | 37/43 | 2.49/1.76 | 3/7 | 67/57% |
| BTC | S6 H1 Don72 | 54 | 0.47 | 1 | - |
| US100 | S8 M15 | 552 | 1.09 | 56 | 16% |
| ETH | S8 M15 | 634 | 1.01 | 58 | 28% |
| ETH | S6 H1 Don72 | 62 | 0.62 | 4 | - |
- Todas las grandes salen por trailing (mediana 2.9-4.6R, MFE 4.4-7.8R), retienen 30-190 h, MAE mediana 0.1-0.6R.
- GOLD H1runner: grandes alineadas con D1 79% vs perdedoras 64%.

## Transferencias a MESA probadas (rechazadas)
- Salidas estilo EA (BE 1-2R, trail 2.5-6 ATR, TP 3/4.5/12): ninguna mejora IS y OOS a la vez. Las salidas rapidas suben golazos/dia (0.37->0.74) y dias verdes (37.6%->50%) en OOS pero IS cae a PF ~1.0.
- Sizing por alineacion D1+H4: es sobre todo mas riesgo (DD sube igual); PF IS de GOLD/ETH empeora.
- Copiar entradas EA a MESA: el bloqueo de entradas en la misma direccion con otro bot las bloquearia en vivo (duplicado del EA).

## Cambios aceptados en EAs
- NEXUS_BTC_V858 v8.73: InpS6RiskMult 0.5->0.25. IS PF 1.24->1.26 R +39.7->+41.6; OOS PF 1.19->1.23 R +24.3->+27.8 DD 27.3->25.8; stress 1.15->1.18; mismos trades (403/292).
- NEXUS_ETH v1.03: InpUseS6 true->false. IS PF 1.19->1.20 R +38.5->+40.0; OOS PF 0.93->1.03 R -9.6->+4.7; stress 0.70->0.79; trades 474->458 / 324->298.

