# Ronda 4 — "Ruptura + retroceso" (ingeniería inversa de la señal BTC del usuario) — pre-registrado 2026-12-06

Origen: señal de un canal (Buy 45990-45700, SL 45000, TP 46700/47700/49000). Reconstrucción con velas H1 de MT5:
impulso de la vela 14:00 servidor (44834→47294) que rompe el techo 45383; retroceso al 53–65 % del impulso;
SL bajo la base de la ruptura; TPs en máximos previos.

## Reglas (H1, parámetros fijos; compra descrita, venta en espejo)
1. Vela de impulso i: cuerpo |cierre−apertura| ≥ 2,0 × ATR(14) H1 de la vela anterior, alcista, y cierre por encima
   del máximo de las 20 velas anteriores (B = ese máximo = base de la ruptura).
2. Zona de compra: del 50 % al 65 % de retroceso del rango de la vela de impulso (A = mínimo, H = máximo):
   techo = H − 0,50·(H−A), suelo = H − 0,65·(H−A).
3. En las 6 velas siguientes: al cierre de la primera vela cuyo mínimo toque el techo de la zona y cuyo cierre quede
   ≥ suelo → compra a mercado en la apertura siguiente. Si una vela cierra por debajo del suelo, se cancela.
4. SL = B − 0,5 × ATR(14) H1 (bajo la base de la ruptura). Se descarta si el riesgo < 0,5 o > 4 ATR H1.
5. TP único 2 R (equivale al TP2 de la señal). Salida por tiempo a las 48 velas H1.
Sin filtro de tendencia (la señal original iba contra la tendencia D1).

Instrumentos: BTCUSD, GOLD, US100Cash, EURUSD. Mismos datos, costes, muestras (IS ≤ 2022, OOS 2023+ una sola mirada
para quien apruebe IS), criterios 1–5 y regla de despliegue que PROTOCOLO.md v2.
Vecindad: ATR, 20 velas, 6 velas y 48 velas ×0,75/×1,25 (2 ATR y 50–65 % fijos).
