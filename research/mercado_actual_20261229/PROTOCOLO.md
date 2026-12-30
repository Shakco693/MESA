# Mercado actual: protocolo, escrito antes de ver resultados (29-dic-2026)

Pedido: decidir con el mercado de hoy, no con historia lejana. Se mide **todo** lo que la Mesa puede abrir y lo que está pausado.

**Ventana:** entradas del 1-ene-2024 al 29-dic-2026 (3 años). Tramos: 2024-25 y 2026. Las velas anteriores solo calientan indicadores.
Tres años y no uno: con 12 meses casi ninguna familia pasa de 100 operaciones y se decidiría por ruido.
**Datos:** XM, neto de spread y swap. La señal es la de producción.

## Reglas

| Decisión | Condición en la ventana |
|---|---|
| **PAUSAR** | n ≥ 60 y R neto ≤ 0 |
| **SEGUIR** a 0,10 % | R neto > 0 |
| **SIN MUESTRA** | n < 60: no se decide por rentabilidad |
| **REACTIVAR o crear** (pausadas, y DON en corto) | R neto > 0 en los dos tramos, t ≥ 2 y percentil ≥ 95 contra el azar |

Nada sube de 0,10 %. El azar: mismas entradas por lado, mismo régimen y misma gestión, dentro de la ventana.

## Acertar más

El objetivo pedido es acertar la mayoría de señales. Se prueba en las familias que sigan: objetivo fijo a 0,5 · 1 · 1,5 · 2 · 3 R sin
trailing, contra la salida actual. Se elige con 2024-25 y se juzga en 2026. Se adopta solo si en 2026 sube el Sharpe **y** el R total no baja.

## Segunda parte: los bloqueos entre estrategias, escrita antes de correrla

Simulando el sistema entero aparece que los topes de posición descartan casi la mitad de las operaciones y el 62 % de la ganancia. Ya se
vio que quitar el tope de una cripto ayuda en 3 años; el resto no. Se prueban: posiciones por activo 1, 2 o 3 (siempre en la misma
dirección: comprar y vender a la vez sigue prohibido) × una o dos criptos a la vez. Riesgo 0,10 % cada una y tope de cuenta de 0,75 %.
**Se adopta la variante MENOS laxa que, frente a la actual, suba Sharpe y R/caída en 2024-25 y también en 2026, con P(≤0) < 0,05
en un remuestreo pareado por meses.** Si ninguna cumple, no se toca.

**Corrección tras la primera pasada:** la referencia estaba mal. `mesa/config.py` ya permite 2 criptos, así que «lo actual» es 1 por activo
× 2 criptos. Con la misma regla, la variante menos laxa por encima de la actual es 2 por activo × 2 criptos.
