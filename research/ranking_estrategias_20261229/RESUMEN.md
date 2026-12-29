# Ranking de estrategias exitosas (historial REAL cuenta XM demo 345557367) y replicabilidad — 29-dic-2026 ~11:40 AM UTC-6

Sin cambios en produccion. Fuentes (sin mt5.initialize): journal MT5 Logs\*.log (deal/order/close/modify, 20-nov -> 29-dic),
MQL5\Logs (21-dic ->: "S8: ABIERTA ...", "[ABRE] ...", "[AUTO][EXECUTED] ticket=", "[MANUAL331] ticket="),
MQL5\Files\NEXUS_TRADE_ENTRIES.csv / NEXUS_TRADES_FULL.csv (GOLD_NEXUS desde 16-dic, neto exacto),
data\operaciones_cerradas.jsonl (MESA 22-dic ->, pnl exacto) y data\decisiones*.csv (tickets MESA anteriores).
PnL del journal = (salida-entrada) x lote x contrato, sin swap/comision. Cuenta hedging: cierres SL/TP del servidor se emparejan por
cercania al SL/TP conocido (aprox.). Scripts: reconstruir_journal.py (prueba), ranking.py, scoreboard.py -> trades_reales.csv, scoreboard_*.json.

## Scoreboard real 1-dic -> 29-dic (USD; golazo = trade > $100)
| Bot / motor | Trades | WR | Neto | PF | Gan. media / Perd. media | Golazos | Mejor / Peor | Hold medio | Contexto tipico |
|---|---:|---:|---:|---:|---|---:|---|---:|---|
| GOLD_NEXUS H1R426 | 1 | 100% | +252.56 | - | 252.6 / - | 1 | +252.56 | 5.4 h | venta Londres, H1/H4/D1 bajistas |
| GOLD_NEXUS MOMENTO | 4 | 75% | +70.38 | 2.95 | 35.5 / -36.1 | 0 | +36.7 / -36.1 | 0.8 h | Asia, 3 ventas, con H4 |
| GOLD_NEXUS TENDENCIA | 30 | 70% | -14.83 | 0.98 | 30.0 / -71.7 | 1 | +156.4 / -176.7 | 0.7 h | Asia 22/30, ventas 28/30 a favor H4 |
| GOLD_NEXUS ZONA | 3 | 0% | -56.25 | 0 | - / -18.8 | 0 | -18.75 | 0.2 h | Asia ventas |
| GOLD_NEXUS total (16-dic->) | 38 | 66% | +251.86 | 1.34 | 39.6 / -56.7 | 2 | | 0.8 h | 35/38 ventas |
| NEXUS_BTC_V858 S8 (21-dic->) | 9 | 44% | -198.93 | 0.59 | 72.9 / -98.1 | 1 | +116.2 / -128.0 | 5.8 h | NY; ganadoras 1/4 con H4 |
| NEXUS_BTC_V858 S6 / S7 | 1 / 1 | | +10.40 / -30.63 | | | 0 | | | |
| NEXUS_BTC_V858 total (21-dic->) | 11 | 45% | -219.16 | 0.58 | 60.4 / -86.8 | 1 | | 6.2 h | (perf_ui propio del EA S1-S7: 20 trades, -$779.69) |
| NEXUS_ETH S8 (27-dic->) | 4 | 100% | +165.05 | - | 41.3 / - | 0 | +88.8 / +12.0 | 3.8 h | ventas contra H4 alcista |
| NEXUS_ETH S6 | 1 | 100% | +26.47 | - | | 0 | | 6.5 h | (S6 ya apagado en v1.03) |
| NEXUS_US100 | 0 | | 0 | | | | | | sin operaciones automaticas |
| MIDAS | 0 | | 0 | | | | | | MidasPuente: "el bot no respondio" cada hora |
| MESA AGIL_PULLBACK_M15 US100 | 9 | 56% | +214.39 | 1.49 | 130.6 / -109.7 | 3 | +420.5 / -199.2 | 1.6 h | compras NY/Londres con H4 (5/5 ganadoras) |
| MESA AGIL_PULLBACK_M15 GOLD | 1 | 100% | +98.97 | - | | 0 | | 0.5 h | venta Asia |
| MESA AGIL_PULLBACK_M15 ETH | 9 | 56% | +78.42 | 1.24 | 82.2 / -83.2 | 1 | +136.9 / -128.0 | 3.3 h | mixto |
| MESA CONSENSO BTC (7-21 dic, retirado) | 12 | 58% | +100.01 | 2.09 | 27.4 / -18.3 | 0 | | 6.4 h | ventas con H4 |
| MESA AGIL_RUPTURA_M15 (BTC/GOLD/US100) | 8 | 25% | -421.71 | ~0.4 | | 1 | | 1-2 h | |
| MESA PA EXPERIMENTAL BTC (retirado) | 26 | 35% | -744.22 | 0.53 | 94.4 / -93.8 | 5 | +164.3 / -494.6 | 5.5 h | |
| MESA total (7-dic->) | 130 | 45% | -2,010.13 | 0.65 | 64.0 / -79.5 | 12 | +420.5 / -494.6 | 12.9 h | (jsonl 22-dic->: 35 trades -$564) |
| MANUAL panel GOLD_NEXUS (SHAKO MANUAL) | 26 | 92% | +292.80 | 2.46 | 20.5 / -100.2 | 2 | +101.0 / -100.3 | 0.1 h | scalps de ventas a favor H4 |
| MANUAL magic 0 (MANUAL331) | 3 | 33% | -121.20 | 0.70 | | 1 | +280.4 / -201.6 | 1.6 h | |
| Sin atribuir 1-20 dic (versiones previas de EAs/MESA/manual, sin logs MQL5) | 172 | 69% | -1,685 | 0.71 | | 6 | | | BTC -1,834 (45), GOLD +90, US100 +289 |
20-30 nov (sin atribuir, era previa, emparejamiento hedging poco fiable): ~1,100 trades, ~ -$16.6k.

## Exitosas en real y veredicto de replicabilidad
1. GOLD_NEXUS H1R426 (1 trade real, +$252.56; backtest PF 1.24 IS / 1.53-1.66 OOS) -> (b) ya probada como copia en MESA GOLD: rechazada
   (copiar_patrones 945a691: incremental IS +$1,061 / OOS -$737) y una copia exacta queda bloqueada en vivo por BLOQUEADO_APILAMIENTO_SIMBOLO.
   (c) Nueva prueba cruzada (cross.py, riesgo MESA $203.74/R, corte 26-may-2025):
   | Variante | IS USD / PF | OOS USD / PF | Golazos IS/OOS |
   |---|---|---|---|
   | H1R426 ETHUSD sola | -13,541 / 0.72 | -3,895 / 0.93 | 40/68 |
   | H1R426 BTCUSD sola | +1,126 / 1.03 | +2,018 / 1.04 | 39/57 |
   | H1R426 US100Cash sola | +2,396 / 1.08 | +1,702 / 1.07 | 44/54 |
   | MESA BTC sola vs + H1R426 en otro bot (paralelo) | 5,541 -> 6,871 (+1,330), DD 3,892 -> 7,677 | 4,648 -> 9,632 (+4,984), DD 5,017 -> 10,551 | |
   | MESA BTC + H1R426 dentro de MESA (1 posicion) | 5,541 -> -829 | 4,648 -> 7,741 | |
   | MESA US100 vs + H1R426 en otro bot | 6,796 -> 4,698 (-2,098) | 3,633 -> 3,677 (+44) | |
   | MESA ETH vs + H1R426 en otro bot | -1,959 -> -18,683 | 7,624 -> 1,157 | |
   Veredicto: no transferible. ETH negativa; BTC/US100 PF ~1.03-1.08 sola y empeora IS o duplica DD al sumarla.
2. GOLD_NEXUS MOMENTO (4 reales, +$70, PF 2.95) -> muestra minima; en backtest esta dentro del legacy M15 (PF 0.90, aprender_ganadoras).
   No replicar; seguir midiendo en vivo.
3. NEXUS_ETH S8 (4/4 reales, +$165) -> (a) ya corre en NEXUS_ETH, NEXUS_BTC_V858 y NEXUS_US100. Copia a MESA ETH = mismo simbolo
   (bloqueada en vivo). BTC S8 a MESA: (b) rechazada (IS -$432). S8 en GOLD (donde no corre) (c) probada: sola IS -3,739 PF 0.88 /
   OOS +8,772 PF 1.34; MESA GOLD + S8 en otro bot: IS 7,235 -> 4,454 (-2,781), OOS 16,509 -> 24,291 (+7,782). Falla IS: rechazada.
4. MESA AGIL_PULLBACK_M15 (US100 +$214 con 3 golazos, ETH +$78, GOLD +$99; mejor modulo real de MESA) -> (a) ya existe en los 4 simbolos.
   Ultimo ajuste: filtro ADX H1 en compras US100 (a1c39ca).
5. MESA CONSENSO BTC (+$100, PF 2.09) -> modulo antiguo ya retirado; sus ventas con H4 estan cubiertas por AGIL. No reactivar sin backtest.
6. Manual panel GOLD (26 trades, 92% WR, +$293) -> scalps discrecionales de ~6 min a favor de H4; no codificable con las reglas actuales.
   (b) cierre temprano tipo manual ya probado y rechazado (ganadoras_manual 63a1f04: -61% a -99% de ganancia).

## Perdedoras en real (no replicar / vigilar)
- GOLD_NEXUS TENDENCIA: 30 trades, -$14.83 real, backtest -$25,238 IS / -$9,815 OOS (945a691). Es el motor mas activo del oro.
- NEXUS_BTC_V858 S8 en vivo: 9 trades -$198.93 (backtest PF 1.01 IS / 1.17 OOS).
- MESA AGIL_RUPTURA_M15: 8 trades -$421.71; PA/DON/MOM_H1 negativos.

## Propuestas que necesitan el si del usuario (no implementadas)
- Ninguna transferencia pasa IS y OOS. Unica propuesta candidata para investigar (no implementar aun): revisar si GOLD_NEXUS TENDENCIA
  debe reducir riesgo o apagarse (negativo en backtest IS/OOS y plano en real), dado que H1R426 es el motor que aporta en oro.
