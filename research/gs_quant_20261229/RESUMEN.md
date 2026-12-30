# ¿Sirve gs-quant para la Mesa? — 29-dic-2026

**Como dependencia, no. Como fuente de ideas, una de ocho.** El [protocolo](PROTOCOLO.md) se escribió antes de medir.

## Qué es utilizable

gs-quant 3.0.7 (Apache-2.0) es sobre todo el cliente de la plataforma Marquee: precios, datos, optimizador, riesgo y motor de
backtest piden credenciales de cliente institucional. Sin ellas queda la estadística (`timeseries`). Incluso `sharpe_ratio` pide sesión.
Instalado ocupa 486 MB. Aquí solo se usó en un entorno aparte.

## Las ocho hipótesis (3.374 operaciones H1, neto de spread y swap)

Base: Sharpe 1,34 y R/caída 13,6.

| | Sharpe | R/caída | Percentil placebo | Veredicto |
|---|---:|---:|---:|---|
| A Tamaño por volatilidad (0,5-1,5) | +0,08 | +0,4 | 100 | roza: empeora la caída en 2013-2020 |
| B Tamaño por correlación | −0,03 | −1,6 | 60 | no |
| C Freno en caída | −0,09 | +0,9 | 46 | no: recorta justo antes de recuperar |
| D Paridad de riesgo | +0,01 | −0,1 | 64 | no |
| E Fuera si RSI > 70 | −0,13 | −4,2 | 52 | no: quita las mejores rupturas |
| F Fuera si MACD en contra | −0,33 | −7,3 | 8 | no |
| G Fuera si sale de Bollinger | −0,07 | +0,2 | 64 | no |
| H Fuera cerca de empleo o Fed | −0,02 | +1,0 | 21 | no: solo son 23 operaciones |

**Segunda ronda:** A «solo recortar» (0,5-1) mejora las dos mitades y replica fuera de donde se eligió. Se adopta con sus límites en
[ADR-0031](../../docs/adr/0031-recorte-por-volatilidad.md).

## Lo más importante no venía de gs-quant

**El H1 de XM trae velas diarias en los años viejos**, una por día: GOLD hasta may-2013, US100Cash hasta jun-2016, BTCUSD hasta may-2017.
Un canal de 200 «horas» eran 200 días. Con H1 real:

| | Archivo entero | Solo H1 real |
|---|---|---|
| DON BTCUSD | +160 R, t 2,61 | **+92 R, t 1,63** |
| DON GOLD | +137 R, t 2,53 | +115 R, t 2,20 |
| MOM BTCUSD | +195 R, t 2,51 | **+139 R, t 1,85, percentil 87** |
| DON US100Cash · DON ETHUSD · ORB GOLD | sin cambio relevante | t 2,66 · 2,52 · 2,41 |

DON junta aguanta: 1.535 operaciones, t 4,52. `banco.py` ya descarta ese tramo. **Queda por comprobar en el equipo de Shaken** si
`market.db` y `data/universo/*.csv` lo tienen; el CSV de oro sí lo parece: 83.757 velas para 25 años, cuando H1 real daría unas 150.000.

    select strftime('%Y', ts, 'unixepoch') a, count(*) from bars where symbol='XAUUSD' and tf='H1' group by a;

Unas 260 velas al año son diarias; unas 5.900 son H1.

**Corrección propia:** ADR-0025 y ADR-0028 decían que ORB pierde en 2001-2016. Es 2013-2016: antes no hay ninguna operación.

## Otros contrastes

- EMA de la Mesa y de gs-quant: idénticas. Bollinger difiere solo en la desviación (poblacional frente a muestral); no es un error.
- **`trend`, `seasonally_adjusted` y `smooth_spikes` de gs-quant miran el futuro:** el valor de ayer cambia con los datos de hoy. No usar en backtests.

## Límites

- Empleo: BLS no permite descargas automáticas; las fechas salen de la regla de su calendario. En oro la vela de esa hora mide 4,6 ATR
  frente a 2,1 una semana después. No recoge aplazamientos.
- Se quitan operaciones sin modelar bloqueos entre familias. Swap de hoy en toda la historia. Los lotes mínimos de la prueba por tamaño
  de cuenta son supuestos (ETHUSD y US100Cash, 0,1).
- AGIL no se probó: solo hay 4 años de M15.

## Repetirlo

`MESA_VELAS=<carpeta de H1>` y, aquí, `contaminacion.py`, `ronda1.py`, `ronda2.py`, `replica.py` (con `MESA_VELAS_EXTRA`), `don_limpio.py`
y `contrastes.py`. Necesita `gs-quant numba pyarrow` en un entorno aparte.
