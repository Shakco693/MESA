# Vigilancia de estrategias en vivo — reglas pre-registradas (2026-12-06)

Aplica a cada instrumento en INCUBACIÓN o VALIDADA. Solo cuenta operaciones propias de la mesa (magic 7700000)
de ese instrumento abiertas desde la fecha de despliegue (2026-12-06). R de cada operación = resultado neto
(beneficio + swap + comisión) / riesgo inicial en USD (distancia al SL de la orden de apertura × volumen).

## Reglas de corte (cualquiera pasa el instrumento a SOLO_ANALIZA automáticamente)
1. Caída máxima en vivo > máx(2 × caída máxima IS de la estrategia, 6 R).
2. Con ≥ 10 operaciones: R medio < 0 y t < −1,5.
3. Racha de pérdidas consecutivas > 8.
El corte se anota en despliegue.json (estado SOLO_ANALIZA, motivo, fecha) y se avisa por Telegram.
Volver a activar un instrumento cortado es decisión del usuario.

## Informe semanal
Lunes 08:00 (El Salvador), por Telegram: por instrumento, estado, operaciones, R total, R medio,
caída máxima y lo esperado por la prueba (R medio IS), más la distancia a cada regla de corte.

## Revisión OOS de las incubaciones (añadido 2026-12-06, ANTES de mirar el OOS)
Pregunta del usuario: "por qué no pruebas con la data de MT5 en vez de dejar en incubación".
Se mira UNA vez el OOS 2023-01-01..fin (datos MT5 de XM, mismos costes v2, TP de seguridad 10 ATR como en vivo) de F2
en GOLD, US100Cash y BTCUSD. Regla fijada ahora:
- R medio OOS ≤ 0 → el instrumento pasa a SOLO_ANALIZA.
- R medio OOS > 0 → sigue en INCUBACIÓN (no se valida: falló el IS). No se cambia ningún parámetro según el OOS.
