# ADR-0022 · El simulador de Monte Carlo se reescribe en Rust

**Estado:** aceptada (17-dic-2026) · **Grado:** A — equivalencia bit a bit con la referencia, verificada sobre los datos reales

## Contexto

El usuario pidió pasar código a Rust. La petición de partida era el proyecto entero, y se acotó a
esto por dos motivos que conviene dejar escritos, porque volverán a salir:

**1. Rust no puede hablar con MT5.** El paquete `MetaTrader5` es un `__init__.py` de constantes y un
`_core.cp314-win_amd64.pyd`: un binario cerrado de MetaQuotes. El protocolo que habla con
`terminal64.exe` es propietario y no está documentado, y MetaQuotes no publica API en C para
programas externos — lo oficial es ese paquete de Python y MQL5 *dentro* del terminal. Las tres
salidas posibles (incrustar CPython en el binario de Rust, un *Expert Advisor* en MQL5 haciendo de
puente por socket, o ingeniería inversa del protocolo) dejan Python o MQL5 en el camino de las
órdenes de todas formas.

**2. Reescribir `mesa/` rompería la invariante que sostiene los grados.** `estrategia_don.py` lo dice
en su propia docstring: *«Mismo código en la investigación y en vivo: lo único que cambia es de dónde
vienen las velas»*. Los percentiles de 96,2 % y los `t` de +2,78 valen porque el backtest ejecuta las
mismas líneas que operan. Con `mesa/` en Rust y `research/` en pandas, esa frase deja de ser verdad y
los grados A y B dejan de estar respaldados: habría que reescribir también las 7.740 líneas de
`research/` y volver a medirlo todo antes de operar un dólar.

Lo que sí es un problema real y sí es trabajo para Rust: el **bloque 8 de la auditoría**. Ese bloque
no lee los percentiles, los remide, y existe porque el 9-dic-2026 una auditoría informó un 100 %
donde lo real era 91,9 ([despliegue.json → `correccion_percentiles`](../../research/don/despliegue.json)).
Remedir cuesta 200 carteras aleatorias × 4 instrumentos × ~75.000 barras de bucle Python. Un control
que tarda se ejecuta menos veces, y éste es precisamente el control que ya falló una vez.

## Decisión

**Se traduce a Rust `research/montecarlo/base.operaciones`, y solo eso.** Vive en `motor/`, se expone
a Python con pyo3 y lo usa `base.py` si el binario está compilado.

Tres cosas se quedan fuera del motor a propósito:

- **El sorteo.** Las entradas al azar las sigue eligiendo numpy con su semilla. Si el sorteo viviera
  en Rust, un percentil medido hoy no sería comparable con uno medido antes del motor y no habría
  forma de distinguir un cambio de motor de un cambio de resultado.
- **La media.** El motor devuelve los R en crudo y promedia pandas. La primera versión promediaba en
  Rust y discrepaba de numpy en los dos últimos bits, porque numpy suma por pares y una suma
  secuencial no. Para el percentil daba igual —harían falta dos flotantes empatados para que un `>`
  cambiase de lado— pero obligaba a aflojar la prueba de equivalencia a una tolerancia, y una
  tolerancia es justo donde se esconde un índice desplazado en uno.
- **Las fechas.** Devuelve índices de barra. El huso de MT5 (+2 h) es una de las
  [trampas conocidas](../../.claude/skills/trampas-conocidas/SKILL.md) del proyecto; quien llama
  mapea contra su propio índice.

**La referencia sigue siendo Python.** `base.operaciones_py` no se toca ni para optimizarla: su
trabajo es ser la verdad contra la que se mide Rust. `MESA_MOTOR=python` fuerza la referencia sin
borrar el binario.

## Evidencia

**Equivalencia, que es lo único que da derecho a usarlo.** `tests/test_motor_rust.py` exige igualdad
**bit a bit**, no `pytest.approx`: las dos implementaciones hacen las mismas operaciones en f64 y en
el mismo orden, así que tienen que coincidir al último bit. 21 pruebas: series sintéticas con cinco
semillas, los dos caminos del bucle interior (salida por stop con `trail` corto, salida por tiempo
con `max_hold` corto), ATR cero —que sería una división por cero—, ninguna señal, todas las barras
con señal, `lados` en int32 (que es lo que da `astype(int)` en Windows), y los errores de series
desalineadas e índice fuera de rango.

Sobre los datos reales, la misma señal DON desplegada y los 10-25 años de H1 con los que se midieron
los percentiles:

| | barras | operaciones | |
|---|---|---|---|
| BTCUSD | 73.917 | 325 | idéntico bit a bit |
| GOLD | 83.645 | 403 | idéntico bit a bit |
| US100Cash | 63.402 | 424 | idéntico bit a bit |
| ETHUSD | 76.578 | 373 | idéntico bit a bit |

**Y la comprobación que de verdad importa**: la auditoría completa con los dos motores da los mismos
cuatro percentiles — 99,0 · 97,0 · 98,0 · 99,0.

**Velocidad.** Medido el 17-dic-2026, 12 núcleos:

| | Python | Rust | |
|---|---|---|---|
| el bucle de las 800 carteras | 27,8 s | 0,12 s | **×242** |
| la auditoría completa | 60,9 s | 35,1 s | ×1,7 |

La segunda fila es la honesta y conviene no citar solo la primera: el bucle nunca fue todo el tiempo
de la auditoría. El resto son las pruebas, la red y MT5, y eso Rust no lo arregla.

## Lo que cuesta

- **Un segundo lenguaje en el proyecto.** Cualquiera que toque el simulador tiene ahora que tocarlo
  en dos sitios, o acordarse de recompilar. La prueba de equivalencia convierte ese olvido en un
  fallo rojo en vez de en un número silenciosamente distinto, pero el coste de mantenimiento está
  ahí y no desaparece.
- **Un binario de 594 KB versionado.** Se versiona por el mismo motivo que el build de `oficina3d/`:
  auditar no puede exigir tener instalado un compilador. Es específico de Windows x86-64; en otra
  plataforma hay que recompilar o se cae al motor de Python. Con `abi3-py39` al menos no hay que
  recompilar al actualizar Python.
- **Riesgo de binario desactualizado.** Acotado, no eliminado: un `.pyd` viejo que se comporte
  distinto rompe `tests/test_motor_rust.py`; uno que se comporte igual es inofensivo. Lo que sí
  queda sin cubrir es alguien que edite `lib.rs`, no recompile y lea el resultado del binario viejo
  creyendo que ha probado su cambio.
- **La toolchain es GNU, no MSVC**, porque las Build Tools de Visual Studio piden permisos de
  administrador que esta máquina no tiene. Funciona, pero es el camino menos transitado de pyo3 en
  Windows y es donde aparecerá el problema si algún día aparece.
- **×1,7 en la auditoría no cambia la vida de nadie.** Si lo que se busca es que la auditoría sea
  rápida, el siguiente sitio donde mirar no es éste: es la suite de pruebas y las llamadas de red.

Lo que **no** cuesta: nada en vivo. `mesa/` no importa el motor. Si el binario desaparece, la
investigación y la auditoría siguen funcionando igual, más despacio.

## Cómo se revierte

Borrar `research/montecarlo/mesa_motor.pyd`. `base.py` se cae a la referencia en Python y todo sigue
dando lo mismo. Para quitarlo del todo, borrar `motor/`, el despachador del final de `base.py` y
`tests/test_motor_rust.py`, y devolver el bloque 8 de `scripts/auditoria.py` a su bucle de 200
iteraciones.

No hay estado que migrar ni decisión de trading que deshacer: esto es velocidad, no criterio.
