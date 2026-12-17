# ADR-0023 · El veto de tendencia que se midió no es el que corre

**Estado:** aceptada (17-dic-2026) · **Grado:** A la medición corregida · **B** la retirada del veto

Corrige el grado A que [ADR-0019](0019-don-opera-con-filtros-que-no-se-midieron.md) le dio al veto de
tendencia. Aquel ADR decía «la sospecha de que este veto estuviera estrangulando a DON es falsa,
queda cerrada, y no hay que volver a mirarla». Hay que volver a mirarla.

## Contexto

El 17-dic-2026, a las 16:00 UTC, DON produjo **la segunda señal de su vida**: una ruptura del máximo
de 150 velas H1 en US100Cash, entrada 27.075,92, SL 26.901,00, R:R 7,85. La Mesa la vio, la evaluó y
no la abrió:

```
vetos             contra tendencia (H4/D1)
tend_h1 0 · tend_h4 0 · tend_d1 -1
motivo_ejecucion  descartada (edad 0.3 min / movimiento +0.00 ATR) — vetada al nacer: contra tendencia (H4/D1)
```

Mecánicamente, impecable: el veto hizo lo que le toca. Lo que no cuadraba era otra cosa. Horas antes,
ese mismo día, se había retirado de DON el veto de noticias ([ADR-0021](0021-don-sin-veto-de-noticias.md))
apoyándose en que el **otro** veto, el de tendencia, estaba medido y era inocuo: 1,2 % de señales
tumbadas, 0,0 R de efecto sobre 1.427 operaciones. Un filtro que tumba el 1,2 % no debería llevarse
la primera señal que aparece.

Al reproducir el veto sobre esa señal con la fórmula de `research/don/vetos.py`, la fórmula decía que
**no la tocaba**: `tend_d1 = 0`. El radar en vivo decía `tend_d1 = −1`. Las dos no pueden tener razón.

## Decisión

**Se corrige `research/don/vetos.py` para que calcule la tendencia como la calcula el código que
opera, y se da por inválida la medición sobre la que ADR-0019 concedió el grado A.**

**El veto de tendencia se retira de DON** (decisión del usuario, 17-dic-2026). Las demás familias
que lo llevaban lo conservan; F2 y el consenso nunca lo tuvieron, porque su propia lógica ya mira la
tendencia.

Con esto DON vuelve a operar, por fin, la estrategia que se validó: ruptura Donchian + régimen, solo
compras, trailing ATR, **sin ningún veto encima**. Es el mismo movimiento que ADR-0021 hizo con el
veto de noticias, y por la misma razón: la carga de la prueba la tiene el filtro añadido, no la
estrategia de 24 años. La diferencia es que aquí sí hay número — 64,9 R — mientras que el de noticias
sigue sin poder medirse.

La retirada se implementa igual que la otra, en una función con nombre y cubierta por pruebas
(`runner.veta_tendencia`), y no en una expresión suelta dentro de `_ciclo`.

## Evidencia

### El fallo

`_tendencia` (mesa/strategy.py:111) compara contra el cierre de la vela de **su** temporalidad:

```python
c = df["close"]                      # df son velas H4 (o D1) YA CERRADAS
f, s = ema(c, fast).iloc[-1], ema(c, slow).iloc[-1]
last = c.iloc[-1]                    # <-- el cierre de la última vela H4/D1
if last < f < s: return -1
```

`research/don/vetos.py:tendencias` calculaba las mismas dos EMAs sobre las mismas velas resampleadas
—ahí no había error— pero comparaba contra `h1["close"]`, el cierre **H1** del momento. Una línea.

El par de medias es idéntico en las dos, así que la diferencia solo asoma cuando el precio se mueve
dentro de la vela grande lo bastante para cruzar la media rápida sin que el cierre de esa vela lo
haya hecho. Es decir: justo en las rupturas, que es cuando DON opera.

### Verificación contra el radar en vivo

Las dos fórmulas y el radar real, sobre los cuatro instrumentos el 17-dic a las 17:00:

| | radar en vivo | fórmula de la investigación | fórmula corregida |
|---|---|---|---|
| BTCUSD | h4 −1 · d1 −1 → **veta** | h4 −1 · d1 −1 → veta | h4 −1 · d1 −1 → veta |
| **US100Cash** | h4 0 · d1 **−1** → **veta** | h4 0 · d1 **0** → *no veta* | h4 0 · d1 **−1** → veta |
| GOLD | h4 −1 · d1 −1 → **veta** | h4 −1 · d1 −1 → veta | h4 −1 · d1 −1 → veta |
| ETHUSD | h4 0 · d1 −1 → **veta** | h4 0 · d1 −1 → veta | h4 0 · d1 −1 → veta |

La fórmula corregida coincide con el radar en los cuatro. La de la investigación falla exactamente en
el instrumento que dio la señal. No es una coincidencia afortunada: es el caso en que las dos
fórmulas se separan, y es el caso en que DON opera.

### Lo que cambia el número

Mismos datos, mismo motor, misma señal DON desplegada; lo único que cambia es qué precio va delante
del `<`:

| | señales que tumba (medido) | señales que tumba (real) | R total sin veto | con el veto medido | **con el veto real** |
|---|---|---|---|---|---|
| BTCUSD | 1,4 % | **7,8 %** | +252,1 | +241,6 | **+239,6** |
| GOLD | 0,0 % | **1,9 %** | +179,5 | +179,5 | **+181,2** |
| US100Cash | 0,5 % | **3,8 %** | +203,0 | +209,5 | **+172,2** |
| ETHUSD | 2,6 % | **10,6 %** | +239,4 | +243,4 | **+216,1** |
| **cartera** | **1,2 %** | **6,0 %** | **+874,0** | **+874,0** | **+809,1** |

El veto no es inocuo: tumba cinco veces más señales de lo que se creía y cuesta **64,9 R de cartera**,
un 7,4 % del total, sobre 10-25 años. Por instrumento, el daño es US100Cash (−30,9 R) y ETHUSD
(−23,3 R); en GOLD sigue siendo favorable (+1,8 R).

Reproducible con `python research/don/vetos.py`. `tendencias(h1, cierre_h1=True)` recupera la fórmula
vieja para poder comparar.

### El guardián que faltaba

`tests/test_veto_tendencia_replica_el_vivo.py` compara las dos implementaciones **sobre datos**, en
~200 instantes por temporalidad, con un control negativo que exige que la fórmula vieja **sí**
discrepe — si dejara de hacerlo, la prueba habría dejado de vigilar algo y lo dice. Es el patrón nº5
de [PUNTOS-EN-COMUN](../PUNTOS-EN-COMUN.md), ahora en su quinta aparición y por primera vez en
`research/` en vez de en `tests/`.

## Lo que cuesta

- **Dos días operando con un grado A falso**, del 15 al 17-dic. Caro no salió —DON no abrió nada—
  pero por suerte, no por diseño.
- **Pone en duda el método, no solo este número.** Si `vetos.py` replicaba `_tendencia` en vez de
  llamarla, hay que suponer que otros guiones de `research/` replican otras cosas. Esta corrección
  arregla una; no arregla el patrón. Revisar el resto de `research/` por réplicas silenciosas es
  trabajo pendiente y no se ha hecho.
- **ADR-0019 queda parcialmente desmentido**, y con él la frase «no hay que volver a mirarla». Se
  conserva entero: un ADR que se borra es un ADR que no enseña nada.
- **Retirar el veto no es gratis.** Los 874,0 R «sin veto» son el mismo backtest que validó la
  familia, así que no es terreno nuevo; pero **GOLD empeora 1,8 R** al quitarlo (era el único
  instrumento donde el veto aportaba), y la caída de cartera sin veto no se ha vuelto a medir con el
  detalle de la confirmación del 8-dic. Por eso la retirada es **grado B y no A**: el número está
  medido y es grande, pero el protocolo completo —percentil por instrumento, walk-forward, Monte
  Carlo de la caída— no se ha rehecho sobre la variante sin veto.
- **Más señales es más exposición.** DON pasa de ~91 a ~97 señales al año. Al 0,10 % por operación
  eso sube el riesgo anual en proporción, y la caída esperada con él.
- **DON ya no lleva NINGÚN veto.** Entre esto y ADR-0021, la única familia validada opera ahora sin
  red salvo los filtros duros de riesgo (spread, SL mínimo, cupos, cierres ajenos). Es lo que se
  midió, pero conviene saberlo dicho: ya no queda un filtro intermedio que atrape un error de la
  estrategia.

## Cómo se revierte

La corrección de la investigación: `tendencias(h1, cierre_h1=True)` o deshacer el cambio en
`research/don/vetos.py`. No hay motivo — `tests/test_veto_tendencia_replica_el_vivo.py` se pondría
rojo y tendría razón.

El veto en vivo, si el usuario decide quitarlo: añadir `"DON"` a la tupla de
`veto_tendencia=origen not in ("F2", consenso.FAMILIA)` en `mesa/runner.py`. Es la misma línea que
ADR-0019 señalaba como «no hay motivo para hacerlo». Ahora hay 64,9 R de motivo.
