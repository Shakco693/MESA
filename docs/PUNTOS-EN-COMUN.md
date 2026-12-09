# Puntos en común

Los [ADR](adr/) cuentan nueve decisiones separadas. Puestos uno al lado del otro, **los mismos ocho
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

## 5. Las pruebas que replican la lógica no prueban nada · **2 veces**

> La prueba usaba `est.d.get(...)`. El código usaba `est.get(...)`. `Estado` no tenía `get`.

Ambas veces la prueba pasaba en verde mientras el servicio reventaba, porque **reproducía** la lógica
en vez de **ejecutarla**. Y las dos veces el fallo estaba en una rama que solo corre cuando hace falta.

**Dónde pasó:** `guardar(est)` inexistente en el aviso de cierres ajenos · `est.get()` inexistente, que
tumbó el ciclo 35 minutos y dejó tres instrumentos sin evaluar.

**Regla:** una prueba de una rama crítica **llama al código real** o comprueba su fuente. Y si el
código trata un objeto como diccionario, el objeto tiene que serlo.

---

## 6. Más acierto no es más ganancia · **1 vez**

> Cerrar media posición en +1,5 R sube el acierto del **28 % al 45,5 %** y gana **415 R menos**.

**Dónde pasó:** [ADR-0005](adr/0005-no-se-protege-la-ganancia.md).

**Regla:** cualquier propuesta que «mejore el acierto» se mira con desconfianza. La métrica es el total
en R, no el porcentaje de aciertos.

---

## 7. Aflojar un filtro para que dispare más cuesta dinero · **4 veces**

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

## 8. Una prueba que pasa sola y falla en la suite · **1 vez**

> `test_limites_siguen_topados` esperaba `(1, 3, 0.75)` y veía `(0, 0, 0.0)`.

`load_settings()` llama a `load_dotenv(override=False)`, que **escribe el `.env` dentro de `os.environ`**.
Cualquier prueba que lo invocara sin un `.env` temporal dejaba `MODO=demo` metido en el proceso y
contaminaba todas las siguientes. Pasaba sola y fallaba en conjunto.

**Dónde pasó:** al añadir `tests/test_documentacion.py`, que ordena antes que `test_multi.py`. El fallo
llevaba latente desde antes; el fichero nuevo solo lo destapó.

**Regla:** `tests/conftest.py` aísla `os.environ` en cada prueba. Y si una prueba pasa sola pero falla
en la suite, el problema es **estado compartido**, no la prueba.

---

## El hilo que une los ocho

Los ocho son **la misma equivocación con distinto disfraz**: dar por bueno un número sin preguntarse
contra qué se compara.

- El percentil sin el R absoluto (1)
- La cartera sin el instrumento (2)
- El JSON sin la medición (3)
- La hora sin el huso (4)
- La prueba sin el código (5)
- El acierto sin el total (6)
- El R bruto sin el azar (7)
- La prueba sin su entorno (8)

**La pregunta que los evita casi todos: «¿comparado con qué?».**
