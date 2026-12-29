# Ganadoras cerradas a mano 29-dic-2026 (10:24 AM UTC-6) — patrones e hipótesis

Generado 29-dic ~10:40 AM UTC-6. Sin cambios en producción.

## Cierres (todos MANUAL desde el terminal de escritorio del PC, magic 0; GOLD_NEXUS registró "[ORIGEN CIERRE] MANUAL PC")
| Ticket | Bot | Lado | Entrada (UTC-6) | Salida 10:24 | USD | R | MFE | MAE | % MFE capturado |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| 659390744 | GOLD_NEXUS H1R426 | SELL 0.08 | 3594.03 (05:00) | 3562.46 | +252.56 | +1.60 | 1.78R | 0.26R | 90% |
| 659430950 | GOLD_NEXUS TENDENCIA | SELL 0.05 | 3593.74 (05:46) | 3562.46 | +156.40 | +1.04 | 1.16R | 0.18R | 90% |
| 659208758 | NEXUS_BTC_V858 S8 | SELL 0.20 | 48614.95 (01:45) | 48166.15 | +89.76 | +0.73 | 1.20R | 0.37R | 61% |
| 659273779 | MESA AGIL_PULLBACK_M15 | SELL 6.11 | 1558.72 (03:00) | 1542.86 | +96.90 | +0.79 | 1.28R | 0.20R | 62% |
Total +$595.62 (antes de comisión/swap). Dos golazos (>$100): las dos de oro. Mínimos de las cuatro entre 09:15 y 09:45 UTC-6.
Antes, 09:50: NEXUS_ETH #659372861 cerrada a mano +$16.58.

## Qué habría hecho la gestión de cada bot (sin el cierre manual)
- H1R426 0.08: SL ya en +0.10R (3592.06) desde 10:00; trailing 4 ATR H1 = 3616 (> BE) → seguía con piso ~+$16.
- TENDENCIA 0.05: parcial 45% + BE solo en +1.5R (3548.74); MFE 1.16R → seguía con SL inicial 3623.74 (-$150).
- BTC S8: BE +0.10R en +1R ya puesto (48553.72, ~+$12); trailing 2.5 ATR H1 desde +1.5R (~47,700) no alcanzado.
- MESA ETH: BE (+0.15R) y parcial 40% en +1.40R (config agil_be_r / agil_parcial_r = 1.40; el docstring de runner.py dice 1.0R, desactualizado). MFE 1.28R → SL inicial 1578.76 (-$122).
- Piso garantizado por los bots en ese momento: ~+16 −150 +12 −122 = −$244, frente a +$595.62 asegurados a mano.
- Después del cierre (hasta 10:30): el precio siguió un poco a favor (GOLD 3557, BTC 48,077, ETH 1540.6). Muestra muy corta.

## Patrón común vs perdedoras de hoy
- Ganadoras: 4 ventas abiertas 01:45–05:46 UTC-6 (Asia tardía / Londres), H1 bajista en las cuatro (EMA20<EMA50), entrada cerca de la EMA20 H1 (−0.88 a +0.28 ATR).
  GOLD: H1, H4 y D1 bajistas. BTC y ETH: H4 y D1 alcistas (contra H4/D1) → la alineación H1+H4+D1 NO explica las ganadoras cripto.
  Fue un mismo movimiento de aversión al riesgo en los cuatro mercados: riesgo correlacionado (4 ventas a la vez), no 4 ventajas independientes.
- Perdedoras de hoy: GOLD_NEXUS BUY #659195016 (−$36.12) contra H1/H4/D1 bajistas y +0.89 ATR sobre la EMA20 H1 (persecución);
  US100 BUY #659234932 (−$112.28) con H1/H4/D1 alcistas pero +0.73 ATR extendida. ETH SELL #659188575 cerró en BE (+0.10R).
  n=6: sin separación estadística; solo sugiere "no perseguir lejos de la EMA20 H1", y ese filtro ya fue rechazado en rentab_20261229.

## Hipótesis probadas (cartera MESA AGIL, laboratorio aprender_ganadoras/mesa_blocks, corte IS/OOS 26-may-2025, riesgo 0.15%/0.25% A+ sobre $81,495.50)
| Hipótesis | Periodo | Trades | USD | PF | Golazos | Días + (activos) | Trades/día | Max DD |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Base | IS | 706 | +15,604 | 1.25 | 116 | 31.9% | 1.38 | 4,868 |
| Base | OOS | 851 | +17,523 | 1.24 | 147 | 35.8% | 1.51 | 6,655 |
| H1 bloquear si H4 y D1 en contra | IS | 681 | +16,397 | 1.27 | 113 | 32.5% | 1.33 | 4,379 |
| H1 bloquear si H4 y D1 en contra | OOS | 801 | +16,244 | 1.24 | 139 | 36.1% | 1.42 | 6,222 |
| H2 cerrar a las 10:15 UTC-6 si >= +1.0R | IS | 706 | +4,090 | 1.07 | 193 | 39.7% | 1.38 | 3,921 |
| H2 cerrar a las 10:15 UTC-6 si >= +1.0R | OOS | 851 | +6,890 | 1.10 | 249 | 42.2% | 1.51 | 5,520 |
| H2 ídem si >= +0.7R | IS | 706 | +3,069 | 1.05 | 204 | 41.1% | 1.38 | 3,950 |
| H2 ídem si >= +0.7R | OOS | 851 | +2,781 | 1.04 | 255 | 41.5% | 1.51 | 6,030 |
| H3 cerrar si devuelve 50% del MFE tras +1.0R | IS | 706 | +3,707 | 1.08 | 118 | 44.0% | 1.38 | 4,163 |
| H3 ídem | OOS | 851 | +1,697 | 1.03 | 150 | 43.2% | 1.51 | 4,412 |
| H3 ídem tras +1.2R | IS | 706 | +3,517 | 1.07 | 147 | 41.1% | 1.38 | 4,323 |
| H3 ídem tras +1.2R | OOS | 851 | +194 | 1.00 | 171 | 42.5% | 1.51 | 5,121 |
(golazo = trade > $100; a 0.15% de riesgo 1R ≈ $122, por eso las salidas tempranas suben el conteo de golazos aunque bajan la ganancia.)
Simulación de salida en cierre M15 (aproximada); la reconstrucción de stops da mediana 1.08 del SL teórico.

## Conclusiones
- H1: IS +$793, OOS −$1,279 → contradictoria. Rechazada.
- H2 (copiar el cierre manual de hoy, toma de ganancias horaria): más días verdes (+6–8 pts) y más trades >$100, pero la ganancia cae 61–84%
  y el PF baja a 1.04–1.10. Rechazada como regla automática (misma familia que "parcial 50% a 2R", ya pendiente de decisión del usuario).
- H3 (trailing por % del MFE): ganancia −76% a −99%. Rechazada.
- Ya rechazados antes y no repetidos: BE/derisk en +1R, trail 2.5–6 ATR, parciales (cierre_positivo, aprender_ganadoras, gold_protection_20261229),
  sizing por alineación D1+H4, filtro de persecución EMA20, stop/candado diario.
- Lo que sí deja el día: las ganancias de 1.0–1.8R quedan sin protección real entre +1R y el primer escalón de los bots (1.4–1.5R);
  el historial dice que proteger antes cuesta más de lo que salva. Cerrar a mano fue bueno hoy, pero como regla resta ganancia.
- Abierto para seguimiento: riesgo correlacionado de 4 ventas simultáneas en 4 símbolos (no probado aquí; los candados diarios ya fallaron).

Scripts: h_common.py, h_tests.py, h3_giveback.py, run_all.py, trades_ctx.py, losers_ctx.py (se ejecutan en el box del asistente, rutas /workspace/...); resultados.json; data/ = velas del panel (api/grafico) a 10:28 UTC-6.
