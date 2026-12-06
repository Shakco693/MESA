# PA (acción del precio) BTCUSD — protocolo pre-registrado (2026-12-06, antes de simular)

Pedido del usuario: familia PA para BTCUSD (M15 + confirmación M5, filtro de tendencia H1), activar solo los patrones
con PF ≥ 1,15 fuera de muestra y ≥ 0,5 operaciones/día.

## Datos (lo que realmente hay en el terminal XM)
- M15 BTCUSD: 2024-02-07 → 2026-12-06 (`data/btcusd_m15_largo.csv`). **No hay M15 de 2022–2023.**
- M5 BTCUSD: 2025-12-26 → 2026-12-06 (`data/btcusd_m5.csv`).
- Muestra (IS): 2024-02-07 → 2024-12-31. Fuera de muestra (OOS): 2025-01-01 → 2026-12-06.
- Costes: spread 40 USD, deslizamiento 8 USD en la entrada y en los stops, swap XM escalado con el precio.

## Reglas comunes (lado comprador; el vendedor es simétrico)
- Tendencia H1 = signo(EMA50 − EMA200) de la última vela H1 cerrada (re-muestra de M15). Solo a favor.
- ATR14 M15. Stop detrás de la estructura, a ≥ 1 ATR de la entrada; si quedaría a > 3 ATR, no se opera.
- TP = máx(1,5 R, 3 × spread = 120 USD). Break-even al llegar a +1 R (efectivo desde la vela siguiente). Salida por tiempo a las 8 h.
- Una posición por patrón a la vez; máximo 6 entradas por día por patrón.
- N = 20 velas M15.

## Patrones (señal al cierre de la vela M15 j)
- **RR ruptura y retesteo**: una vela b cierra sobre L = máximo de las N anteriores; en ≤ 8 velas una vela j toca
  L + 0,2 ATR o menos y cierra sobre L y alcista. Stop = mínimo desde b+1 hasta j − 0,1 ATR. Si antes cierra < L − 0,5 ATR, se cancela.
- **BL barrida de liquidez**: mínimo de j < mínimo de las N anteriores (m) y cierre > m en la mitad superior de la vela. Stop = mínimo de j − 0,1 ATR.
- **EP envolvente o pin bar en zona clave**: mínimo de j ≤ mínimo de las N anteriores + 0,5 ATR, y (envolvente alcista sobre vela
  bajista previa, o pin bar con mecha inferior ≥ 2× cuerpo y ≥ 60 % del rango). Stop = mínimo de j − 0,1 ATR.
- **IB inside bar breakout**: j−1 dentro de j−2 (madre); j cierra sobre el máximo de la madre. Stop = mínimo de la madre − 0,1 ATR.

## Dos versiones
- **A (M15)**: entrada a la apertura de la vela M15 siguiente. Se mide en IS y OOS.
- **B (M5, regla en vivo)**: tras la señal, la primera de las 3 velas M5 siguientes que cierre a favor (alcista para compras) confirma;
  entrada a la apertura de la M5 siguiente. Sin confirmación en 3 velas M5 → no hay operación. Solo medible en 2026 (OOS).

## Iteraciones (máximo 5) y criterio de activación
- Las iteraciones se deciden SOLO con el IS de la versión A (no se mira el OOS para ajustar). Un ajuste solo puede cambiar
  N (15/20/30), la tolerancia del retesteo o el margen del stop; si un patrón requiere un valor muy específico (su PF IS con
  N ×0,75 y ×1,25 < 1,0), se descarta.
- Un patrón se activa si: A-OOS PF ≥ 1,15 y ≥ 0,5 ops/día, **y** B-OOS (2026, la regla en vivo) PF ≥ 1,15 y ≥ 0,5 ops/día.
- Si ninguno pasa, PA no se activa (queda registrando señales en sombra con su motivo).
- Se informa por patrón: ops/día, PF, caída máxima (R y % con 0,10 %), neto (R), peor mes.
