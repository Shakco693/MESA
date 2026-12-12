# ADR-0016 · No se corta por tiempo

**Estado:** aceptada (11-dic-2026) · **Grado:** A

## Contexto

El 11-dic la Mesa terminó el día con cuatro posiciones abiertas, una de ellas de **19,5 horas**, y el
usuario lo señaló: *«no me parece correcto tener operaciones abiertas 19 horas»*.

La observación es razonable y la revisión del gestor fue limpia: las cuatro estaban en
`gestionar_consenso` con su magic y su comentario correctos. No se cerraron porque **ninguna llegó a
su disparador** — stop a −1 R sin tocar, objetivo a +1,80 R, break-even a +1,50 R, y el máximo de todo
el día fue +0,46 R. No había avería que arreglar: había que decidir si la regla debía existir.

## Decisión

**No se cierra ninguna posición por haber cumplido N horas.** Ni en el consenso ni en ninguna familia.

## Evidencia

Primero, 19 h no es una anomalía. Sobre 5.723 operaciones y ~10 años, la mediana dura **15 h** y el
**44 % dura 19 h o más**. Las que alcanzan su objetivo tardan **26 h de mediana**; las que mueren en el
stop, 10 h. Con SL 2,5 ATR y TP 4,5 ATR sobre el ATR *horario*, eso es aritmética, no un descuido.

La tabla por duración lo hacía tentador —las largas son las únicas que ganan—, pero **la duración es un
resultado, no una palanca**: una operación que toca el stop en dos horas es corta PORQUE perdió. La
prueba que decide es la causal: cortar a la fuerza, decidido de antemano.

Diferencia frente a no cortar, los cuatro instrumentos juntos:

| corte | BTCUSD | US100Cash | GOLD | ETHUSD | **juntos** |
|---|---|---|---|---|---|
| 4 h | −681,2 | −594,0 | −248,6 | −1.207,8 | **−2.731,6 R** |
| 8 h | −416,8 | −346,9 | −112,2 | −869,7 | −1.745,7 R |
| 12 h | −286,7 | −222,0 | −79,3 | −718,0 | −1.305,9 R |
| **19 h** | −233,2 | −147,6 | −6,9 | −548,4 | **−936,0 R** |
| 24 h | −185,5 | −61,0 | −16,7 | −472,4 | −735,6 R |
| 48 h | −89,2 | −20,4 | −7,9 | −284,8 | −402,3 R |
| 72 h | −31,8 | **+3,0** | −6,1 | −227,2 | −262,1 R |

**Todos los horizontes empeoran**, y el daño decrece de forma monótona al alejar el corte: el límite de
la serie es no cortar. El único positivo de la tabla, +3,0 R en US100Cash a 72 h, es ruido dentro de
−2.230 R.

El segundo efecto importa tanto como el primero: cortar **multiplica las operaciones**, de 5.723 a
22.241 a las 4 h, porque cerrar libera el hueco y entra otra señal enseguida. Y sube el acierto del
29,4 % al 35,7 % mientras el total empeora en 2.731 R.

Reproducible: `research/consenso/corte_tiempo.py` y `research/consenso/duracion.py`.

## Lo que cuesta

Ver posiciones abiertas durante días, incluida alguna que pasa la noche y el fin de semana con su
swap. Es incómodo de mirar y no tiene arreglo: es el plazo que necesita esta geometría para resolverse.

**La trampa a vigilar:** el corte por tiempo sube el acierto y multiplica la actividad. Son las dos
cosas que más fácil se confunden con una mejora. Es la **cuarta** regla de «proteger» o «no dejar
correr» que se mide en este proyecto y sale peor — tras break-even, cierre parcial y el agente que
recoge. Ver [PUNTOS-EN-COMUN](../PUNTOS-EN-COMUN.md).

## Cómo se revierte

`simular_salida(..., max_h=N)` ya existe en `research/consenso/salida.py`. Antes de tocar el runner,
remedir: con otra geometría la respuesta podría cambiar, porque el plazo lo fija el ATR del marco.
