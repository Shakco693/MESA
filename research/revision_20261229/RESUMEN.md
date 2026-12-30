# Revisión independiente de las estrategias — 29-dic-2026

Simulador escrito aparte del de la Mesa, con velas de XM (H1 real de BTCUSD desde may-2017, GOLD may-2013, US100Cash jun-2016; antes XM solo da velas diarias; hasta oct-2026) y
de Binance para ETHUSD (H1 desde 2017) y para AGIL en cripto (M15 desde oct-2021). Descuenta spread **y swap**. El azar son
300-1.000 carteras con el mismo régimen, lado y gestión.

**¿Es fiel?** `consistencia.py` compara sus señales con `mesa/estrategia_*.evaluar`: 0 desacuerdos en 27.000 velas
(DON, MOM, ORB, SQUEEZE). AGIL usa directamente `agil.evaluar`.

## Resultado neto desde 2021 (AGIL: cripto desde dic-2021; GOLD y US100Cash desde jun-2025)

| Familia | Activo | n | PF | R total | t | Percentil azar | Lectura |
|---|---|---:|---:|---:|---:|---:|---|
| DON | US100Cash | 227 | 1,46 | +76 | 1,95 | 96 | se sostiene |
| DON | BTCUSD | 212 | 1,46 | +78 | 1,88 | 97 | se sostiene |
| DON | ETHUSD | 253 | 1,31 | +66 | 1,49 | 99 | se sostiene |
| DON | GOLD | 179 | 1,37 | +52 | 1,37 | 66 | gana, pero como estar comprado en oro |
| ORB, hora servidor | GOLD | 280 (nov-22→) | 1,47 | +74 | 2,02 | 100 (desde 2016) | la versión validada |
| ORB, hora UTC | GOLD | 394 | 0,90 | −26 | −0,75 | 3 | la que operaba |
| MOM | BTCUSD | 808 | 1,19 | +100 | 1,51 | 90 | dudosa |
| MOM | GOLD | 339 | 1,23 | +46 | 1,21 | 25 | peor que entrar al azar |
| MOM | ETHUSD | 857 | 1,06 | +35 | 0,56 | 88 | sin ventaja |
| SQUEEZE | BTCUSD | 699 | 1,08 | +36 | 0,62 | 73 | sin ventaja |
| SQUEEZE | ETHUSD | 793 | 0,92 | −42 | −0,71 | 56 | pierde |
| AGIL | BTCUSD | 769 | 1,12 | +67 | 0,93 | 95 | sin significación |
| AGIL | ETHUSD | 789 | 1,00 | −1 | −0,02 | 98 | no gana |
| AGIL | GOLD | 151 | 1,63 | +63 | 1,88 | 92 | prometedora, 17 meses |
| AGIL | US100Cash | 116 | 1,01 | +1 | 0,04 | 76 | no gana |

DON va sin el filtro de spread/ATR, que en vivo está inactivo (ADR-0026).

## Cartera 2021-2026 a 0,10 % por operación (`cartera.py`)

| Mezcla | Al año | Caída máx. | Sharpe |
|---|---:|---:|---:|
| DON sola | +4,8 % | 2,8 % | 1,35 |
| DON + ORB corregida | +6,0 % | 4,1 % | 1,50 |
| Todo H1 como operaba | +7,8 % | 14,2 % | 0,84 |
| Solo MOM + SQUEEZE | +3,4 % | 14,8 % | 0,46 |

## El swap no estaba en el simulador común

`research/montecarlo/base.py` y `gold_lab` descuentan el spread, no el swap. Sobre toda la historia se lleva el 27 % del beneficio
de DON en US100Cash, el 19 % de DON en GOLD, el 33 % de MOM en GOLD y el 14 % de MOM en BTCUSD.

## Probado y descartado

- Apagar AGIL RUPTURA en ETHUSD: pierde 64 R (t −2,29), pero es 1 de 9 combinaciones miradas y no supera Benjamini-Hochberg.
- Cambiar las horas bloqueadas de MOM GOLD a hora de servidor: empeora (percentil 75 → 55).

## Límites

- El swap de dic-2026 se aplica a toda la historia; el del oro y el Nasdaq fue menor con tipos bajos.
- Spread de ETHUSD y de las velas sin dato: el relativo de hoy. Binance no es XM.
- Los parámetros se eligieron mirando parte de estos años: el futuro será peor que la tabla.
- La cartera no modela los bloqueos entre familias del mismo símbolo ni incluye AGIL.

## Repetirlo

`MESA_VELAS=<carpeta>` y, dentro de esta carpeta, `descargar_eth.py`, `descargar_m15.py`, `familias_h1.py BTCUSD`, `orb_hora.py`,
`don_filtro.py`, `eth_h1.py`, `agil_senales.py BTCUSD ETHUSD GOLD US100Cash`, `agil_resultado.py`, `cartera.py`,
`consistencia.py GOLD ORB`. Necesita `pandas numba pyarrow`.
