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


## Bitcoin entra en DON (8-dic-2026)

Bitcoin operaba con **PA**, que el usuario había congelado por «estar funcionando». El forense lo desmintió:
**5.221 operaciones de backtest con PF 0,67, R medio −0,195 R y t = −12,53.** El +449,82 del 7-dic fueron
cuatro take profits seguidos con suerte; el −326,79 del 8-dic es el comportamiento normal de una media
perdedora. PA pasa a **SOMBRA**.

DON en Bitcoin, con los 10,5 años de H1 del BRAIN, es **el mejor de los tres instrumentos**: PF 1,80,
R +0,723, t +3,13, percentil 100 contra 400 carteras aleatorias.

### Por qué NO se adopta el filtro de volatilidad de la S1 del BTC_H1_BREAKOUT

Se probó el `ATR14/ATR100 > 1,2` que usa la estrategia de Bitcoin que ya corre en producción:

| | n | PF | caída | **percentil azar** |
|---|---:|---:|---:|---:|
| BTCUSD sin filtro | 321 | 1,80 | 35,8 R | **100 %** |
| BTCUSD con filtro | 197 | 1,93 | **16,9 R** | 99 % |
| GOLD sin filtro | 398 | 1,71 | 36,4 R | **100 %** |
| GOLD con filtro | 195 | 1,76 | **15,4 R** | **90 %** ← deja de aportar |

El filtro **halva la caída**, lo cual es tentador, pero **no mejora frente al azar**: en el Oro baja del
percentil 100 al 90. Está operando menos, no mejor. Se descarta y se usa **la misma configuración para los
tres**, que es la opción con menos riesgo de sobreajuste.
