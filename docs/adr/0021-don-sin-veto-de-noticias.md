# ADR-0021 · DON deja de pasar por el veto de noticias

**Estado:** aceptada (17-dic-2026) · **Grado:** S — la decisión restituye lo medido, pero el efecto del veto sigue sin medirse

Resuelve el punto que [ADR-0019](0019-don-opera-con-filtros-que-no-se-midieron.md) dejó abierto
*«pendiente de decisión del usuario»*. Aquel ADR cerró el veto de tendencia con grado A; este cierra
el de noticias.

## Contexto

ADR-0019 (15-dic) encontró que DON, la única familia con ventaja demostrada, no opera en vivo la
estrategia que se validó: `_ciclo` le añadía tres filtros que nunca entraron en ninguna medición. Dos
quedaron resueltos —el de tendencia es inocuo (0,0 R sobre 1.427 operaciones, grado A) y el de R:R es
inalcanzable con R:R ≈ 8—. El de noticias quedó marcado grado S y esperando al usuario.

Dos días después, el 17-dic, la auditoría vuelve a mirar `data/decisiones.csv` (23.547 filas,
5→17-dic) y el cuadro no ha cambiado: **DON ha producido una sola señal en doce días**, y es la misma:

```
2026-12-09 21:00  GOLD   entrada 3.849,88 · sl 3.808,82 · tp 4.178,38 · R:R 7,85
vetos            noticia de alto impacto reciente
motivo_ejecucion descartada: tarde (edad 0.3 min / movimiento +0.00 ATR) — vetada al nacer
```

Una ruptura válida del máximo de 200 velas, en régimen alcista, con R:R 7,85 y 0,3 minutos de edad.
La única que ha habido. El veto se la llevó.

El usuario decide retirarlo para DON.

## Decisión

**El veto de noticias no se aplica a DON. Las demás familias lo conservan.**

La asimetría es deliberada y no es un capricho: DON tiene 24 años de validación *sin* el filtro. Las
demás no tienen nada que el filtro contradiga.

No es «aflojar un filtro» —el patrón nº10 de [PUNTOS-EN-COMUN](../PUNTOS-EN-COMUN.md), cuatro
reincidencias—. Es retirar una modificación no medida que se había añadido encima de algo medido. La
carga de la prueba la tiene el filtro añadido, no la estrategia de 24 años. Esa distinción es la
única razón por la que esto no repite el nº10, y conviene no estirarla a otros casos.

**El veto de tendencia se queda en DON.** Está medido y no cuesta nada.

## Evidencia

Lo que se sabe del veto, de `research/don/vetos.py` y del CSV (ADR-0019, sin cambios):

- activo el **3,1 %** de los ciclos (688 de 22.314 filas); por instrumento 7,0 % BTCUSD, 2,1 %
  US100Cash, 1,8 % GOLD, 1,2 % ETHUSD;
- ha matado **1 de 1** señales DON. Con n=1 eso no es una tasa, es una anécdota — y es la única
  evidencia directa que existe;
- ventana de 60 min antes a 30 min después del dato (`mesa/news.py:43`).

**No se puede medir hacia atrás**: haría falta histórico de calendario económico de 10 a 25 años y el
proyecto no lo tiene. Por eso esto es grado S y no sube: *la decisión no viene acompañada de una
medición, y eso hay que decirlo en voz alta.*

La hipótesis que inclina la balanza, planteada en ADR-0019 y que sigue **sin medir**: los datos macro
salen en punto o y media y DON evalúa al cierre de la vela H1, así que el solape no es aleatorio sino
alineado por construcción. Si además una ruptura de 150-200 velas tiende a ocurrir *con* el dato que
la provoca, el veto mordería desproporcionadamente a DON. Es exactamente lo que se observó el 9-dic,
con una muestra de uno.

### Cobertura

La decisión vivía en una expresión suelta a 380 líneas de profundidad dentro de `_ciclo`
(`noticia_alto_impacto=inf_n.alto_impacto`) que **ninguna prueba tocaba**. Cambiar código sin cubrir
es la mitad de los sustos de este proyecto, así que se extrajo a `runner.veta_noticia(origen,
alto_impacto)` y se cubrió en `tests/test_veto_noticias_don.py` (17 casos): DON exento; las otras
cinco familias siguen vetadas; sin noticia no veta nadie; un origen desconocido **sí** se veta (el
fallo seguro es vetar); DON sigue cayendo por spread y por R:R; y la señal concreta del 9-dic, con
sus números, hoy pasa. Suite completa: 551 pruebas en verde.

## Lo que cuesta

**Lo que cuesta de verdad es que no se sabe lo que cuesta.** Eso no ha cambiado desde ADR-0019 y la
decisión no lo arregla: lo asume.

- Si el veto fuera independiente de las rupturas, quitarlo devuelve ~3 señales/año (≈1,8 R de ~88
  R/año). Calderilla.
- Si está correlacionado —la hipótesis del solape—, devuelve bastante más. No se sabe cuánto.
- En la otra dirección: DON entrará ahora en rupturas que ocurren dentro de la ventana de un dato
  macro. Son, por construcción, las más volátiles y las de peor deslizamiento. El backtest de 24 años
  las incluye todas, así que están dentro de la ventaja medida — pero el **deslizamiento** de 2026 no
  está en ese backtest, y ya se ha visto morder: 35,53 USD sobre +41,74 en Bitcoin los días 7 y 8 de
  diciembre. Ese es el riesgo concreto de este cambio, y es el que hay que vigilar.
- Se pierde simetría: a partir de hoy DON pasa por un Escéptico distinto al de las demás familias.
  Cuesta en que el sistema es menos uniforme de explicar.

**Cómo se mide a partir de ahora.** No hay forma retrospectiva, así que solo queda hacia delante.
`data/decisiones.csv` ya guarda `noticias_alto_impacto` por fila, de modo que cada señal DON que
nazca dentro de una ventana de noticia queda registrada con su resultado. Con la frecuencia de DON
(~97 señales/año, de las que ~3 % caerían en ventana) eso son ~3 casos al año: **no habrá muestra
suficiente para una conclusión en años**. Decirlo ahora evita que dentro de seis meses alguien lea
cuatro operaciones y crea que ha medido algo. Lo que sí se puede revisar antes es el deslizamiento de
esas entradas concretas contra el de las demás, que necesita muchos menos casos.

## Cómo se revierte

Una línea: quitar `"DON"` de `FAMILIAS_SIN_VETO_DE_NOTICIAS` en `mesa/runner.py`. Las pruebas de
`tests/test_veto_noticias_don.py` fallarán y dirán exactamente qué se esperaba — ahí se actualizan,
no antes.

Revertir **sin** un motivo medido devolvería el sistema al estado que ADR-0019 describe como
incumplimiento de la regla 5 del encargo QUANT MASTER. Si se revierte, que sea con un número delante.
