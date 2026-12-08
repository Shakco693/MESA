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


---

## Forense del 8-dic-2026: por qué PA gana un día y pierde al siguiente

Pregunta del usuario tras perder las 4 operaciones del día: ¿es el stop? ¿entra tarde? ¿el lotaje?

### El lotaje está bien calculado, pero amplifica

Las 14 operaciones en vivo (6-dic a 8-dic) fueron de **0,08 a 0,48 lotes, 6x de variación**. El riesgo en
dólares es constante (~83 USD, 0,10 % del balance): los lotes varían porque **los stops varían de 0,89 a
2,94 ATR(M15)**. Stop corto → lote grande, mismo riesgo. El dimensionado es correcto.

El efecto secundario sí importa: las dos pérdidas mayores del día fueron los dos lotes mayores (0,48 y 0,36),
con los stops más cortos (0,89 y 1,25 ATR). Un stop corto vive dentro del ruido.

| grupo | n | gana | neto |
|---|---:|---:|---:|
| stop ancho (≥1,67 ATR15), lote medio 0,13 | 7 | 4 | **+63,34** |
| stop estrecho (<1,67 ATR15), lote medio 0,28 | 7 | 3 | +21,27 |

### La hipótesis que parecía oro… y que el histórico tumbó

En las 14 operaciones en vivo la separación era perfecta: **ninguna ganadora bajó de −0,41 R y ninguna
perdedora se quedó por encima de −0,97 R**. Parecía que cortar a −0,5 R eliminaba las perdedoras sin tocar
ninguna ganadora.

Probado sobre las **5.221 operaciones** del histórico completo (M15, feb-2024 a dic-2026): **falso**.

| regla | n | PF | acierto | R medio | total R | t |
|---|---:|---:|---:|---:|---:|---:|
| tal como está (SL 1 R) | 5 221 | 0,67 | 25,3 % | −0,195 | −1 016,8 | −12,53 |
| cortar a −0,4 R | 5 221 | 0,53 | 11,1 % | −0,156 | −816,8 | −17,44 |
| cortar a −0,5 R | 5 221 | 0,62 | 14,8 % | −0,149 | −779,9 | −14,01 |
| cortar a −0,6 R | 5 221 | 0,63 | 17,3 % | −0,163 | −852,2 | −13,85 |
| cortar a −0,75 R | 5 221 | 0,65 | 20,7 % | −0,176 | −919,9 | −13,22 |

**El 41 % de las ganadoras (548 de 1 323) llega a −0,5 R o peor antes de ganar.** La separación limpia de las
14 operaciones en vivo era casualidad del tamaño de muestra. Ningún nivel de corte vuelve a PA rentable.

### La respuesta de verdad

No es el stop, no es el lotaje y no es que entre tarde. **PA pierde 0,195 R por operación de media sobre
5.221 operaciones, con t = −12,53.** Eso no es ambiguo: es una ventaja negativa medida con certeza.

La «inconsistencia» no es un fallo que arreglar. Es lo que se ve cuando se miran 14 tiradas de una moneda
cargada en contra: el +449,82 del 7-dic fueron cuatro take profits seguidos con suerte; el −326,79 del 8-dic
es el comportamiento normal. Con el dimensionado actual, lo esperable es perder ~17 USD por operación.

Esto ya estaba escrito en `despliegue.json` desde el principio —*«NO aprobó el protocolo: backtest negativo,
PF 0,56-0,81»*— y opera solo porque el usuario lo pidió expresamente el 6-dic-2026.
