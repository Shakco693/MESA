# Investigación ORO — resultados (2026-12-06)

Protocolo: `PROTOCOLO.md` (commit ff07bea, registrado antes de simular). Código: `sim.py`, `familias.py`, `correr.py`;
tests en `tests/test_oro_sim.py` (costes, SL primero, gaps, swap triple, sin mirar al futuro). Detalle: `resultados.json`.

## Veredicto: NINGÚN candidato aprueba la fase IS (2016-10 .. 2022). El OOS no se miró.

| Candidato | n IS | PF IS | R medio | t | Años planos/bajistas (2018, 2021, 2022) | Vecindad PF (×0.75 / ×1.25) | Costes ×1.5 |
|---|---|---|---|---|---|---|---|
| F0 control (producción: cruce EMA20/80 H4) | 136 | 0.70 | −0.23 | −2.0 | −0.23 | 0.72 / 0.74 | 0.66 |
| F1 Donchian D1 20/10 | 47 | 0.40 | −0.41 | −2.3 | −0.33 | 0.71 / 0.44 | 0.24 |
| F2 EMA50/200 D1 + chandelier | 28 | 0.89 | −0.04 | −0.2 | −0.26 | 0.97 / 0.99 | 0.64 |
| F3 RSI2 H4 | 436 | 0.56 | −0.14 | −4.8 | −0.12 | 0.61 / 0.58 | 0.48 |
| F4 RSI2 D1 | 53 | 0.68 | −0.08 | −1.1 | −0.08 | 0.47 / 0.89 | 0.57 |
| F5 ruptura rango asiático | 908 | 0.91 | −0.04 | −1.2 | −0.04 | 0.91 / 0.91 | 0.82 |

## Diagnóstico (no cambia el veredicto)
- Sin swap: F1 PF 1.10 (+0.05 R), F2 PF 1.65 (+0.21 R, solo 28 ops, t bajo), resto < 1. Ninguno aprobaría ni sin swap.
- Defecto reconocido del protocolo: el swap se aplicó como importe fijo en precio (el de hoy, −0,75/noche) a todo el
  histórico; con el oro a 1.300 eso equivale a un tipo ~3 veces mayor que el real de entonces. Penaliza de más a las
  familias D1 de varios días (F1, F2). Aun así, sin swap tampoco pasan (n y t insuficientes).
- F0 (la regla que usa la mesa hoy) pierde en IS con los costes reales del oro: −0,23 R/operación.

## Consecuencia según el protocolo
El oro no tiene estrategia validada: según la regla pre-registrada debería quedar "solo analiza" en la mesa.
Aplicarlo lo decide el usuario (pidió operar oro en demo).
Siguiente hipótesis posible (nueva, a pre-registrar): tendencia D1 con swap proporcional al precio, con más
historia (otra fuente de datos) para tener n suficiente.
