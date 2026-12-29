# ADR-0017 · El consenso se apaga

**Estado:** aceptada (12-dic-2026) · **Grado:** A

## Contexto

El consenso nació el 6-dic-2026 a petición del usuario: cuando la estrategia del instrumento no da
señal, los seis agentes votan y el Jefe opera si el acuerdo es claro. Nunca tuvo validación histórica
—así se escribió en su propia cabecera— y se desplegó en demo a sabiendas, con la regla de corte de
`vigilancia.py` como red.

Entre el 6 y el 12-dic se le fueron añadiendo remedios: bajar el suelo a 35/15 ([ADR-0012](0012-suelo-del-consenso-bajado.md)),
darle un gestor con break-even ([ADR-0014](0014-gestor-del-consenso.md)), corregir la geometría a
2,5/4,5 ATR ([ADR-0015](0015-geometria-del-consenso.md)). Cada uno nació de una pérdida concreta.

El 11-dic abrió 14 posiciones, las 14 ventas, en los cuatro instrumentos, y los cuatro subieron ese
día. No fueron catorce apuestas: fue una repetida catorce veces. Eso obligó a medir la familia entera
con la geometría ya corregida, que era lo que faltaba.

## Decisión

**`CONSENSO=0`.** La Mesa opera solo **DON**. Las posiciones de consenso ya abiertas se mantienen con
su SL, su TP y su break-even: `gestionar_consenso` no depende del interruptor.

## Evidencia

5.723 operaciones, ~10 años, geometría desplegada:

| instrumento | n | aciertos | PF | R medio | total | t |
|---|---|---|---|---|---|---|
| BTCUSD | 1.116 | 33,2 % | 0,82 | −0,125 | −139,5 R | −3,16 |
| US100Cash | 1.377 | 32,7 % | 0,75 | −0,184 | −253,5 R | −5,25 |
| GOLD | 1.243 | 35,7 % | 0,90 | −0,067 | −82,9 R | −1,76 |
| ETHUSD | 1.987 | 21,0 % | 0,29 | −0,883 | −1.754,5 R | −20,94 |
| **juntos** | **5.723** | **29,4 %** | **0,56** | **−0,390** | **−2.230,4 R** | **−18,68** |

Negativo en los cuatro, sin un solo instrumento que lo sostenga. Un t de −18,68 no es una mala racha.

Y el registro real lo confirma: **65 operaciones cerradas, 60 % ganadoras, −195,69 USD**. Gana más
veces de las que pierde y aun así pierde — el perfil exacto de un PF 0,56.

Lo que cierra la puerta a seguir afinándolo: se probó vetar las entradas tomadas **contra una ruptura
en marcha** —un defecto real, visto el 11-dic en US100Cash, donde Gráficos votaba COMPRA por romper el
máximo de 20 velas y la Mesa vendió igual—. Vale **+27,4 R sobre −2.230,4 R**, y solo aparece en 2 de
69 entradas reales. Cualquier filtro nuevo va a estar en ese orden de magnitud.

Reproducible: `research/consenso/contradiccion.py`.

## Lo que cuesta

**Actividad.** El consenso abría 14 operaciones en un día; DON abre ~97 al año entre los cuatro
instrumentos, una cada 3,8 días. El usuario lleva varias sesiones pidiendo más operaciones y esto va
en dirección contraria. Es el precio de que lo que opere tenga ventaja medida.

Días enteros sin abrir van a ser normales: DON solo compra en régimen alcista y el 11 % del tiempo los
cuatro instrumentos están bajistas.

**La trampa a vigilar:** el consenso acertaba el 60 % en vivo. Un acierto alto con PF bajo es la señal
de alarma, no de salud — ver [PUNTOS-EN-COMUN](../PUNTOS-EN-COMUN.md) punto 6. Si vuelve la tentación
de reactivarlo «porque acierta mucho», releer esta línea.

## Cómo se revierte

`CONSENSO=1` en `.env` y `estado: EXPERIMENTAL` en `research/instrumentos/despliegue.json`. Antes, la
condición que nunca cumplió: pasar el protocolo de medición con percentil ≥95 contra 400 carteras al
azar en al menos dos instrumentos. Con t −18,68 de partida, eso no es afinar: es otra estrategia.
