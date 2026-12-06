# Estrategia por instrumento (GOLD, US100Cash, EURUSD, BTCUSD) — protocolo v2 pre-registrado

Registro: 2026-12-06, ANTES de simular las versiones v2 y de ver ningún resultado de NAS/EUR/BTC.
Pedido del usuario: "construye para cada uno la estrategia, realiza pruebas, conéctate a MT5 y deja funcionando".

Aviso de transparencia: el oro ya se miró con el protocolo v1 (research/oro, IS 2016-2022, ninguno aprobó).
Repetirlo en v2 es una segunda mirada a los mismos datos IS; se informa así. El OOS del oro (2023+) sigue sin mirarse.

## Datos
- H1 BID de XM, ~10 años (`data/<sym>_h1_multi.csv`); BTC desde 2019-04.
- M15 BID de XM (`data/<sym>_m15.csv`): lo máximo que da el terminal (oro/NAS desde 2024-10, EUR desde 2024-11, BTC desde 2025-07).

## Costes (todos, por instrumento; `data/specs_instrumentos.json`)
- Spread = máx(mediana histórica de las velas, spread actual). Deslizamiento = 0,2 × spread en cada entrada y en cada salida por stop.
- Swap: el actual de XM convertido a precio por noche y **escalado con el precio** (swap_hoy × precio_entonces / precio_hoy)
  (corrige el defecto de v1). Swap positivo: **no se acredita** (0). Noche triple según XM (oro/EUR miércoles, NAS viernes;
  BTC cobra cada noche, sin triple).
- SL primero si SL y TP en la misma vela; gaps: salida a la apertura. Decisión al cierre, ejecución a la apertura siguiente.

## Candidatos (parámetros fijos; los mismos para los 4 salvo las horas de sesión de F5)
- F0 cruce EMA20/80 H4, SL 1,5 / TP 3 ATR H4 (regla actual de la mesa).
- F1 Donchian D1 20/10, stop 2 ATR20.
- F2 EMA50/200 D1 + chandelier 3 ATR22 (+ reentrada en nuevo extremo de 20 días).
- F3 RSI2 H4 a favor de EMA200 H4, salida SMA5 o 10 velas, stop 2 ATR.
- F4 RSI2 D1 a favor de SMA200 D1, salida SMA5 o 10 días, stop 2,5 ATR.
- F5 ruptura del rango de apertura, TP 1,5 R, cierre forzado:
  - GOLD, EURUSD, BTCUSD: rango 01:00–08:59 servidor, entradas decididas al cierre de velas 09–13, cierre 22:00.
  - US100Cash: rango = vela H1 de las 16:00 servidor (apertura NY 16:30), entradas decididas al cierre de velas 17–19, cierre 22:00.
  - Filtro de rango 0,25–2 ATR(14) D1 del día anterior.
- F6 "GOLD EDGE mínimo" (SMC) en M15, para los 4:
  1. Sesgo H4: alcista si cierre H4 > EMA50 H4 y EMA50 sube respecto de 3 velas antes; bajista al revés; si no, nada.
  2. Liquidez: máximo/mínimo del día de servidor anterior y del rango 01:00–08:59 del día.
  3. Barrido (compra): una vela M15 entre 09:00 y 19:59 hace mínimo por debajo de un nivel y cierra por encima (venta: espejo).
  4. CHOCH: en las 12 velas M15 siguientes, un cierre por encima del último máximo fractal (2 velas a cada lado) confirmado antes del barrido.
  5. FVG: entre el barrido y el CHOCH existe un hueco de 3 velas (mín[k] > máx[k-2]) cuya vela central tiene cuerpo ≥ 0,8 ATR(14) M15. Se usa el más reciente.
  6. Entrada: en las 8 velas tras el CHOCH, al cierre de una vela que tocó el punto medio del FVG y cerró por encima de su base → mercado a la apertura siguiente.
  7. Stop: mínimo del barrido; descartar si el riesgo < 0,5 o > 3 ATR(14) M15. TP 2 R. Cierre forzado 21:45 servidor. Máx. 2 operaciones/día.

## Muestras
- H1 (F0–F5): IS hasta 2022-12-31 (BTC: 2019-04..2022); OOS 2023-01-01..fin, una mirada solo para quien apruebe IS.
- M15 (F6): IS = primer 60 % del tiempo disponible; OOS = último 40 %.

## Criterios (todos)
IS: (1) n ≥ 60 (F6: n ≥ 40); (2) PF ≥ 1,20, R medio > 0 y t ≥ 2,3; (3) H1: R medio ≥ 0 en los años IS en que el
instrumento cambió < +5 % (planos o bajistas); F6: R medio ≥ 0 en las dos mitades del IS; (4) todos los periodos ×0,75 y ×1,25: PF IS ≥ 1,0;
(5) costes ×1,5: PF IS ≥ 1,05.
OOS: PF ≥ 1,15, R medio > 0, drawdown ≤ 20 R. Se informa largo/corto.

## Regla de despliegue (fijada ahora, la aplica el código sin elegir a mano)
- Si aprueba IS+OOS → **VALIDADA**: opera en la cuenta DEMO con riesgo 0,25 %. Si aprueban varias, la de mayor t IS.
- Si ninguna aprueba → **INCUBACIÓN** con el candidato de mayor t IS **solo si** su R medio IS > 0 y su PF IS con costes ×1,5 ≥ 1,0:
  opera en DEMO con riesgo reducido 0,10 % y queda marcado "sin ventaja demostrada" en panel y Telegram.
- Si tampoco → **SOLO ANALIZA**: los agentes siguen trabajando y avisando, pero no abren órdenes en ese instrumento.
- Límites de la mesa sin cambios (1 posición y 3 ops/día por instrumento, stop diario −1 % global, MODO=demo).
