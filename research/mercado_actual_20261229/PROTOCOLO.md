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
