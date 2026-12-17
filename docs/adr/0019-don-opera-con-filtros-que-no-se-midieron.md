# ADR-0019 · DON opera con tres filtros que nunca se midieron

**Estado:** aceptada (15-dic-2026), **parcialmente desmentida el 17-dic** · **Grado:** A el veto de tendencia — **DESMENTIDO**, ver el aviso · **S** el veto de noticias

> **Aviso (17-dic-2026).** El grado A del veto de tendencia **era falso**: la función de
> `research/don/vetos.py` que lo midió replicaba `mesa/strategy.py:_tendencia` en vez de llamarla, y
> la réplica no era fiel. El veto real tumba el 6,0 % de las señales y cuesta 64,9 R, no el 1,2 % y
> 0,0 R que dice este documento. Ver [ADR-0023](0023-el-veto-de-tendencia-no-era-el-que-se-midio.md).
> Todo lo que este ADR dice del veto de NOTICIAS sigue en pie.

## Contexto

DON es la única familia con ventaja demostrada y lleva desde el 8-dic en ACTIVA. En esos siete días
**no ha abierto una sola operación**: `don_abiertas` sigue en `None`.

La auditoría del 15-dic buscó el motivo en `data/decisiones.csv` (22.309 filas, 8→15-dic). De
19.078 evaluaciones de DON:

| Instrumento | régimen bajista | sin ruptura | señales |
|---|---|---|---|
| BTCUSD | **97,7 %** | 93 | 0 |
| ETHUSD | **92,5 %** | 334 | 0 |
| US100Cash | **89,1 %** | 509 | 0 |
| GOLD | 44,7 % | 2.064 | **1** |

La causa dominante **no es un fallo**: DON solo compra en régimen alcista y tres de los cuatro
instrumentos llevan la semana cayendo. Es el 11 % del tiempo que `CLAUDE.md` ya documenta.

Pero la única señal que sí nació fue rechazada, y el registro decía algo que no cuadraba:

```
2026-12-09T21:00:20Z  GOLD   entrada 3849.88 · sl 3808.82 · tp 4178.38 · rr 7.85
tend_h4 0 · tend_d1 0 · edad 0.3 min · movimiento +0.00 ATR
vetos            noticia de alto impacto reciente
motivo_ejecucion descartada: tarde (edad 0.3 min / movimiento +0.00 ATR) — vetada al nacer: ...
```

Una ruptura válida del máximo de 200 velas, con régimen alcista, R:R 7,85 y entrada sin perseguir el
precio. No llegó tarde: **0,3 minutos no es tarde**. La mató un filtro de noticias.

De ahí la pregunta que importa: **DON se validó en 24 años sin ningún veto, pero en vivo no opera esa
estrategia.** `mesa/runner.py:383` la pasa por el Escéptico, que le añade tres filtros que nunca
entraron en ninguna medición:

1. noticia de alto impacto reciente (`mesa/strategy.py:250`)
2. contra tendencia H4/D1 (`mesa/strategy.py:251`; `veto_tendencia=True` para DON)
3. R:R efectivo < 1,5 — inocuo: DON tiene R:R ≈ 8

Esto incumple la regla 5 del encargo QUANT MASTER: *no modificar DON sin medir primero*. Los filtros
en vivo **son** una modificación.

## Decisión

**El veto de tendencia H4/D1 se queda.** Medido: es inocuo. No se toca nada por él.

**El veto de noticias queda marcado como no medido y pendiente de decisión del usuario.** No se
retira unilateralmente: su efecto es desconocido y retirarlo sin medir repetiría el patrón nº10 de
[PUNTOS-EN-COMUN](../PUNTOS-EN-COMUN.md).

> **Resuelto el 17-dic-2026.** El usuario decidió retirarlo para DON: ver
> [ADR-0021](0021-don-sin-veto-de-noticias.md). Sigue aplicándose a las demás familias, y sigue sin
> medirse — por eso el ADR-0021 es grado S. Este apartado queda como el contexto de aquella decisión.

## Evidencia

`research/don/vetos.py`, mismos datos y mismo motor que el despliegue (`research/montecarlo/base.py`,
H1 de BRAIN con spread real descontado). La réplica sin veto **reproduce la evidencia guardada**, que
es lo que da derecho a creerse la comparación:

| | guardado en despliegue.json | remedido hoy |
|---|---|---|
| GOLD | n 304 · PF 1,81 · R +0,590 · t 2,78 | n 305 · PF 1,81 · R +0,588 · t **2,78** |
| US100Cash | n 424 · PF 1,65 · R +0,479 · t 3,30 | n 424 · PF 1,65 · R **+0,479** · t **3,30** |
| ETHUSD | n 373 · PF 1,75 · R +0,642 · t 3,27 | n 373 · PF 1,75 · R **+0,642** · t **3,27** |

### El veto de tendencia H4/D1 no cambia nada

| Instrumento | señales que tumba | sin veto (validado) | con veto (en vivo) | diferencia |
|---|---|---|---|---|
| BTCUSD | 1,4 % | +252,1 R · t +3,36 | +241,6 R · t +3,22 | **−10,5 R** / 13,9 años |
| GOLD | 0,0 % | +179,5 R · t +2,78 | +179,5 R · t +2,78 | **0,0 R** / 25,5 años |
| US100Cash | 0,5 % | +203,0 R · t +3,30 | +209,5 R · t +3,39 | +6,4 R / 15,2 años |
| ETHUSD | 2,6 % | +239,4 R · t +3,27 | +243,4 R · t +3,34 | +4,0 R / 10,0 años |
| **cartera** | **1,2 %** | **+874,0 R** · R medio +0,612 | **+874,0 R** · R medio +0,620 | **0,0 R** |

Diecisiete operaciones de 1.427 en 10-25 años, y el total de cartera coincide hasta el decimal. El
motivo es geométrico: DON ya exige cierre por encima de la EMA200 H1 **y** ruptura del máximo de
150-200 velas. En ese estado es casi imposible que H4 esté en `close < EMA50 < EMA200`. **Los dos
filtros son redundantes por construcción**, así que el veto no veta.

La sospecha de que este veto estuviera estrangulando a DON era razonable y **es falsa**. Queda
cerrada: grado **A**, y no hay que volver a mirarla.

> **Esto es lo que resultó estar mal.** La sospecha era CIERTA y la medición que la descartó estaba
> rota. «No hay que volver a mirarla» es justo la frase que impidió mirarla durante dos días. Ver
> [ADR-0023](0023-el-veto-de-tendencia-no-era-el-que-se-midio.md).

Sin fuga de futuro: `tests/test_vetos_sin_fuga.py` recalcula las tendencias con la serie recortada en
cuatro puntos y exige el mismo valor, y comprueba que un salto de precio en la vela 500 no altera
nada antes de la 499.

### El veto de noticias: **S — sin medir**

No se puede medir hacia atrás: haría falta histórico de calendario económico de 10 a 25 años y el
proyecto no lo tiene. Lo que sí se sabe:

- está activo el **3,1 %** de los ciclos (688 de 22.314 filas), y por instrumento 7,0 % en BTCUSD,
  2,1 % en US100Cash, 1,8 % en GOLD y 1,2 % en ETHUSD;
- ha matado **1 de 1** señales DON (n=1: no es una tasa, es una anécdota);
- su ventana es de 60 min antes a 30 min después del dato (`mesa/news.py:43`).

**Y hay un motivo para no tratarlo como independiente**: los datos macro salen en punto o y media, y
DON evalúa al cierre de la vela H1. El solape no es aleatorio, está alineado por construcción. Si
además una ruptura de 150-200 velas tiende a ocurrir *con* el dato que la provoca, el veto mordería
desproporcionadamente. Es una hipótesis, no un resultado: **no está medida**.

## Lo que cuesta

Dejar el veto de noticias puesto cuesta un número desconocido de señales en una familia que solo
produce ~97 al año. Si fuera independiente, ~3 señales/año (≈1,8 R/año de ~88 R/año): poco. Si está
correlacionado con las rupturas, bastante más. **No saberlo es el coste real.**

Quitarlo costaría operar algo que tampoco se ha medido con noticias de por medio, y entraría en
terreno del patrón nº10 («aflojar un filtro cuesta dinero», 4 veces). La diferencia es que aquí
quitarlo **restituye** lo validado en vez de aflojarlo: la carga de la prueba la tiene el filtro
añadido, no la estrategia de 24 años.

Dejar el veto de tendencia no cuesta nada medible (0,0 R en cartera).

## Cómo se revierte

- Veto de tendencia: añadir `"DON"` a la tupla de `veto_tendencia=origen not in (...)` en
  `mesa/runner.py:383`. **No hay motivo para hacerlo.**
- Veto de noticias: pasar `noticia_alto_impacto=inf_n.alto_impacto and origen != "DON"` en la misma
  llamada. Requiere decisión explícita del usuario y una forma de medir el efecto después.
- La medición se rehace con `python research/don/vetos.py`.
