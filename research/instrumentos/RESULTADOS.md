# Estrategia por instrumento — resultados v2 (2026-12-06)

Protocolo: `PROTOCOLO.md` (commit 431afbc, registrado antes de simular). Salida completa: `salida.txt`, `resultados.json`.
Despliegue aplicado por código según la regla pre-registrada: `despliegue.json`.

## Veredicto: ningún candidato aprueba la fase IS en ningún instrumento (el OOS 2023+ sigue sin mirarse)

PF IS por candidato (R medio entre paréntesis):

| | F0 EMA20/80 H4 | F1 Donchian D1 | F2 EMA50/200 D1 + chandelier | F3 RSI2 H4 | F4 RSI2 D1 | F5 rango apertura | F6 GOLD EDGE mín. (M15) |
|---|---|---|---|---|---|---|---|
| Oro | 0.76 (−0.18) | 0.77 (−0.13) | **1.31 (+0.11), n 28** | 0.59 | 0.81 | 0.91 | 0.00 (8 ops, todas perdedoras) |
| Nasdaq | 0.98 (−0.01) | 0.82 | **1.56 (+0.13), n 32** | 0.73 | 1.00 | 0.66 | 1.13 (n 12) |
| EURUSD | 0.77 | 0.51 | 0.65 | 0.69 | 1.00 (+0.00) | 0.73 | 0.88 |
| Bitcoin | 1.00 | 5.77 (n 23) | **3.87 (+0.74), n 15** | 0.41 | 1.63 (n 40) | 0.66 | 0.85 |

F2 es el único con R medio > 0 y que aguanta costes ×1,5 y la vecindad de parámetros en oro, NAS y BTC, pero con muy
pocas operaciones (t < 2,3) y negativo en los años planos/bajistas de oro y NAS. Sin ventaja demostrada.

## Despliegue (regla pre-registrada)
| Instrumento | Estado | Estrategia |
|---|---|---|
| GOLD | INCUBACIÓN | F2 |
| US100Cash | INCUBACIÓN | F2 |
| BTCUSD | INCUBACIÓN | F2 |
| EURUSD | SOLO ANALIZA | — |

## Adaptaciones en vivo (mesa/estrategia_f2.py)
- Misma re-muestra e indicadores que el simulador; test de paridad día a día (`tests/test_f2_vivo.py`).
- TP de seguridad a 10 ATR (el filtro duro exige SL y TP). Medido en IS: oro PF 1.31→1.29, NAS igual, BTC 3.87→3.66.
- La señal diaria solo vale hasta 3 velas H1 después del cierre del día (la simulación entra en la apertura siguiente).
- Sentimiento (BTC) y noticias pueden bajar la confianza 80 de la señal (no estaba en la simulación).
- Riesgo de incubación 0,10 %; si el lote mínimo arriesga más, se admite el lote mínimo solo si no pasa del tope
  del usuario (RIESGO_PCT, 0,25 %). Con la cuenta de ~88 k USD y el stop de 3 ATR D1, el lote mínimo arriesga
  oro ≈ 311 USD (0,35 %), NAS ≈ 240 USD (0,27 %), BTC ≈ 101 USD (0,11 %): **hoy solo BTC puede abrir**.
