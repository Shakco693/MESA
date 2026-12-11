# Sala 3D de los agentes

Vista en tres dimensiones de los seis agentes de la Mesa (Radar, Noticias, Sentimiento, Gráficos,
Escéptico y Jefe). Se abre desde el panel, en **http://127.0.0.1:8777/oficina/**.

## Qué muestra y de dónde sale

Todo lo que se ve con un dato detrás viene de `GET /api/estado`, el mismo endpoint que usa el panel
2D. No hay ninguna cifra simulada:

| En la pantalla | Origen |
| --- | --- |
| color y animación de cada robot | `vivo.roles[<clave>].estado` → `ESTADO_MESA` en `src/data/office.ts` |
| frase bajo cada agente | `vivo.roles[<clave>].resumen` |
| detalle del panel lateral | `vivo.roles[<clave>].lineas` |
| equity, resultado del día, posiciones | `cuenta` (es decir, `data/panel.json`) |
| instrumento en análisis | `vivo.simbolo` |

Si el servicio no responde, se conserva la última lectura y aparece el aviso «sin conexión»: la sala
nunca inventa estados. Las pantallas y carteles del decorado llevan etiquetas pero **ninguna cifra**,
justamente para que no se confundan con los datos reales del HUD.

Es una vista de solo lectura. Pausar la Mesa o pedir un análisis se sigue haciendo en el panel.

## Compilar

El servicio sirve el resultado ya compilado desde `mesa/static/oficina/`, que **sí se versiona**, para
que la Mesa no necesite Node para arrancar. Tras tocar cualquier archivo de `src/`:

```sh
cd oficina3d
npm install     # solo la primera vez
npm run build   # escribe en ../mesa/static/oficina/
```

Para trabajar en la vista con recarga en caliente, con el servicio de la Mesa ya corriendo:

```sh
npm run dev     # http://localhost:5173 — las llamadas a /api van al 8777 por proxy
```

## Cuidado con los estados

`mesa/bitacora.py` define los estados de los roles (`ESTADOS_FINALES` más `en_espera`, `trabajando` y
`omitido`). Si se añade uno nuevo y no se traduce en `ESTADO_MESA`, el robot se quedaría gris sin que
fallara nada. `tests/test_panel_oficina.py` comprueba que la traducción los cubre todos.
