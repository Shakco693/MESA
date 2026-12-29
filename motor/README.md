# motor — el simulador DON en Rust

Traducción de `research/montecarlo/base.operaciones` a Rust. Nada más. No decide, no sortea, no
opera: dadas unas velas y unas señales, devuelve las operaciones que salen.

## Para qué

El bloque 8 de `scripts/auditoria.py` **remide** los percentiles contra el azar en vez de leerlos —
existe porque el 9-dic-2026 una auditoría informó un 100 % donde lo real era 91,9. Remedir cuesta
200 carteras aleatorias × 4 instrumentos × ~75.000 barras de bucle. Medido el 17-dic-2026:

| | Python | Rust | |
|---|---|---|---|
| el bucle de las 800 carteras | 27,8 s | 0,12 s | **×242** |
| la auditoría completa | 60,9 s | 35,1 s | ×1,7 |

La segunda fila es la honesta: el bucle no era todo el tiempo de la auditoría. El resto son las
pruebas, la red y MT5, y eso no lo arregla Rust.

## Lo que NO hace, a propósito

- **No sortea.** Las entradas al azar las sigue eligiendo numpy en Python con su semilla. Si el
  sorteo viviera aquí, un percentil medido hoy no sería comparable con uno medido antes del motor y
  no habría forma de separar un cambio de motor de un cambio de resultado.
- **No promedia.** Devuelve los R en crudo. La primera versión promediaba y discrepaba de numpy en
  los dos últimos bits (numpy suma por pares), lo que obligaba a aflojar la prueba de equivalencia a
  una tolerancia — y una tolerancia es justo donde se esconde un índice desplazado en uno.
- **No sabe de fechas.** Devuelve índices de barra. El huso de MT5 (+2 h) ya ha dado disgustos aquí;
  quien llama mapea contra su propio índice, que es el único que sabe en qué hora está cada vela.

## La referencia es Python

`base.operaciones_py` es la verdad. Si las dos discrepan, la equivocada es esta.
`tests/test_motor_rust.py` lo exige **bit a bit** —no `approx`— sobre series sintéticas, sobre los
casos límite (ATR cero, todas las barras con señal, ninguna) y sobre los 10-25 años de H1 reales de
los cuatro instrumentos.

Esa prueba es además lo que protege del binario desactualizado: un `.pyd` viejo que se comporte
distinto la rompe. Uno que se comporte igual da igual que esté viejo.

## Compilar

```bash
cd motor && cargo build --release
cp target/release/mesa_motor.dll ../research/montecarlo/mesa_motor.pyd   # .so en Linux/macOS
```

O `python scripts/compilar_motor.py`, que hace las dos cosas y verifica que el binario importa.

El `.pyd` **se versiona** (como el build de `oficina3d/`): auditar no puede exigir tener instalado un
compilador. `motor/target/` no.

Toolchain usada: `stable-x86_64-pc-windows-gnu`, rustc 1.100.1. Se eligió GNU y no MSVC porque las
Build Tools de Visual Studio piden permisos de administrador que esta máquina no tiene. pyo3 con
`abi3-py39`, así que el mismo binario vale para Python 3.9 en adelante y no hay que recompilar al
actualizar Python.

## Si no está compilado

No pasa nada. `base.py` se cae al motor de Python y todo da lo mismo, más despacio. La Mesa en vivo
no usa esto para nada: es solo investigación y auditoría.
