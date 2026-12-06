# Ronda 3 — protocolo pre-registrado (2026-12-06, antes de simular)

Pedido del usuario: "avanza con la construcción de estrategias que generen ganancias". Contexto: v1/v2 sin aprobados;
el usuario opera a mano ventas de rebotes de BTC en tendencia bajista y quiere estrategias que operen.

Mismos datos, costes (spread, deslizamiento 0,2×spread, swap escalado con el precio, swap positivo = 0), muestras
(IS hasta 2022-12-31, OOS 2023+ una sola mirada para quien apruebe IS), criterios IS 1–5 y OOS, y regla de despliegue
que `PROTOCOLO.md` (v2). El IS ya fue visto en v1/v2 por otras familias; las de R3 son nuevas.
Un candidato R3 que apruebe reemplaza al despliegue actual de ese instrumento (VALIDADA > INCUBACIÓN).

## Candidatos (parámetros fijos)
- **R1 Rebote a favor del régimen D1 (H1)** — régimen = signo(EMA50 − EMA200) del último D1 completo.
  Régimen bajista: venta al cierre de la vela H1 en que el RSI(14) H1 vuelve a ≤ 60 tras estar > 60 en la vela anterior.
  Régimen alcista: compra cuando el RSI(14) H1 vuelve a ≥ 40 tras estar < 40. Stop = extremo de las últimas 10 velas
  H1 (incluida la de señal) + 0,5 ATR(14) H1; se descarta si el riesgo < 0,5 o > 4 ATR H1. TP 2 R. Salida por tiempo a las 48 velas H1.
- **R2 Momentum 60 días (D1, semanal)** — al cierre del último día de la semana (viernes; BTC domingo):
  lado = signo(cierre / cierre de 60 días antes − 1). Sin posición: entra; con posición contraria: sale y gira.
  Stop de catástrofe 4 ATR(20) D1 desde la entrada. Sin TP.
- **R3 Deriva de sesión (solo largos)** — GOLD: compra a la apertura de las 01:00 servidor, sale a la apertura de las 09:00.
  US100Cash: compra a la apertura de las 22:00, sale a la apertura de las 16:00 del siguiente día de mercado (paga swap).
  Stop de catástrofe 2 ATR(14) H1. Solo GOLD y US100Cash (hipótesis específicas de esos mercados).

Vecindad (criterio 4): todos los periodos ×0,75 y ×1,25 (umbrales RSI, horas y múltiplos de ATR fijos).
Se publica todo, apruebe o no. Además se informa, por candidato, el riesgo en USD del lote mínimo con el stop mediano
(para saber si cabe en el tope de riesgo de la cuenta).
