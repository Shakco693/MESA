# ADR-0009 · Parar si otro cierra nuestras posiciones

**Estado:** aceptada (8-dic-2026) · **Grado:** A

> El tope concreto subió de 2 a 6 el 9-dic-2026 ([ADR-0013](0013-tope-de-cierres-ajenos-sube-a-6.md)),
> porque `CLOSED.ex5` se detuvo a las 19:38 y el contador seguía bloqueando. Todo lo demás de aquí sigue
> vigente, la aritmética incluida.

## Contexto

En el mismo terminal XM vive el EA `BOT_Cierre_Positivo` (`CLOSED.ex5`), con `InpMagicFiltro = -1`
(**todos** los magics) e `InpMinProfitUSD = 10`, revisando cada tick. El log del terminal lo confirma:
`[BCP v2] Detenido Acumulado=2817.72 Cierres=76`.

En 30 días cerró **12 de las 28 posiciones de la Mesa (43 %)**.

## Decisión

`MAX_CIERRES_AJENOS = 2`. A la segunda posición nuestra cerrada por otro en un día, la Mesa deja de
abrir y avisa por Telegram nombrando el fichero a revisar.

## Evidencia

Para DON no es una molestia, es **una incompatibilidad aritmética**. Al 0,10 % de riesgo, 1 R ≈ 85 USD.
Un techo de 10 USD corta toda ganadora en **+0,12 R** mientras las perdedoras siguen costando 1 R:

| | PF | R medio | total 24 años |
|---|---|---|---|
| sin el bot | **1,76** | +0,612 | **+74.349 USD** |
| con el bot | **0,04** | −0,767 | **−93.185 USD** |

La ganadora media pasa de **+4,98 R a +0,12 R**. DON gana dejando correr: un techo le quita exactamente
aquello de lo que vive.

Contra el histórico real, el 7-dic habría parado tras el segundo cierre y evitado los ocho siguientes.

## Lo que cuesta

Un día con dos cierres ajenos deja a la Mesa sin operar el resto de la jornada, aunque haya señales
buenas. Se asume: abrir más mientras algo cierra posiciones solo alimenta la fuga.

Un cierre suelto no cuenta (puede ser el usuario a mano) y los SL/TP propios nunca cuentan.

## Lo que NO se puede hacer

**No hay defensa a nivel de MT5.** Cualquier proceso con acceso al terminal puede cerrar cualquier
posición. La Mesa solo puede darse cuenta y dejar de alimentar la fuga.

El EA es del usuario y **no se ha borrado**. Pero mientras la Mesa opere en esta cuenta, no puede estar
adjunto a ningún gráfico.

## Cómo se revierte

`MAX_CIERRES_AJENOS=0` en el `.env`. El valor desplegado hoy es **6** ([ADR-0013](0013-tope-de-cierres-ajenos-sube-a-6.md));
el 2 sigue siendo el valor por omisión del código.
