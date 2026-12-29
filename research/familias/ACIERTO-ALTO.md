# Una familia de acierto alto: ¿existe?

**Abierta el 15-dic-2026.** Pedido del usuario, repetido a lo largo de una semana y finalmente
explícito: *«quiero que al final del día las ganancias sean mayores que las pérdidas»*, *«cuando yo
cierro a mano veo porcentaje positivo»*, *«busca la familia y abre la investigación»*.

## Qué se busca exactamente

Lo **contrario** de DON. DON acierta el 28 %, la ganadora media vale +4,98 R y el dinero vive en la
cola: los 50 mejores días de diez años aportan el 96 % del total. Eso produce un 69 % de días en
rojo, que es matemáticamente inevitable con ese perfil.

Lo que se busca aquí es una familia que acierte **mucho** y gane **poco** cada vez. No para sustituir
a DON, sino para convivir con ella: días verdes frecuentes de la una, colas grandes de la otra.

## La aritmética que decide, antes de medir nada

Para que un sistema de acierto alto gane dinero:

> acierto × ganancia_media > (1 − acierto) × pérdida_media

Con un 70 % de acierto hace falta que la ganancia media supere **0,43 veces** la pérdida media. Es
decir: se puede arriesgar 1 para ganar 0,5, pero no 1 para ganar 0,3.

**Y ahí entra el coste.** Un sistema de objetivo pequeño paga el spread en proporción mucho mayor.
Si el objetivo son 0,5 R y el spread vale 0,1 R, se está regalando el 20 % de cada acierto. En DON,
con ganadoras de +4,98 R, ese mismo spread es el 2 %.

**Esta es la razón de fondo por la que los sistemas de acierto alto fracasan tan a menudo, y es el
primer sitio donde hay que mirar si algo parece funcionar.** Toda medición de aquí descuenta el
spread real del bróker, vela a vela.

## Lo que ya está medido y refutado (no se repite)

| Familia | Perfil | Veredicto |
|---|---|---|
| **C · exceso y vuelta** | reversión pura, sin filtro | Oro t −0,41 · **Bitcoin t −3,93** |
| **PA** · patrones de precio | acierto ~40 % | PF 0,67 · t −12,53 sobre 5.221 ops |
| **CONSENSO** · votación | acierto 60 % en vivo | **PF 0,56 · t −18,68**, y aun así perdía dinero |
| Objetivo fijo sobre DON | sube el acierto | +1,0 R → −171,1 R · +1,5 R → −21,7 R |
| Break-even, parcial, recoger, tiempo, trailing corto | todos | los seis empeoran |

**El consenso es el aviso más importante de esa tabla:** acertaba el **60 %** en vivo y perdía
dinero igual. Acierto alto no es rentabilidad; es la aritmética de arriba lo que manda.

## Las cuatro hipótesis, fijadas antes de medir

La reversión pura ya se refutó. Lo que NO se ha probado es reversión **con filtro de régimen** — y
es precisamente el arreglo que funcionó en Oro esta semana: la idea era buena y le faltaba saber
*cuándo* aplicarla.

| # | Familia | Por qué debería funcionar |
|---|---|---|
| **R1** | **Reversión solo en rango** | La razón de eficiencia de Kaufman mide si el mercado va a algún sitio. En tendencia, un extremo continúa; en rango, vuelve. La familia C falló porque disparaba en los dos casos. Aquí solo opera con eficiencia BAJA. |
| **R2** | **Ruptura fallida** | El precio rompe el extremo de N velas y cierra de vuelta dentro. Quien entró en la ruptura queda atrapado y tiene que salir, y esas salidas empujan al otro lado. Es el patrón BL de PA, pero en H1 y entrando al cierre de la vela, no 15 minutos tarde. |
| **R3** | **Banda de Bollinger hacia la media** | Tocar la banda exterior con el mercado en rango y salir en la media móvil. El objetivo no es arbitrario: es un nivel que el precio visita constantemente, lo que da acierto alto por construcción. |
| **R4** | **Desviación de la media del día** | El precio se aleja N ATR del precio medio de la sesión y vuelve. Es el mismo mecanismo que R3 con otro ancla, y sirve de control: si R3 funciona y R4 no, lo que manda es la banda y no la reversión. |

## El listón

El mismo de siempre, más dos condiciones propias de este perfil:

1. ≥ 10 años y ≥ 300 operaciones (un sistema de acierto alto opera mucho: con menos, no es lo que se busca)
2. R medio > 0 y **t ≥ 2,5**
3. **Percentil ≥ 95** contra 400 carteras al azar en el mismo régimen, con la implementación de `scripts/auditoria.py`
4. Benjamini-Hochberg q = 0,10 sobre el acumulado de variantes probadas
5. Replicar en **al menos dos** instrumentos sin reajustar
6. **Acierto ≥ 55 %** — si no, no sirve para el propósito aunque gane dinero
7. **Sobrevivir a doblar el spread.** Es la prueba que mata a los sistemas de objetivo pequeño, y
   aquí es obligatoria, no opcional.

## Lo que puede salir, y conviene decirlo ahora

Tres de las cuatro hipótesis son variantes de reversión a la media, y la reversión a la media ya se
refutó una vez en estos mismos instrumentos. **Lo más probable es que esta investigación termine en
nada.** Se abre igual porque la pregunta está bien planteada y porque el arreglo que la salvaría
—el filtro de régimen— es exactamente el que funcionó en Oro.

Si termina en nada, el resultado será: *no existe una familia de acierto alto rentable en este
universo con los datos disponibles*, y eso también es una respuesta.

## Resultado (15-dic-2026)

**88 combinaciones medidas. Ninguna pasa. Cero con R medio positivo.**

| tramo de acierto | combinaciones | con R medio > 0 | PF medio | total medio |
|---|---|---|---|---|
| < 40 % | 9 | **0** | 0,35 | −1.873,7 R |
| 40-50 % | 52 | **0** | 0,48 | −2.029,1 R |
| 50-55 % | 7 | **0** | 0,33 | −1.411,1 R |
| 55-60 % | 10 | **0** | 0,55 | −1.164,5 R |
| 60-65 % | 10 | **0** | 0,63 | −998,6 R |

Las de más acierto, para ver exactamente qué les pasa:

| | acierto | PF | total |
|---|---|---|---|
| GOLD · R1 rango ef<0,30 | **62,4 %** | 0,65 | **−2.214,3 R** |
| GOLD · R2 ruptura fallida 20 | 61,9 % | 0,63 | −1.135,3 R |
| GOLD · R4 desviación del día | 61,8 % | 0,63 | −998,3 R |

La correlación entre acierto y R medio es **+0,58**: subir el acierto sí reduce el daño. Pero
**ninguna llega a cruzar el cero**. El mejor tramo, 60-65 % de acierto, promedia PF 0,63.

Eso es exactamente la aritmética escrita arriba antes de medir. Con 62 % de acierto y objetivo de
0,5 R, cada acierto gana 0,5 y cada fallo pierde 1,0: hace falta un 67 % solo para empatar, **antes
del spread**. El acierto se puede comprar; lo que no se puede es comprarlo barato.

## Y lo más importante de esta tanda: una fuga de futuro de manual

La primera pasada daba esto en Oro:

> **R4 desviación del día · acierto 72,5 % · t +29,56 · total +1.923,9 R**

Un t de +29 no es un hallazgo, es una alarma. El culpable era una línea:

```python
media_dia = d.close.groupby(dias).transform("mean")      # la media del día COMPLETO
```

`transform("mean")` devuelve el **mismo valor en todas las velas del día**: el promedio de las 15
horas, incluidas las que todavía no han ocurrido. A las 00:00 el sistema ya conocía el cierre de las
14:00. Fadear la desviación respecto a una media que contiene el propio futuro acierta por
construcción.

Con la media **expansiva** —solo las velas ya cerradas de ese día, y desplazada una más porque el
cierre actual tampoco se conoce al decidir— el mismo R4 en Oro pasa de **+1.923,9 R a −998,3 R** y el
acierto de 72,5 % a 61,8 %. **Una línea de código, 2.900 R de diferencia.**

Queda como aviso para cualquier futura familia que use medias intradía: `groupby().transform()`
sobre el día en curso es fuga de futuro, siempre.

## Veredicto

**No existe una familia de acierto alto rentable en este universo con los datos disponibles.**

Cuatro mecanismos distintos de reversión —con filtro de régimen, ruptura fallida, bandas de
Bollinger y desviación de la media del día—, dos objetivos, cuatro instrumentos. Ochenta y ocho
combinaciones. Ninguna gana dinero, y las que más aciertan no son las que menos pierden por
casualidad: pierden menos *y siguen perdiendo*.

Esto cierra la pregunta que el usuario ha hecho durante una semana. No es que la Mesa esté mal
construida: es que **el perfil que pide no existe en estos instrumentos**. El consenso ya lo había
anticipado sin que se viera: acertaba el 60 % en vivo y perdía dinero igual.

## Estado

- [x] Hipótesis fijadas (15-dic-2026)
- [x] Primera pasada: 88 combinaciones
- [x] Fuga de futuro encontrada y corregida
- [x] **Veredicto: no existe. Línea cerrada.**
