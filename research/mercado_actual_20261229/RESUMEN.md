# La Mesa en el mercado actual — ene-2024 a dic-2026

Neto de spread y swap, señales con la lógica de producción. Reglas escritas antes: [PROTOCOLO](PROTOCOLO.md). Decisión: [ADR-0032](../../docs/adr/0032-mercado-actual.md).

## Lo que abre hoy: todo gana, pero no igual

| | n | Acierto | PF | R | t | 2024-25 | 2026 | Percentil azar |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AGIL GOLD | 327 | 33 % | 1,53 | +117 | 2,36 | +75 | +43 | 82 ¹ |
| ORB GOLD | 209 | 46 % | 1,60 | +66 | 2,25 | +45 | +21 | 89 |
| DON GOLD | 107 | 29 % | 1,64 | +51 | 1,65 | +41 | +10 | 58 |
| DIA BTCUSD | 72 | 33 % | 1,93 | +48 | 1,87 | +17 | +31 | 99 |
| MOM BTCUSD | 470 | 32 % | 1,14 | +41 | 0,86 | +36 | +5 | 76 |
| DON ETHUSD | 119 | 29 % | 1,42 | +40 | 1,29 | +38 | +2 | 96 |
| AGIL BTCUSD | 457 | 31 % | 1,12 | +40 | 0,74 | +2 | +38 | 85 ¹ |
| DIA ETHUSD | 69 | 29 % | 1,69 | +36 | 1,48 | +30 | +7 | 94 |
| DON US100Cash | 117 | 25 % | 1,36 | +32 | 1,14 | +17 | +15 | 93 |
| SWEEP GOLD | 158 | 27 % | 1,19 | +19 | 0,68 | +11 | +8 | — |
| AGIL US100Cash | 239 | 33 % | 1,10 | +17 | 0,44 | +11 | +7 | 83 ¹ |
| F2 BTCUSD | 24 | 38 % | 1,63 | +5 | 0,81 | 0 | +5 | sin muestra |
| **DON BTCUSD** | 122 | 22 % | 1,02 | **+2** | 0,08 | +5 | −3 | **49** |

¹ Azar a la misma hora y con el mismo lado y stop; es más exigente que el de las demás filas.

**DON BTCUSD está en el límite:** no gana ni bate al azar. La regla fijada (R ≤ 0) no la pausa por 2 R. Es la primera a vigilar.

## Lo que está pausado: nada vuelve

Para volver hacían falta los dos tramos en positivo, t ≥ 2 y percentil ≥ 95. SQUEEZE BTCUSD +73 R (t 1,74, percentil 83), MOM GOLD
+63 R (t 2,18, percentil 62), MOM ETHUSD +19 R (2026: −17), SQUEEZE ETHUSD +12 R, AGIL ETHUSD +12 R (t 0,24), DON en corto entre −17 y +14 R.

## ¿Acertar la mayoría?

| Salida | Acierto | R 2024-25 | R 2026 |
|---|---:|---:|---:|
| **Actual** | 32 % | **+318** | **+172** |
| Objetivo 3 R | 29 % | +127 | +85 |
| Objetivo 2 R | 38 % | +138 | +52 |
| Objetivo 1 R | 53 % | −100 | +1 |
| Objetivo 0,5 R | **68 %** | **−295** | **−74** |

Cuanto más se acierta acercando el objetivo, más se pierde. La ganadora media vale 2,8 R y la perdedora 1.

## Dónde se perdían señales: en los bloqueos

Las estrategias suman +489 R sueltas y +262 R con una posición por activo. Con dos, +444 R. Detalle en el ADR.
Remuestreo de 12 meses a 0,10 % por operación: mediana +14,6 % (antes +8,5 %), 90 % entre +1,2 % y +29,0 %. **Supone que el futuro se
parece a estos tres años y que se ejecuta como en la simulación. No es una promesa.**

## LH miraba el futuro

De 58 señales en 3,5 meses, las 58 salen antes de que cierre la vela H4 que usan como contexto. Así acierta el 74-77 % a 1 R. Como
funciona en vivo: 0 señales. Corregida: 49 operaciones, −14 R.

## DIA: canal 10 o 20

El 20 va algo mejor en esta ventana (BTCUSD +59 frente a +48 R; ETHUSD +47 frente a +36), pero en el sistema completo no cambia nada
(+263 frente a +262 R) y antes de 2024 empatan. Se queda en 10.

## Límites

- Tres años son un solo ciclo, y en ellos el oro subió mucho: DON GOLD gana como estar comprado (percentil 58).
- Los parámetros de las estrategias se eligieron en parte con estos mismos años.
- AGIL en cripto empieza en feb-2024: XM no da más M15. LH solo tiene 3,5 meses de M1.

## Repetirlo

`MESA_VELAS=<H1>` para `h1.py`, `f2.py` y `dia.py`; `agil.py`, `acierto.py`, `sistema.py` y `bloqueos.py` se corren en la carpeta con
`xm_*_M15.parquet` y `sigxm_*.parquet` (`revision_20261229/agil_xm_senales.py`); `lh.py` necesita `MESA_M1`.
