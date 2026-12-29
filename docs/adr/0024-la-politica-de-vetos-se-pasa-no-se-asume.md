# ADR-0024 · La política de vetos se pasa, no se asume

**Estado:** aceptada (17-dic-2026) · **Grado:** A — el fallo se reprodujo en vivo y la prueba que lo caza falla sin el arreglo

## Contexto

El 17-dic se retiraron de DON el veto de noticias ([ADR-0021](0021-don-sin-veto-de-noticias.md)) y el
de tendencia ([ADR-0023](0023-el-veto-de-tendencia-no-era-el-que-se-midio.md)). Los dos cambios
tocaron `runner._ciclo`, se cubrieron con pruebas, pasaron la suite entera y se desplegaron.

**Ninguno de los dos funcionó.**

A las 12:00 hora local, con el servicio ya reiniciado y corriendo el código nuevo, DON dio su tercera
señal: ruptura de 150 velas en US100Cash. El vigilante —estrenado quince minutos antes— avisó:

```
⚠️ RUPTURA SIN ORDEN · US100Cash · vela 17-Dec 19:00
    la Mesa no abrió: vetada al nacer: noticia de alto impacto reciente; contra tendencia (H4/D1)
```

Los dos vetos. Los dos retirados. Los dos aplicados.

El Escéptico corre **dos veces** en cada ciclo:

1. `runner._ciclo` (línea 383) — la que se arregló dos veces ese día;
2. `boss.decidir` (línea 54) — *«el Escéptico vuelve a mirar con la información de noticias»*, con
   `noticia_alto_impacto=True` escrito a mano y `veto_tendencia` cayendo en su valor por defecto,
   que es `True`.

La segunda deshacía las dos exenciones. Y lo hacía en silencio, porque esa rama **solo se ejecuta si
hay noticia de alto impacto**: las dos señales anteriores del mismo día pasaron por `decidir` sin
entrar en ella. El fallo necesitaba que coincidieran una ruptura y un dato macro para asomar.

## Decisión

**La política de vetos de cada familia se pasa explícitamente a `decidir`; `decidir` no la deduce ni
la asume.**

`decidir` recibe `veto_noticia` y `veto_tendencia`, **por defecto `True`**: cualquier otro llamador
se comporta exactamente como antes. Quien sabe de familias es `_ciclo`, y es quien responde.

En `runner` la política se separa del dato: `aplica_veto_noticia(origen)` contesta *«¿a esta familia
le aplicaría?»* y `veta_noticia(origen, alto_impacto)` contesta *«¿se le aplica ahora?»*. El Jefe
necesita la primera —se la pasa al Escéptico que corre dentro—, el ciclo necesita la segunda.

El valor por defecto es `True` a propósito, y no `False`. Si mañana aparece un tercer sitio donde
corra el Escéptico y nadie se acuerde de pasarle la política, el fallo será *vetar de más* —una señal
perdida, visible en el vigilante— y no *vetar de menos*, que es operar algo que nadie autorizó.

## Evidencia

- **Reproducido en producción**, que es la evidencia más dura que hay. Dos sesiones de código nuevo,
  suite en verde, y la señal murió igual.
- `tests/test_veto_noticias_don.py` gana cuatro casos que **ejecutan `decidir`**, no `esceptico`: el
  fallo estaba en quién le pasa qué a quién, y eso solo se ve llamando al de arriba.
  - con noticia de alto impacto, una propuesta de DON con `tend_d1 = −1` sobrevive;
  - sin noticia, también;
  - la misma propuesta como PA **sí** se tumba (la exención es de DON, no un apagado del filtro);
  - `decidir` **sin** los parámetros nuevos sigue vetando (añadir un parámetro no puede aflojar nada
    para quien no se enteró).
- Se revisaron **todos** los puntos donde corre el Escéptico antes de tocar nada, para no volver a
  arreglarlo a medias: `runner:383` y `boss:54` son los dos del camino en vivo; `strategy.analizar`
  solo lo usa `mesa/backtest.py` y `diagnostico.py` ya pasaba `veto_tendencia=False`.

## Lo que cuesta

- **Una señal real perdida**, la tercera de DON y la que ya no debía perderse: US100Cash, vela de las
  19:00 de servidor. Las tres señales que DON ha producido en su vida han muerto por vetos.
- **Dos horas creyendo que el sistema hacía algo que no hacía.** Entre ADR-0021 (08:35) y este
  arreglo, DON figuraba como «sin vetos» en la documentación y seguía vetado en la práctica. Eso es
  peor que no haber hecho el cambio: un ADR que describe algo que no ocurre da confianza falsa.
- **`decidir` tiene dos parámetros más.** Cuesta en que su firma crece y en que el llamador tiene que
  saber de qué familia viene la propuesta. La alternativa —que `decidir` importe la política de
  `runner`— era peor: dependencia circular y la política en dos sitios otra vez.
- **No resuelve la causa de fondo.** La misma regla sigue viviendo en dos llamadas; lo que cambia es
  que ahora las dos reciben la misma respuesta. Unificarlas en una sola pasada del Escéptico sería lo
  correcto, y no se ha hecho: es un cambio más grande, afecta a las cinco familias y hoy no hay
  medición que diga que la segunda pasada sobra. Queda anotado.

## Cómo se revierte

Quitar `veto_noticia` y `veto_tendencia` de `decidir` y de su llamada en `_ciclo`. Las cuatro pruebas
nuevas de `tests/test_veto_noticias_don.py` se pondrían rojas y tendrían razón: DON volvería a estar
vetado sin que lo diga ningún documento.
