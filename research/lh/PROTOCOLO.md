# LH — H4–M1 LIQUIDITY HUNTER · protocolo de validación

**Estado actual: `SOMBRA`.** Detecta, registra y se puede mirar en el panel. **No opera.**
No pasa a `EXPERIMENTAL` hasta que este protocolo dé resultado, y se registra ANTES de correrlo
para que no se pueda elegir el resultado a posteriori.

## Por qué existe esta familia

La autopsia de las 10 operaciones del CONSENSO del 7-dic-2026 (−364,62 USD, 3 ganadas, R medio −0,49)
encontró tres fallos concretos:

| Fallo medido | Lo que LH impone |
|---|---|
| 3 de 10 vendieron por debajo del rango entero de la hora siguiente | entrada solo tras barrido **y recuperación** del nivel |
| en 3 de 10 el mejor momento fue el minuto cero | CHOCH/BOS confirmado **antes** de entrar |
| 0 de 10 llegaron a +1 R con el objetivo en +2 R | objetivo **0,5–1 R** |
| stop a 1,5 ATR, golpeado por ruido (MAE −0,95 R en 4 de 10) | stop **detrás de la mecha del barrido** |
| el Nasdaq abrió 6 veces la misma idea | **una entrada por vela H4** |

El cambio de fondo: el consenso vota sobre indicadores («hay condiciones»); LH espera un evento
(«ha pasado algo»).

## Hipótesis que se prueba

> Tras un barrido de liquidez H4 **recuperado**, un desplazamiento que rompe estructura en M1 y un
> **segundo** retroceso respetado, la continuación tiene ventaja suficiente para pagar un objetivo de
> 0,5–1 R después de costes.

La parte falsable es el **segundo** retroceso. La familia PA ya opera un barrido (patrón BL) sin esa
condición y da PF 0,60–0,71. Si LH no supera claramente a BL, la hipótesis es falsa y no se despliega.

## Métricas y umbrales de aprobación

Se usan los mismos que `mesa/vigilancia.py` aplica para CORTAR una estrategia viva, para que una familia
no pueda nacer ya por debajo del listón que la mataría:

| Métrica | Umbral para aprobar |
|---|---|
| Operaciones (n) | ≥ 200 por instrumento |
| Profit Factor | ≥ 1,25 **después** de spread y comisiones reales |
| Expectativa (R medio) | > 0 con **t ≥ 2,0** |
| Caída máxima | ≤ 6 R (el límite de `regla_corte`) |
| Racha de pérdidas | ≤ 8 |
| Acierto | se mide, no se exige: con TP 1 R hace falta > 50 % + costes |

Que quede dicho antes de medir: **con TP 0,5 R hace falta más del 67 % de acierto solo para empatar**,
antes de spread. Es la trampa que el propio encargo señala y la primera que hay que comprobar.

## Pasos

1. **IS** (in-sample): 60 % más antiguo de la muestra, por instrumento. Ajuste de parámetros aquí y solo aquí.
2. **OOS** (out-of-sample): 40 % restante, con los parámetros congelados del paso 1. Sin tocar nada.
3. **Walk-forward**: ventanas móviles, para ver si los parámetros aguantan fuera de su trozo.
4. **Costes reales**: spread del instrumento y deslizamiento. Si una variante solo gana sin costes, se descarta.
5. **Por sesión**: Asia / Londres / Nueva York por separado. Si solo funciona en una, se despliega solo ahí.
6. **COMPRA vs VENTA por separado**: una estrategia que solo funciona en un lado es media estrategia.
7. **Barridos que continúan**: qué porcentaje de barridos detectados acaba en continuación. Es el número
   que dice si la premisa es cierta, independientemente de la ejecución.
8. **Sombra en demo**: con el detector ya desplegado en SOMBRA, comparar sus señales en vivo con las del
   backtest sobre las mismas velas. Si divergen, hay un fallo de paridad y se para.

## Reglas de seguridad que lleva el módulo

- Una posición por instrumento y una entrada por vela H4 de contexto.
- Sin barrido confirmado **y recuperado**, no hay entrada.
- No se persigue una confirmación que ya pasó (más de 2 velas M1).
- El stop no se amplía nunca.
- Salida por tiempo a las 4 h.
- Respeta el stop diario y el tope de spread de la Mesa, como cualquier otra familia.

## Decisión

- Pasa los 8 pasos → `EXPERIMENTAL` en demo, riesgo 0,10 %, con la regla de corte de `vigilancia.py` activa.
- No los pasa → se queda en `SOMBRA` y se documenta por qué. Igual que PA, que no aprobó y por eso
  solo opera por petición expresa del usuario y con aviso.
