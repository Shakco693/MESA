# ILMS-PA — protocolo pre-registrado (2026-12-06, antes de simular)

Pedido: "PROMPT MAESTRO — QUANT MASTER MULTI-ASSET" (estrategia ILMS-PA por activo, score 0–100, A ≥ 80, A+ ≥ 90,
RR ≥ 2, walk-forward 60/20/20, ≥ 200 operaciones por activo o INSUFFICIENT_SAMPLE).
Antecedente honesto: F6 (barrido + CHOCH + FVG en M15, oro) y R4 (ruptura + retroceso H1) ya fallaron.

## Datos y costes
- Velas M15 de XM (`data/*_m15.csv`): BTC 2025-07 → 2026-12, resto 2024-10/11 → 2026-12. Hora de servidor (EET).
- Mismo simulador y costes que las rondas anteriores (`research/oro/sim.py`, `research/instrumentos/correr.costes`):
  spread = máx(mediana histórica, actual), deslizamiento 0,2×spread, swap escalado, decisión al cierre, entrada a la apertura siguiente, SL primero.
- **Desvío obligado:** no hay histórico M5 suficiente (≈ 8 meses) → la confirmación se hace en M15 (vela de rechazo en la zona).
  La confirmación M5 no puede validarse con ≥ 200 operaciones; queda declarada como no probada.
- Sin calendario económico histórico: el filtro de noticias no se aplica en la prueba (en vivo sí existe el agente Noticias).

## Reglas (parámetros fijos; `k` escala ventanas y ATR para la vecindad)
Niveles de liquidez por activo (hora servidor):
- GOLD y EURUSD: máx./mín. del día anterior y de Asia (01:00–08:59); barridos válidos 09:00–19:59.
- US100Cash: máx./mín. del día anterior y del premarket (11:00–16:29); barridos válidos 16:30–21:59.
- BTCUSD: máx./mín. del día anterior y de las 24 h previas (96 velas); barridos a cualquier hora.
1. **Barrido**: la vela j perfora un nivel con la mecha y cierra de vuelta dentro (ambos lados; sin veto de tendencia).
2. **CHOCH**: en ≤ 12 velas, cierre más allá del último fractal (2+2) opuesto confirmado antes del barrido.
3. **Desplazamiento** (obligatorio): entre el barrido y el CHOCH, una vela a favor con cuerpo ≥ 1,0 ATR(14) M15.
4. **Zona**: FVG del tramo (vela central con cuerpo ≥ 0,8 ATR) → punto medio; si no hay, Order Block (última vela contraria antes del desplazamiento) → su 50 %.
5. **Confirmación**: en ≤ 8 velas tras el CHOCH, una vela toca la zona y cierra a favor (alcista para compras) fuera del borde lejano de la zona. Entrada a la apertura siguiente.
6. **SL** = extremo del barrido ∓ 0,1 ATR; **TP = 2 R**; se descarta si el riesgo < 0,5 o > 3 ATR. Salida por tiempo a las 48 velas.
   Cierre forzado 22:45 servidor salvo BTC. Máx. 2 entradas por activo y día.
7. **Score 0–100**: barrido 20 + CHOCH 20 + desplazamiento 15 + confirmación 10 (obligatorios = 65) + FVG 10 (OB 5)
   + zona en retroceso 50–79 % del tramo 5 + EMA50/200 H1 a favor 10 + sesgo H4 (EMA50 H4 con pendiente) a favor 10
   + sin persecución (entrada a ≤ 1 ATR de la zona) 5. **Solo se opera con score ≥ 80 (A)**; se informa aparte A+ (≥ 90).
   La tendencia es contexto (puntos), no veto.

## Walk-forward 60/20/20 y criterios (por activo)
Partición cronológica por fecha de la operación: TRAIN = primer 60 % del periodo, VALID = siguiente 20 %, TEST = último 20 %.
No se ajusta nada entre bloques; todos se publican.
- Muestra: total ≥ 200 operaciones. Si no → **INSUFFICIENT_SAMPLE** (no se aprueba, aunque el resultado sea positivo).
- TRAIN: PF ≥ 1,2 y t ≥ 2,0 y R medio > 0.
- VALID y TEST: cada uno PF ≥ 1,1 y R total > 0.
- Vecindad (k ×0,75 y ×1,25) en TRAIN: PF ≥ 1,0. Costes ×1,5 en todo el periodo: PF ≥ 1,05.
- Despliegue si aprueba: INCUBACIÓN 0,10 % (la muestra es de < 2 años; no VALIDADA). Si no aprueba: sin cambios.

## Enmienda 1 (2026-12-06, antes de ver ningún resultado)
Los puntos del score suman 105, no 100 (error aritmético del pre-registro). Se acota a 100. No cambia ninguna
decisión: los umbrales A (≥ 80) y A+ (≥ 90) seleccionan exactamente las mismas operaciones con o sin el tope.
