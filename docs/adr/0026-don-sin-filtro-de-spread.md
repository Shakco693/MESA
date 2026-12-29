# ADR-0026 · El filtro spread/ATR de DON se apaga antes de que alguien lo active

**Estado:** propuesta (29-dic-2026) · **Grado:** B — medido en los cuatro activos

## Contexto

El 22-dic se añadió a DON `max_spread_atr = 0,12` sin medirlo. Hoy no hace nada: necesita la columna `spread_px` y `MT5.velas` no la trae. Pero bastaría añadirla para activarlo sin que ninguna prueba avisara.

## Decisión

`max_spread_atr` pasa a 0 (apagado). Siguen el tope de spread por instrumento y el SL mínimo en spreads.

## Evidencia

Desde 2021, neto, `don_filtro.py` y `eth_h1.py`:

| Activo | Velas que bloquea | R medio con → sin | Percentil con → sin |
|---|---:|---:|---:|
| BTCUSD | 70 % | +0,01 → +0,37 | 80 → 97 |
| ETHUSD | 89 % | −0,00 → +0,26 | 42 → 99 |
| GOLD | 3 % | +0,31 → +0,29 | 69 → 66 |
| US100Cash | 4 % | +0,38 → +0,34 | 98 → 96 |

## Lo que cuesta

En GOLD y US100Cash se renuncia a 0,02-0,04 R por operación, dentro del ruido. En vivo no cambia nada hoy.

## Cómo se revierte

Poner `max_spread_atr` en `params_por_simbolo` del despliegue, midiéndolo antes.
