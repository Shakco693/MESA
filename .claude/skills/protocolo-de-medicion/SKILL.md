---
name: protocolo-de-medicion
description: Protocolo para medir si una idea de trading tiene ventaja antes de desplegarla en la Mesa. Úsalo siempre que alguien proponga una estrategia, un parámetro nuevo, aflojar un filtro, añadir un instrumento o cambiar una temporalidad.
---

# Protocolo de medición

Nada se despliega en la Mesa sin pasar por aquí. El [grado de conocimiento](../../../docs/CONOCIMIENTO.md)
define los listones; esto define cómo se ganan.

## Las tres preguntas, en este orden

### 1. ¿Gana dinero? (absoluto)

`R medio > 0` y `t ≥ 2` sobre **n ≥ 100** operaciones con costes reales descontados.

Sin esto no se sigue. Y el spread se descuenta de verdad: el campo `spread` de MT5 viene en **puntos,
no en precio** — multiplicar por `point`. Ese error dio 0 de 396 backtests positivos una vez.

**Y el swap también.** `montecarlo/base.py` no lo descuenta y se lleva del 14 al 33 % del beneficio en posiciones de varios días:
medir con `research/revision_20261229/banco.py`. Y comprobar que producción usa **la misma hora** que el estudio (ADR-0025).

### 2. ¿Bate al azar? (relativo) ← **la que decide**

400 carteras que entran en velas **al azar**, dentro del mismo régimen y con la misma gestión.
Exigir **percentil ≥ 95**.

Es lo único que separa una ventaja de la deriva del mercado: una estrategia que solo compra, en un
activo que sube, gana sin tener habilidad. Con Donchian 50 y sin filtro de régimen el Oro salía en el
percentil 48.

> **Trampa:** batir al azar NO es ganar dinero. LTCUSD queda en el percentil 98 **perdiendo 1,195 R por
> operación**, porque el azar pierde aún más. Por eso la pregunta 1 va antes y las dos son obligatorias.

### 3. ¿Aguanta? (robustez)

- **Walk-forward** por bloques de 3 años: positivo en todos, el actual incluido.
- **Monte Carlo por bloques** de 10 operaciones (conserva las rachas; el iid las destruye): p95 y p99 de caída.
- **Meseta de parámetros**: la celda elegida rodeada de celdas positivas. Un pico aislado es sobreajuste.
- **Deslizamiento**: probar con `k` = 0,5 · 1,0 · 1,5 spreads. Si solo aguanta con el optimista, no aguanta.

## Reglas que no se negocian

1. **Desglosar por instrumento.** Un agregado de cartera nunca decide algo por instrumento. «96 %» era la media de 91, 93, 98 y 99.
2. **Control de comparaciones múltiples.** Probando 14 instrumentos al 5 % se esperan 0,7 aciertos por azar. Aplicar Benjamini-Hochberg.
3. **Nada de trocear a posteriori.** Mirar 20 celdas (sesión × instrumento) y quedarse con la mejor es ajustar a la muestra. Hipótesis primero.
4. **Aflojar un filtro exige remedir contra el azar.** Un R bruto mayor no basta: si el azar también sube, no hay mejora. Ha costado dinero real 4 veces.
5. **El número guardado lleva fecha.** Un percentil sin `percentil_medido` es una herencia, y las herencias mienten.

## Dónde está cada banco de pruebas

| Qué | Script |
|---|---|
| Simulador común, carga de BRAIN | `research/montecarlo/base.py` |
| Monte Carlo y cartera | `research/montecarlo/riesgo.py` |
| Walk-forward, bloques, deslizamiento, meseta | `research/montecarlo/confirmar.py` |
| Prueba contra el azar con distinto trailing | `research/montecarlo/trail_azar.py` |
| Instrumentos nuevos | `research/montecarlo/universo.py` |
| Frecuencia vs ventaja (canal) | `research/montecarlo/frecuencia.py` |
| Sesiones | `research/montecarlo/sesiones.py` |
| Umbrales del consenso | `python -m research.consenso.umbral GOLD` |

Datos: `C:/Users/Shaken/Documents/Miniverso/BRAIN/quant_lab/market.db` — 3,4 M velas, hasta 25 años.
De BRAIN se usan **los datos, no sus conclusiones** (ver [CONOCIMIENTO](../../../docs/CONOCIMIENTO.md)).

## Al terminar

Si la idea pasa: escribir un [ADR](../../../docs/adr/) con los seis apartados, **incluido «lo que
cuesta»**. Si no hay coste, probablemente falta medir.

Si la idea no pasa: **documentarla igual** como grado D. Evita volver a probarla.
