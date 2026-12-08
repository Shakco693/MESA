# DON — Ruptura Donchian 200 H1 · protocolo

**Estado: `EXPERIMENTAL`** en GOLD y US100Cash, riesgo 0,10 %. No `ACTIVA`.

## Por qué sí se despliega (a diferencia del consenso)

Es la primera familia del proyecto que supera la prueba que de verdad separa una ventaja de la suerte:
**contra 400 carteras de compras al azar** dentro del mismo régimen alcista.

| | n | PF | acierto | R medio | caída | racha | t | **vs azar** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| US100Cash (12,6 años) | 372 | 1,69 | 28,8 % | +0,499 | 18,7 R | 12 | +3,28 | **percentil 100 %** |
| GOLD (22,5 años) | 398 | 1,71 | 26,1 % | +0,532 | 36,4 R | 14 | +2,89 | **percentil 100 %** |

Con Donchian **50** el Oro salía en el percentil 48 —indistinguible del azar—. Con **200**, los dos lo baten.
El 200 no es un parámetro cualquiera: es lo que separa la señal de la deriva del mercado.

Camino hasta aquí: 396 backtests de 11 familias clásicas descartaron todo lo demás (la reversión a la media
pierde en los tres instrumentos; las ventas no aportan en ninguno, PF 0,96 y 1,02). Después se revalidó con
la historia larga de BRAIN y se adoptó la estructura del `BTC_H1_BREAKOUT` que ya corre en producción:
trailing en vez de TP fijo y 120 velas de tope. Ese cambio solo subió el PF del Nasdaq de 1,29 a 1,69 y
**bajó** la caída máxima de 23,1 R a 18,7 R.

## Reglas

- Entrada: cierre H1 por encima del **máximo de las 200 velas anteriores**, con el cierre por encima de la
  **EMA200**. Solo compras.
- SL inicial **1,5 ATR(14)**. TP de seguridad a 12 ATR (la Mesa exige SL y TP; la salida real es el trailing).
- **Trailing 6 ATR** sobre el máximo alcanzado, con el ATR de la ENTRADA. Nunca afloja.
- Salida por tiempo a **120 velas H1** (5 días).
- Una entrada por vela H1; los topes de cartera y el spread de la Mesa se aplican como a cualquier familia.

## Lo que NO está medido

1. **Walk-forward.** Hay IS/OOS (positivo en los dos) y bloques de 5 años (todos positivos), pero no
   ventanas móviles con reajuste.
2. **Deslizamiento.** Solo está descontado el spread real.
3. **Por sesión.** En la versión de TP fijo, Nueva York aportaba casi todo y Londres era negativo. No se ha
   repetido con trailing.
4. **La caída del Oro es grande**: 36,4 R. Con riesgo 0,10 % son ~3,6 % de la cuenta, aceptable, pero es el
   doble que la del Nasdaq.

Mientras falten los cuatro, se queda en EXPERIMENTAL. La regla de corte de `mesa/vigilancia.py` está activa,
y el despliegue lleva su propio `kill`: caída 20 R o 20 pérdidas seguidas.
