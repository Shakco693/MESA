---
name: auditoria-de-la-mesa
description: Cómo comprobar que la Mesa de Trading está realmente funcionando, qué opera cada instrumento y por qué no abre. Úsalo cuando pregunten por el estado, cuando algo no abra operaciones, o antes y después de cualquier reinicio.
---

# Auditoría de la Mesa

## Lo primero

```bash
python scripts/auditoria.py            # completa, remide percentiles (~4 min)
python scripts/auditoria.py --rapido   # omite la remedición
```

Comprueba proceso único, árbol limpio, pruebas, errores desde el arranque, los cuatro instrumentos
ciclando, cuenta demo, despliegues con canal y percentil **remedido**, los filtros de riesgo con una
señal simulada por instrumento, y los seis agentes con sus fuentes.

**El bloque 8 remide los percentiles en vez de leerlos.** Existe porque una auditoría anterior informó
dos valores heredados que eran falsos (100 % cuando lo real era 95,8 y 91,9).

## Cuando «no abre operaciones»

El orden importa: casi siempre es lo último, no lo primero.

1. **¿Hay señales distintas?** El CSV apunta **una fila por evaluación** y la Mesa reevalúa cada 30 s.
   Leer «185 señales» es un error: eran 185 filas de **13 señales distintas**.
   ```python
   h["firma"] = h.simbolo+"|"+h.accion+"|"+h.estrategia+"|"+h.sl.round(2).astype(str)
   h.drop_duplicates("firma")
   ```
   La Mesa ejecuta el **70-77 %** de las señales distintas que genera. El cuello de botella no suele ser
   la ejecución.

2. **¿Qué familia puede operar cada instrumento?** `don_despliegue(sym)`, `consenso_activo(s, sym)`,
   `pa.despliegue()["estado"]`. Una familia en `SOLO_ANALIZA` mide y no abre.

3. **¿Qué dice `motivo_ejecucion`?** Es la columna que da la razón real del rechazo. `motivo` guarda la
   razón de la *estrategia*, que es otra cosa.

4. **El régimen.** DON solo compra por encima de la EMA200. Si el instrumento está por debajo, no abre
   y **es correcto**. El 11 % del tiempo los cuatro están bajistas a la vez.

5. **Las guardas.** `MIN_SL_SPREADS` y `MAX_CIERRES_AJENOS`. La segunda bloquea el resto del día.

## Qué debería estar operando

| | canal | grado | ADR |
|---|---|---|---|
| ETHUSD | 150 | A | [0004](../../../docs/adr/0004-canal-por-instrumento.md) |
| US100Cash | 150 | A | [0004](../../../docs/adr/0004-canal-por-instrumento.md) |
| BTCUSD | 200 | B | [0004](../../../docs/adr/0004-canal-por-instrumento.md) |
| GOLD | 200 | B | [0004](../../../docs/adr/0004-canal-por-instrumento.md) |

Solo **DON** opera. PA está apagada ([ADR-0006](../../../docs/adr/0006-pa-apagada.md)) y el consenso
cortado ([ADR-0007](../../../docs/adr/0007-no-se-tocan-los-umbrales.md)).

**Expectativa honesta:** ~97 operaciones al año entre los cuatro, una cada 3,8 días de media. Días
enteros sin abrir son normales.

## Reiniciar

```bash
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -like '*mesa servicio*' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }"
# y relanzar: python -m mesa servicio   (desde la raíz, oculto)
```

Confirmar siempre después: una sola instancia, el log con `Límites de cantidad` y `SL mínimo 4 spreads`,
y los cuatro instrumentos en los ciclos siguientes.

## Separar lo nuestro de lo ajeno

La cuenta 345557367 la operan **varios sistemas**. El magic de la Mesa es **7700000** y solo ese.

- El magic `777001` **no es nuestro**: es QuantBrain/Miniverso.
- En 30 días la cuenta tuvo 5.180 operaciones ajenas y 28 de la Mesa.
- Una posición es de la Mesa si **la abrió** la Mesa, aunque la cierre otro. Filtrar el P&L por el magic
  del *cierre* se deja fuera las que cerró un tercero — pasó, y dio una cifra falsa.
- `CLOSED.ex5` (`BOT_Cierre_Positivo`) cierra posiciones de **cualquier** magic al llegar a +10 USD.
  Con él activo DON pasa de PF 1,76 a **0,04** ([ADR-0009](../../../docs/adr/0009-parar-si-otro-cierra-nuestras-posiciones.md)).

## Trampas al diagnosticar

Antes de dar un número por bueno, pasar por
[trampas-conocidas](../trampas-conocidas/SKILL.md). Las dos que más salen aquí: el huso de MT5 (**+2 h**)
y leer un valor guardado en vez de remedirlo.
