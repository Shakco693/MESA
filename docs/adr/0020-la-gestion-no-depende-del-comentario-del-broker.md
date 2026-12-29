# ADR-0020 · La gestión y las alarmas, sobre datos nuestros y cubriendo lo que opera

**Estado:** aceptada (15-dic-2026) · **Grado:** A (son defectos de código, no estadística)

## Contexto

La auditoría del 15-dic revisó el camino completo de una operación DON, desde la señal hasta el
cierre. DON no ha abierto nunca ([ADR-0019](0019-don-opera-con-filtros-que-no-se-midieron.md)), así
que todo lo que hay después de la apertura **no se ha ejecutado jamás en producción**. Es la misma
situación que el 14-dic destapó en `gestionar_don`, y aparecieron dos defectos más del mismo tipo.

## Decisión

Tres cambios, ninguno toca la estrategia ni el riesgo:

1. **`gestionar_don` y `gestionar_dia` identifican sus posiciones por el ticket de su propio
   registro**, no por el comentario de la posición.
2. **La regla de corte de DON toma su caída y su racha de referencia de la evidencia del
   instrumento**, no de un cero.
3. **El registro deja de llamar «tarde» a lo que murió por un veto.**
4. **DIA entra en la vigilancia**, que solo cubría F2, PA, DON y LH.

## Evidencia

### 1 · El comentario lo escribe el bróker

```python
vivas = {str(x.ticket): x for x in mt.posiciones_propias_todas()
         if str(getattr(x, "comment", "")).startswith("mesa_don")}
...
for tk in [k for k in abiertas if k not in vivas]:
    del abiertas[tk]
```

El `comment` **no es nuestro**: MT5 lo trunca a 30 caracteres al enviar la orden
(`mt5_client.py:262`) y el servidor puede reescribirlo en cierres parciales, rollovers o al tocar el
stop. Si eso pasa, la posición sale de `vivas`, **el bucle final la borra de `don_abiertas`** y se
queda sin trailing y sin salida por tiempo **para siempre**. Es irreversible: nada vuelve a meterla.

Es el fallo del 14-dic por otra vía. Entonces la vista acotada era por instrumento; ahora, por
comentario. Las once pruebas del gestor usaban todas `comment="mesa_don"`, así que ninguna lo tocaba.

La fuente de verdad es `don_abiertas`: lo escribimos nosotros con el ticket que devuelve MT5 al
abrir. El comentario solo sirve para **descartar** lo que se declara de otra familia —que es lo que
conserva la garantía de no tocar posiciones ajenas, con 94 magics en esta cuenta—, nunca para
reconocer lo propio. Y ahora solo se olvida lo que ya no existe en el bróker.

`gestionar_dia` tenía el defecto idéntico y **DIA sí opera** (EXPERIMENTAL en BTCUSD y ETHUSD al
0,10 %), así que corría el riesgo de verdad, no en hipótesis.

### 2 · Una alarma que suena siempre

`revisar_familia` leía la evidencia del instrumento para el informe y acto seguido llamaba a
`regla_corte(m, 0.0)`, tirando la referencia que tenía en la mano. Con `dd_is = 0` el límite cae al
suelo de 6 R, y el tope de racha estaba fijo en 8.

Los dos están muy por debajo de lo que la propia estrategia predice:

| | US100Cash | ETHUSD | GOLD | BTCUSD |
|---|---|---|---|---|
| caída medida en backtest | 19,5 R | 19,6 R | 27,1 R | **35,8 R** |
| racha medida en backtest | 13 | 12 | 14 | **21** |
| límite que aplicaba | 6 R / 8 | 6 R / 8 | 6 R / 8 | 6 R / 8 |

DON acierta el 28 %: las rachas largas y las caídas hondas **son su forma normal**, no una anomalía.
El Monte Carlo por bloques del propio despliegue pone la p50 de caída de cartera en 35,3 R. La
alarma habría sonado en los cuatro instrumentos operando perfectamente bien, y una alarma que suena
siempre enseña al operador a ignorarla.

Lo encontró una prueba que **ejecuta** `revisar_familia`: con 30 R de caída en BTCUSD saltó
`caída máxima 30.0 R > 6 R`. Y al corregir la caída saltó la racha, que tenía el mismo defecto.

`regla_corte` ya estaba bien escrita —`max(2 * dd_is, 6.0)`, lo mismo que F2 obtiene de
`referencia_is`—. Lo roto era pasarle un cero. Ahora la racha usa el mismo criterio: superar la peor
que se vio en 10-24 años. Consenso y PA llaman sin referencia y conservan los suelos de siempre.

**No cambia la política de corte:** DON sigue avisando sin apagar nada, que es decisión del usuario
(«todo en ambiente real nada en sombra»).

### 3 · El registro decía «tarde» a los 0,3 minutos

La rama de señal quemada reutilizaba la etiqueta de tardanza para cualquier motivo —veto, cupo de
cartera, lote mínimo—, así que la única señal DON de diez días figura como `descartada: tarde (edad
0.3 min / movimiento +0.00 ATR)`. Es una contradicción y esconde lo que pasó. Dos pruebas afirmaban
ese texto **para señales quemadas por cupo**; ahora exigen que no diga «tarde».

Esto es la Fase 6 del encargo: poder reconstruir por qué murió cada señal.

### 4 · Una familia desplegada que nadie vigilaba

`revisar` llamaba a `revisar_familia` para DON y LH, y `mod = {"DON": ..., "LH": ...}[nombre]` ni
siquiera admitía otro nombre. **DIA no estaba.** Y DIA no es hipotética: lleva desde el 14-dic
EXPERIMENTAL en BTCUSD y ETHUSD al 0,10 %, sin regla de corte, sin aviso y sin aparecer en el
informe semanal — el mismo agujero que en su día dejó a DON fuera del parte.

Su despliegue trae caída de referencia (17,0 R en BTCUSD, 18,4 en ETHUSD) pero **no racha**, así que
esa usa el suelo conservador de 8 hasta que se mida. Vale la pena anotarlo: es una carencia, no un
valor elegido.

## Lo que cuesta

El cambio 1 amplía lo que el gestor considera suyo: si un ticket entrara en `don_abiertas` sin ser
de DON, ahora se gestionaría. Solo puede ocurrir si el propio código de apertura lo registra mal, y
el filtro de otras familias y el de magic siguen puestos. A cambio desaparece un modo de fallo
silencioso e irreversible.

El cambio 2 **sube el umbral de aviso**: una degradación real tardará más en avisar. Es el precio de
que el aviso signifique algo. El límite sigue siendo estricto —el doble de la caída histórica— y la
tercera regla (`n ≥ 10` con R medio negativo y t < −1,5) no se tocó: esa sigue detectando una
familia que simplemente no funciona.

El cambio 3 no cuesta nada: solo deja de mentir.

## Cómo se revierte

`git revert` de los commits de la rama `auditoria/gestion-don-y-kill`. Las 19 pruebas nuevas señalan
exactamente qué se pierde: 9 en `tests/test_gestor_don.py`, 8 en `tests/test_vigilancia.py` y 1 en
`tests/test_dia.py`, más 3 anti-fuga en `tests/test_vetos_sin_fuga.py`.

Para sacar a DIA de la vigilancia bastaría quitar su línea en `revisar`, pero entonces vuelve a
operar sin alarma.
