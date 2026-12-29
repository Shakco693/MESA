# ADR-0027 · El LLM no veta a las familias exentas y sus alertas necesitan prueba

**Estado:** propuesta (29-dic-2026) · **Grado:** S — el fallo se reproduce en pruebas; el efecto en dinero no está medido

## Contexto

DON no pasa por el veto de noticias (ADR-0021, ADR-0024). Pero el Jefe LLM recibía los titulares y podía responder ESPERAR: el mismo veto por una tercera puerta. Además, el prompt de noticias usaba para todos los activos el umbral del 2 % y los ejemplos de Bitcoin, y el código aceptaba `"false"` como alerta (`bool("false")` es `True`).

## Decisión

1. Si la familia está exenta, el Jefe LLM no se consulta (`llm = exenta`).
2. Umbral y ejemplos por activo.
3. Una alerta del LLM solo vale si es un booleano y señala un titular de la lista de hace 2 horas o menos.
4. El Jefe dice la `causa`, para poder medir después si sus vetos ayudan.
5. ETHUSD usa los patrones de noticias cripto, como BTCUSD.

## Evidencia

Ventanas de 2 h que se mueven más de un 2 % (2023-2026): ETHUSD 9,6 %, BTCUSD 4,6 %, GOLD 0,6 %, US100Cash 0,4 %. `tests/test_prompts_llm.py` falla sin el cambio.

## Lo que cuesta

El prompt no se ha probado contra el modelo real: `python -m scripts.evaluar_prompts` lo mide con la clave de la Mesa. El Jefe sigue pudiendo vetar al resto de familias sin que nadie haya medido si acierta. ETHUSD tendrá más vetos por noticias.

## Cómo se revierte

Quitar la rama `exenta` de `boss.decidir` y `alerta_llm_valida` de `news.analizar`.
