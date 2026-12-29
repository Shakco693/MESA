# Puntos en común

Los [ADR](adr/) cuentan veinte decisiones separadas. Puestos uno al lado del otro, **los mismos doce
errores aparecen una y otra vez**. Esto es el destilado: lo que hay que mirar antes de volver a
equivocarse igual.

Cada patrón lleva el número de veces que ya ha ocurrido en este proyecto.

---

## 1. Batir al azar no es ganar dinero · **3 veces**

> `LTCUSD: percentil 98 contra el azar · R medio −1,195 · caída 422 R`

La prueba del azar pregunta «¿bate a entradas aleatorias **en este activo**?». En uno que cae sin parar,
las compras al azar pierden aún más (−1,913 R). Batir una referencia peor no es tener ventaja.

**Dónde pasó:** [ADR-0002](adr/0002-universo-cerrado.md) (LTCUSD, BCHUSD) · las hipótesis minadas de
BRAIN, cuyos mejores escaneos tenían todos rendimiento neto negativo y solo batían a una referencia
peor · 150 experimentos marcados `DISCOVERY` con la tabla `discoveries` vacía.

**Regla:** el percentil es **necesario pero no suficiente**. Exigir siempre, a la vez: percentil ≥95
**y** R medio > 0 **y** t ≥ 2.

---

## 2. Los agregados tapan los instrumentos · **2 veces**

> «96 % contra el azar» era la media de 91, 93, 98 y 99.

Al acortar el canal a 150 el agregado parecía aceptable. Por instrumento, GOLD caía al 91 y BTCUSD al
93 — por debajo del listón.

**Dónde pasó:** [ADR-0004](adr/0004-canal-por-instrumento.md) · el mismo riesgo en cualquier métrica de
cartera.

**Regla:** ninguna decisión por instrumento se toma con un número de cartera. Desglosar siempre.

---

## 3. Los valores heredados mienten · **1 vez, y gorda**

> BTCUSD y GOLD figuraban con percentil **100**. Remedidos: **95,8 y 91,9**.

Una auditoría informó esos percentiles **leyendo el JSON en vez de medir**. Una auditoría que lee un
valor almacenado no audita nada.

**Dónde pasó:** [ADR-0004](adr/0004-canal-por-instrumento.md).

**Regla:** todo número guardado lleva fecha de medición (`percentil_medido`), una prueba lo exige, y
`scripts/auditoria.py` **remide** en vez de leer.

---

## 4. Las zonas horarias de MT5 · **3 veces**

> El tick del bróker marca 10:51 cuando la máquina dice 08:51. **+2 h.**

`mt.velas()` devuelve el índice en hora de **servidor** (Europe/Athens), y `fromtimestamp(deal.time)`
también. Tomarlo por hora local o por UTC desplaza todo 2-3 h.

**Dónde pasó:** la edad de las señales de F2 quedaba 2-3 h corta (obligó a escribir `runner._utc()`) ·
un diagnóstico concluyó que PA seguía operando tras apagarse, cuando la operación era **anterior** ·
un supuesto desfase de 2 h en `decisiones.csv` que **no existía**.

**Regla:** cualquier script que cruce MT5 con los registros de la Mesa resta el desplazamiento de
servidor. `decisiones.csv` ya guarda UTC correcto: **ese** es el reloj bueno.

---

## 5. Las pruebas que replican la lógica no prueban nada · **5 veces**

> La prueba usaba `est.d.get(...)`. El código usaba `est.get(...)`. `Estado` no tenía `get`.

Ambas veces la prueba pasaba en verde mientras el servicio reventaba, porque **reproducía** la lógica
en vez de **ejecutarla**. Y las dos veces el fallo estaba en una rama que solo corre cuando hace falta.

**Dónde pasó:** `guardar(est)` inexistente en el aviso de cierres ajenos · `est.get()` inexistente, que
tumbó el ciclo 35 minutos y dejó tres instrumentos sin evaluar.

**Regla:** una prueba de una rama crítica **llama al código real** o comprueba su fuente. Y si el
código trata un objeto como diccionario, el objeto tiene que serlo.

**Tercera vez, 14-dic-2026 y la más cara de haber llegado a producción.** `gestionar_don` —el
trailing y la salida por tiempo de la única familia validada— **no se había ejecutado nunca**: DON no
ha abierto una sola operación desde que es ACTIVA. Su prueba leía el texto de la función con
`inspect.getsource` y afirmaba que «recorre posiciones de VARIOS instrumentos». Al escribir una que
lo EJECUTA con dos símbolos a la vez saltó el fallo: usaba la vista de posiciones **acotada al
instrumento del ciclo** para decidir qué borrar de un estado **global**, así que gestionar BTCUSD
eliminaba las entradas de GOLD y ETHUSD y esas posiciones se quedaban sin trailing y sin salida por
tiempo. Solo sobrevivía la del último instrumento del ciclo.

**Cuarta vez, 15-dic-2026, y es la variante más difícil de ver.** Las once pruebas que se escribieron
aquel día **sí ejecutaban el código** —el problema anterior estaba resuelto— pero las once pasaban
`comment="mesa_don"`. El gestor decidía qué posiciones eran suyas con `comment.startswith("mesa_don")`,
y el comentario **lo escribe el bróker**: MT5 lo trunca a 30 caracteres y el servidor lo reescribe en
cierres parciales y rollovers. Con el comentario pisado, la posición salía de la vista y el bucle final
la borraba de `don_abiertas`: sin trailing, sin salida por tiempo y sin vuelta atrás. El mismo fallo
del 14-dic por otra vía ([ADR-0020](adr/0020-la-gestion-no-depende-del-comentario-del-broker.md)).

**Regla ampliada:** ejecutar el código no basta si todas las pruebas le dan el **mismo valor** al campo
del que depende la decisión. Si una rama se bifurca por un dato, hay que probar el dato que **no**
esperas — sobre todo si ese dato no es tuyo.

**Quinta vez, 17-dic-2026, y esta no fue una prueba: fue la INVESTIGACIÓN.** El mismo patrón, en el
sitio que más caro sale. `research/don/vetos.py:tendencias` decía en su docstring «con la misma regla
que `mesa/strategy.py:_tendencia`» y era una réplica, no una llamada. El par de medias coincidía; lo
que no coincidía era el precio que ponía delante del `<`: la investigación usaba el cierre H1 del
momento y `_tendencia` usa el cierre de la vela de **su** temporalidad. Cuatro líneas, las dos
razonables, imposible verlo leyendo.

Con la réplica, el veto de tendencia tumbaba el 1,2 % de las señales y costaba 0,0 R. Con el código
real tumba el **6,0 %** y cuesta **64,9 R** de cartera. Sobre esa réplica, el
[ADR-0019](adr/0019-don-opera-con-filtros-que-no-se-midieron.md) le había dado **grado A** y escrito
«no hay que volver a mirarla».

Se destapó por casualidad: el veto mató una señal real de US100Cash el 17-dic y la fórmula de la
investigación decía que esa señal no se tocaba ([ADR-0023](adr/0023-el-veto-de-tendencia-no-era-el-que-se-midio.md)).

**Regla ampliada otra vez:** una réplica en `research/` es tan peligrosa como una réplica en `tests/`,
y dura más. Si la investigación no puede importar la función del vivo, lo mínimo es una prueba que
compare las dos **sobre datos** — número a número, en muchos instantes, con un control negativo que
demuestre que sabría distinguirlas. Una docstring que dice «misma regla que» no es una comprobación.

---

## 6. Más acierto no es más ganancia · **4 veces**

> Cerrar media posición en +1,5 R sube el acierto del **28 % al 45,5 %** y gana **415 R menos**.
> Cortar por tiempo a las 4 h sube el acierto del **29,4 % al 35,7 %** y pierde **2.731 R más**.
> Y la prueba definitiva, 15-dic: de **88** combinaciones diseñadas para acertar mucho, **cero**
> ganan dinero. Las de 60-65 % de acierto promedian PF 0,63.

**Dónde pasó:** [ADR-0005](adr/0005-no-se-protege-la-ganancia.md) · el corte por tiempo, en los siete
horizontes probados ([ADR-0016](adr/0016-no-se-corta-por-tiempo.md)) · y en vivo el 11-dic: el
consenso lleva **65 operaciones cerradas con un 60 % de aciertos y −195,69 USD**.

**Regla:** cualquier propuesta que «mejore el acierto» se mira con desconfianza. La métrica es el total
en R, no el porcentaje de aciertos.

---

## 7. Proteger o acortar la ganancia sale peor · **6 veces**

> Break-even, cierre parcial, el agente que recoge, el corte por tiempo, el objetivo fijo y el
> trailing corto. Las **seis** se midieron porque sonaban razonables. Las seis empeoran, y el daño
> siempre **decrece de forma monótona** al alejar el umbral: el límite de la serie es no hacerlo.
>
> La última, el 14-dic: proteger desde +0,33 R en vez de +3,00 R deja la cartera en **+297,9 R**
> frente a +906,3 R, y baja la ventaja neta sobre el azar de +0,331 a +0,131 R.

**Dónde pasó:** [ADR-0005](adr/0005-no-se-protege-la-ganancia.md) ·
[ADR-0014](adr/0014-gestor-del-consenso.md) · [RECOGER](../research/consenso/RECOGER.md) ·
[ADR-0016](adr/0016-no-se-corta-por-tiempo.md).

**Regla:** antes de medir una quinta variante de lo mismo, releer esta entrada. El patrón ya no es una
sospecha.

---

## 8. Una duración, un acierto o una racha son RESULTADOS, no palancas · **1 vez**

> «Las operaciones largas son las únicas que ganan» — cierto: +0,200 R de media a 1-2 días frente a
> −1,493 R por debajo de 4 h. Y aun así **cortar por tiempo empeora todos los horizontes**.

Una operación que toca el stop en dos horas es corta **porque** perdió; no pierde por ser corta.
Agrupar por una variable que solo se conoce al final y leerlo como una regla de decisión es el error.

**Dónde pasó:** la tabla por duración del 11-dic, que invitaba a dejar correr más y habría llevado a
la conclusión contraria si se hubiera parado ahí ([ADR-0016](adr/0016-no-se-corta-por-tiempo.md)).

**Regla:** si la variable que separa a ganadoras de perdedoras solo se conoce **después**, no es un
filtro. La prueba válida es fijar la regla de antemano y volver a simular.

---

## 9. Encontrar el mecanismo de un fallo no crea una ventaja · **2 veces**

> El consenso entraba contra rupturas en marcha: real, medido, **+27,4 R sobre −2.230,4 R**.
> PA entra 1,19 ATR tarde de mediana: real, medido, y ponerle tope la deja en **PF 0,61**.

Las dos veces el defecto era cierto, el mecanismo quedó explicado con precisión y el arreglo mejoraba
el número. Y las dos veces la familia seguía sin ventaja, porque **el defecto no era la causa de la
pérdida: era un detalle dentro de una pérdida mucho mayor**.

**Dónde pasó:** [ADR-0017](adr/0017-consenso-apagado.md) · [ADR-0018](adr/0018-pa-apagada-por-entrada-tardia.md).

**Regla:** antes de corregir un defecto de entrada, medir **cuánto vale el arreglo frente al total de
la familia**. Si el arreglo está dos órdenes de magnitud por debajo de la pérdida, lo que sobra no es
el defecto: es la estrategia.

---

## 10. Aflojar un filtro para que dispare más cuesta dinero · **4 veces**

> Filtro de persecución 2,5 → 3,0: **−118,48 USD** en dos operaciones.

El patrón: se quieren más operaciones, se afloja algo, y el resultado empeora. Cada vez que se midió
antes de aflojar, la medición dijo que no.

**Dónde pasó:** el filtro de persecución (costó dinero real) · el trailing ancho, que parecía dar +20 %
y era deriva de mercado ([HALLAZGOS §6](../research/montecarlo/HALLAZGOS.md)) · bajar los umbrales del
consenso, que empeora de forma monótona ([ADR-0007](adr/0007-no-se-tocan-los-umbrales.md)) · acortar el
canal, que tumbó dos instrumentos por debajo del listón ([ADR-0004](adr/0004-canal-por-instrumento.md)).

**Regla:** **ningún filtro se afloja sin medir antes**, y la medición incluye la prueba contra el azar
con el parámetro nuevo. Un R bruto mayor no basta: si el azar también sube, no hay mejora.

---

## 11. Una prueba que pasa sola y falla en la suite · **1 vez**

> `test_limites_siguen_topados` esperaba `(1, 3, 0.75)` y veía `(0, 0, 0.0)`.

`load_settings()` llama a `load_dotenv(override=False)`, que **escribe el `.env` dentro de `os.environ`**.
Cualquier prueba que lo invocara sin un `.env` temporal dejaba `MODO=demo` metido en el proceso y
contaminaba todas las siguientes. Pasaba sola y fallaba en conjunto.

**Dónde pasó:** al añadir `tests/test_documentacion.py`, que ordena antes que `test_multi.py`. El fallo
llevaba latente desde antes; el fichero nuevo solo lo destapó.

**Regla:** `tests/conftest.py` aísla `os.environ` en cada prueba. Y si una prueba pasa sola pero falla
en la suite, el problema es **estado compartido**, no la prueba.

---

## 12. Un umbral que no mira la evidencia que tiene al lado · **1 vez**

> La alarma de DON cortaba a **6 R de caída y 8 pérdidas seguidas**. Su backtest predice hasta
> **35,8 R y 21**.

`revisar_familia` leía la evidencia del instrumento para el informe y acto seguido llamaba a
`regla_corte(m, 0.0)`, tirando la referencia que tenía en la mano. La función estaba bien escrita
—`max(2 * dd_is, 6.0)`, igual que F2—: lo roto era pasarle un cero.

DON acierta el 28 %: las rachas largas y las caídas hondas **son su forma normal**. La alarma habría
sonado en los cuatro instrumentos operando perfectamente bien, y una alarma que suena siempre enseña
al operador a ignorarla — que es peor que no tenerla, porque parece que la tienes.

**Dónde pasó:** [ADR-0020](adr/0020-la-gestion-no-depende-del-comentario-del-broker.md).

**Regla:** un umbral de alarma se compara contra lo que la estrategia **ya ha medido** que hace. Si el
límite es más estricto que el comportamiento normal documentado, el umbral está mal, no la estrategia.

---

## 13. La misma regla en dos sitios: se arregla uno · **1 vez**

> Se retiraron dos vetos de DON, con pruebas, suite en verde y despliegue. Ninguno de los dos
> funcionó. El Escéptico corría **dos veces** por ciclo y solo se tocó la primera.

**Dónde pasó:** 17-dic-2026. `runner._ciclo` llama al Escéptico, y `boss.decidir` lo vuelve a llamar
«con la información de noticias». La segunda llamada tenía `noticia_alto_impacto=True` escrito a mano
y `veto_tendencia` cayendo en su valor por defecto. Deshacía las dos exenciones en silencio
([ADR-0024](adr/0024-la-politica-de-vetos-se-pasa-no-se-asume.md)).

**Por qué no se vio:** la segunda pasada **solo se ejecuta si hay noticia de alto impacto**. Dos
señales de ese mismo día atravesaron `decidir` sin entrar en esa rama. Hizo falta que coincidieran
una ruptura y un dato macro para que el fallo asomara — y lo que lo cazó no fue una prueba, fue el
vigilante estrenado quince minutos antes.

**Lo que lo hace distinto del nº5:** allí el problema es una *réplica* de la lógica que diverge. Aquí
la lógica es la MISMA función, llamada desde dos sitios con argumentos distintos. No hay nada que
comparar: hay que saber que el segundo sitio existe.

**Regla:** antes de cambiar el comportamiento de una función, buscar **todas** sus llamadas y mirar
qué argumentos le pasa cada una — sobre todo los que caen en valores por defecto, que no aparecen
escritos en ninguna parte. Un `grep` de dos segundos, hecho ANTES, se habría ahorrado todo esto.

**Y el corolario, para cuando no se pueda evitar:** si una política vive en dos llamadas, que el
valor por defecto sea el **restrictivo**. Olvidarse de pasarla debe causar que se filtre de más —una
señal perdida, ruidosa y visible— y nunca que se filtre de menos, que es operar algo que nadie
autorizó.

---

## El hilo que une los trece

Los once son **la misma equivocación con distinto disfraz**: dar por bueno un número sin preguntarse
contra qué se compara.

- El percentil sin el R absoluto (1)
- La cartera sin el instrumento (2)
- El JSON sin la medición (3)
- La hora sin el huso (4)
- La prueba sin el código (5)
- El acierto sin el total (6)
- La ganancia protegida sin lo que cuesta protegerla (7)
- La duración sin preguntarse si se decidía de antemano (8)
- El arreglo sin el tamaño de lo que arregla (9)
- El R bruto sin el azar (10)
- La prueba sin su entorno (11)
- El umbral sin lo que la estrategia ya mide (12)

**La pregunta que los evita casi todos: «¿comparado con qué?».**
