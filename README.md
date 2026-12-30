# Mesa de Trading BTC

Servicio en Python (Windows) que analiza **BTCUSD, Nasdaq 100 (US100Cash), Oro (GOLD) y EURUSD** cada hora de **07:00 a 22:00 (hora de El Salvador)**, envía señales a Telegram y, si el modo lo permite, abre operaciones en MT5 (XM) con **magic 7700000**. Solo gestiona sus propias posiciones: no toca NEXUS (magic 2026112800+N) ni ningún otro bot o EA.

> ⚠️ **Estado de la estrategia: ventaja NO demostrada.** Lee [Resultados del backtest](#resultados-del-backtest) antes de pasar de `solo_senales` a `demo`. No uses `real`.

## Arquitectura (6 roles)

| # | Rol | Tipo | Módulo |
|---|-----|------|--------|
| 1 | Radar: precio, ATR H1/H4, tendencia H1/H4/D1 (EMAs), cruce EMA20/80 H4 | determinista | `mesa/strategy.py` (`radar`) |
| 2 | Noticias: RSS CoinDesk, Cointelegraph, Decrypt; alerta de alto impacto | reglas + LLM opcional | `mesa/news.py` |
| 3 | Sentimiento: Fear & Greed (alternative.me), funding BTCUSDT (Binance > OKX > Bybit) | determinista + resumen | `mesa/sentiment.py` |
| 4 | Gráficos: Donchian, Bollinger, estructura HH/HL, soportes y resistencias | determinista | `mesa/strategy.py` (`graficos`) |
| 5 | Escéptico: veta si spread > 80, noticia de alto impacto, contra tendencia H4/D1 o R:R efectivo < 1,5 | determinista | `mesa/strategy.py` (`esceptico`) |
| 6 | Jefe: COMPRA / VENTA / ESPERAR, con entrada, SL y TP por ATR y confianza 0-100 | reglas + LLM opcional | `mesa/boss.py` |

**Reglas del LLM:** solo puede **bajar** la confianza o pasar a ESPERAR. Nunca cambia el lado, el SL ni el TP, ni sube la confianza. También puede añadir una alerta de noticias, pero no quitar la de las reglas. Así, lo que se opera en vivo es siempre un subconjunto de lo validado en el backtest. Si no hay clave o la API falla, todo sigue con reglas.

**Filtros duros en código** (`mesa/risk.py`; el `.env` solo puede endurecerlos):
- Confianza ≥ 70.
- Spread ≤ 80 USD.
- Riesgo 0,25 % del balance por operación, con el lote redondeado hacia abajo. Si ni el lote mínimo cabe, no se opera.
- Máximo 1 posición propia y 3 operaciones por día. En demo caben **dos por activo** si son de estrategias distintas y van en la misma dirección ([ADR-0032](docs/adr/0032-mercado-actual.md)); `MAX_POSICIONES=1` lo impide.
- Stop diario: −1 % del balance al inicio del día (realizado + flotante).
- Toda orden lleva SL y TP.

**Topes de cantidad en `MODO=demo`: 0 = sin límite** (y 0 es el valor por defecto en demo, para poder ajustar
estrategias sin que la mesa se quede sin cupo). Claves del `.env`: `MAX_POSICIONES`, `MAX_OPS_DIA`,
`MAX_POSICIONES_GLOBAL`, `MAX_OPS_DIA_GLOBAL`, `MAX_PERDIDAS_SEGUIDAS`, `STOP_DIARIO_PCT`,
`MAX_RIESGO_ABIERTO_PCT` y `ESPERA_CONSENSO_HORAS`. En `MODO=real` no cambia nada: valen los topes de siempre y
un 0 **no** significa «sin límite». Lo que no depende del modo: riesgo 0,25 % por operación, SL/TP, spread,
`MIN_RR` y la regla anti-entrada tardía. Sin topes, lo que impide
duplicar una posición es la firma de la señal: **una señal = una operación** (`mesa/senal.py`).

**Umbral del consenso por instrumento.** Por defecto el consenso pide 70 puntos a favor (de 100) y 45 de
margen sobre el lado contrario. Cada instrumento puede llevar el suyo con `UMBRAL_CONSENSO_<SIMBOLO>` y
`MARGEN_CONSENSO_<SIMBOLO>` en el `.env` (p. ej. `UMBRAL_CONSENSO_GOLD=60`, `MARGEN_CONSENSO_GOLD=40`). El
umbral del instrumento es además su **confianza mínima** en el filtro de riesgo, para que el Jefe no tumbe
con «confianza 60 < 70» una propuesta que el consenso ya aprobó. Condiciones:

- solo en `MODO=demo`; en `real` y `solo_senales` se ignoran y todos van con 70/45;
- suelo duro: umbral ≥ 50 y margen ≥ 25 (subirlos sí se puede, aprieta);
- **Bitcoin no tiene ajuste**: `UMBRAL_CONSENSO_BTCUSD` se ignora siempre. `BTCUSD` va con 70/45 y con
  `MIN_CONFIANZA` global, igual que antes.

Al arrancar, el log deja la línea `Umbral consenso por instrumento: BTCUSD 70/45, GOLD 60/40, ...`.

**Modos** (`MODO` en `.env`):
- `solo_senales` (por defecto): analiza y avisa, nunca opera.
- `demo`: opera solo si la cuenta conectada es demo.
- `real`: solo lo pone el dueño, a mano.

Con una cuenta que no es demo y `MODO` distinto de `real`, nunca opera.

## Instalación

```powershell
cd C:\ruta\donde\clonaste\mesa_trading_btc
python -m pip install MetaTrader5 pandas numpy requests python-dotenv tzdata pytest
copy .env.example .env      # y rellena TELEGRAM_TOKEN / TELEGRAM_CHAT_ID (y LLM_API_KEY si quieres)
python -m pytest            # 54 tests
```

El terminal **XM MT5 debe estar abierto y logueado** en tu cuenta (se recomienda una cuenta demo), con **Trading algorítmico** activado si vas a usar `MODO=demo`.

### Telegram

1. Crea un bot propio con **@BotFather**. Te da el `TELEGRAM_TOKEN`.
2. Escríbele cualquier cosa al bot. Saca tu chat_id con **@userinfobot** y ponlo en `TELEGRAM_CHAT_ID`.
3. Con un bot propio, pon `TELEGRAM_COMANDOS=1` para habilitar los comandos:
   - `/estado`
   - `/pausa`: sigue enviando señales, pero no abre órdenes.
   - `/reanudar`
   - `/cerrar_todo`: cierra solo las posiciones con magic 7700000.
4. `python -m mesa test-telegram` debe hacer llegar un mensaje.

> Si reutilizas el token del bot de **Miniverso**, deja `TELEGRAM_COMANDOS=0`. Dos programas leyendo `getUpdates` con el mismo token se roban los comandos entre sí. Enviar mensajes sí es compatible.

## Uso

```powershell
python -m mesa ciclo          # un ciclo completo ahora (ignora el horario)
python -m mesa estado         # cuenta, posiciones propias, ops y PnL de hoy
python -m mesa test-telegram  # mensaje de prueba
python -m mesa prueba-demo    # abre y cierra 0,01 lotes con SL/TP — se niega si la cuenta no es demo
python -m mesa servicio       # bucle continuo: ciclo a las HH:00:20 de 07 a 22 h + comandos
python -m scripts.backtest --ronda 2 [--refresh]
python -m scripts.robustez E_cruceH4_sl1.5_tp3
```

Registros:
- `logs/mesa.log`: log rotativo.
- `data/decisiones.csv`: **todas** las decisiones, incluidas las de ESPERAR. Guarda indicadores, vetos, confianza, si se ejecutó, ticket, lote y riesgo.
- `data/state.json`: pausa y último ciclo.

## Panel: la sala de agentes

Mientras el servicio corre, abre **http://127.0.0.1:8777**, o haz doble clic en `ABRIR_PANEL.bat`.

- Los 6 agentes aparecen en sus escritorios. En cada ciclo se van relevando:
  - **trabajando:** teclea, el monitor se mueve, la antena parpadea en azul y el globo muestra «…»;
  - **listo:** da un saltito y su conclusión aparece en el globo;
  - **alerta:** sale un «!» ámbar;
  - **veto:** se cruza de brazos con un ⛔.
- El Jefe estampa su decisión (COMPRA / VENTA / ESPERAR) en el tablero de la pared.
- Clic en un agente: muestra su razonamiento completo.
- **Analizar ahora (simulacro):** corre los 6 agentes en el momento. **Nunca abre órdenes** ni envía Telegram. Queda en el historial con 🔎.
- **Pausar / Reanudar órdenes:** los agentes siguen analizando, pero no se abre ninguna orden.
- Debajo de la sala:
  - cuenta y KPIs;
  - medidor de confianza con el umbral del instrumento (70 salvo que lleve el suyo);
  - posiciones propias;
  - historial de decisiones;
  - log en vivo.

Seguridad del panel:
- Solo escucha en `127.0.0.1` y solo lee archivos de `data/` y `logs/`.
- No existe ninguna acción que abra o cierre operaciones.
- Las acciones exigen la cabecera `X-Mesa`, lo que bloquea que otra web las dispare.

Si el servicio está apagado, `python -m mesa panel` muestra el último estado guardado.

Configuración en `.env`:
- `PANEL_PORT=8777`.
- `PANEL_PAUSA_VISUAL=0.8`: segundos entre agentes, para que se vea el relevo.

## Dejarlo corriendo (Programador de tareas de Windows)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\instalar_tarea.ps1
Start-ScheduledTask -TaskName MesaTradingBTC
```

La tarea **MesaTradingBTC**:
- arranca al iniciar sesión, con un vigía diario a las 06:55;
- se reintenta cada minuto si falla;
- no tiene límite de tiempo;
- un lock (`data/servicio.lock`) impide que corran dos instancias **en esta computadora**.

El lock no cruza computadoras. Si la Mesa quedara encendida en otra (la laptop anterior, un VPS) contra la
misma cuenta MT5, cada proceso solo contaría lo que abre él y los límites (posiciones, operaciones al día,
stop diario) dejarían de cuadrar. Para eso, al arrancar y cada 10 min el servicio compara la cuenta con su
registro local (`tickets_propios` en `data/state.json`): si hay posiciones con el magic 7700000 que no
abrió, o entradas con ese magic en las últimas 2 h que no registró, avisa por log y por Telegram
(«posible otra mesa corriendo en la misma cuenta»). Solo avisa: no cierra ni toca nada.

Necesita tu sesión de Windows abierta y el terminal MT5 abierto: la API de MT5 no funciona sin el terminal. Si MT5 se cae, el servicio reconecta solo y avisa por Telegram como máximo una vez por hora.

Para quitarla: `Unregister-ScheduledTask -TaskName MesaTradingBTC -Confirm:$false`

## Resultados del backtest

Condiciones:
- BTCUSD H1 de XM, último año (2025-12-05 → 2026-12-05).
- Spread fijo de 40 USD.
- Decisión al cierre de cada vela H1 en horario 07-22 de El Salvador, entrada en la apertura siguiente.
- Si el SL y el TP caen en la misma vela, se asume el SL.
- Se aplican los límites (3 ops/día, 1 posición, stop diario) y riesgo de 0,25 %.

Protocolo:
- Variantes fijadas **antes** de correrlas: 4 por ronda, sin barridos.
- Se elige por PF en IS (primeros 8 meses) y se reporta OOS (últimos 4 meses).

| Ronda | Variante | Ops | Win % | PF año | DD % | PF IS | PF OOS |
|---|---|---|---|---|---|---|---|
| 1 | A Donchian20 H1, SL 1,5 / TP 3 ATR | 111 | 33,3 | 1,00 | 3,7 | 0,97 | 1,03 |
| 1 | B Donchian20 H1, SL 2 / TP 4 | 102 | 26,5 | 0,72 | 6,3 | 0,64 | 0,85 |
| 1 | C Donchian55 H1, SL 1,5 / TP 3 | 54 | 31,5 | 0,92 | 3,7 | 0,90 | 0,94 |
| 1 | D Donchian55 H1, SL 2 / TP 4 | 49 | 20,4 | 0,51 | 5,8 | 0,55 | 0,47 |
| 2 | **E cruce EMA20/80 H4, SL 1,5 / TP 3 ATR H4** (elegida) | 7 | 42,9 | **1,49** | **0,5** | 1,99 | 1,00 |
| 2 | F cruce EMA20/80 H4, SL 2 / TP 4 | 7 | 42,9 | 1,49 | 0,5 | 1,99 | 1,00 |
| 2 | G pullback H1 en tendencia H4, SL 1,5 / TP 3 | 76 | 28,9 | 0,81 | 4,4 | 0,62 | 1,50 |
| 2 | H pullback H1 en tendencia H4, SL 2 / TP 4 | 49 | 36,7 | 1,16 | 1,5 | 1,04 | 1,66 |

**Lectura honesta:**
- La variante E cumple el criterio literal del encargo (PF ≥ 1,3 y DD ≤ 15 %), pero con **7 operaciones en un año**. Eso no tiene valor estadístico.
- El control de robustez de la **misma** variante sobre 2019-2026 da **PF 1,03 con 38 operaciones**. Por años:

  | Año | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
  |---|---|---|---|---|---|---|---|---|
  | PF | 3,97 | 1,99 | 0 | 4,0 | 0,66 | 0 | 2,66 | 1,0 |

  En resumen: **sin ventaja**.
- La ruptura Donchian H1 no tiene ventaja con los costos de XM, igual que se vio en investigaciones anteriores.
- La ventaja de tendencia H4 en cripto existe en la literatura y en estudios previos, pero se basa en **dejar correr** la tendencia con salida móvil. Un TP fijo con R:R 1,5 la recorta.
- Se dejó de buscar a propósito tras 2 rondas (8 variantes). Seguir ajustando hasta "encontrar" PF 1,3 sería sobreoptimizar.
- El DD es bajo porque el riesgo por operación es 0,25 %, no porque la estrategia sea buena.
- Resultados completos: `data/backtest_ronda1.json`, `data/backtest_ronda2.json` y `data/robustez_E_cruceH4_sl1.5_tp3.json`.

**Recomendación:** dejar `MODO=solo_senales` y acumular el CSV de decisiones varias semanas antes de considerar `demo`. Si se quiere una estrategia con ventaja real, el siguiente paso es otro experimento pre-registrado: tendencia H4 con salida por trailing o por cruce inverso, que choca con el "TP fijo" del encargo.

## Multi-instrumento (desde 2026-12-06)

- Con `CICLO_MIN=5` y horario `0–23`, los agentes analizan **cada 5 minutos, las 24 h** (configuración activa desde 2026-12-06). Analizar más seguido no crea más operaciones: la señal es el cruce EMA20/80 en velas H4 cerradas. Una señal repetida no se reenvía a Telegram.
- En cada turno, los 6 agentes hacen un ciclo para cada instrumento, uno tras otro. Los que tienen el mercado cerrado se saltan: el último tick tiene más de 15 min de antigüedad respecto al de BTCUSD (fin de semana, festivos, pausa diaria).
- Límites: **1 posición y 3 operaciones al día por instrumento**. Riesgo 0,25 % por operación, así que como máximo hay un 1 % en riesgo a la vez. El **stop diario de −1 % es global** y detiene los cuatro. En `MODO=demo` estos topes de cantidad vienen **sin límite** (ver arriba); el riesgo por operación no cambia.
- Spread máximo por instrumento (tope duro en `mesa/config.py`): BTCUSD 80, US100Cash 15, GOLD 1,0, EURUSD 0,0006.
- **Noticias y Sentimiento solo aplican a BTCUSD**, porque sus fuentes son cripto. En los otros tres aparecen como "no aplica". No hay veto por noticias ni calendario económico (NFP, IPC, FOMC) para esos instrumentos.
- `decisiones.csv` lleva la columna `simbolo`. El archivo anterior se guardó como `decisiones_formato_anterior.csv` y sus filas se copiaron con `simbolo=BTCUSD`.

### Backtest de la misma estrategia en los otros instrumentos

`python -m scripts.backtest_multi`. Usa la variante E sin cambios, unos 10 años de H1 de XM y el spread real (el mayor entre la mediana histórica y el actual). Protocolo fijado antes de correrlo. Resultados en `data/backtest_multi.json`.

| Instrumento | Historial ~10 años | Último año | Criterio (PF ≥ 1,3 y DD ≤ 15 % último año; PF historial ≥ 1) |
|---|---|---|---|
| US100Cash | 31 ops · PF 0,80 · −1,1 % | 7 ops · PF 0,80 | ✘ |
| GOLD | 38 ops · PF 1,16 · +1,0 % | 2 ops · 2 ganadas | ✔ (2 operaciones: sin valor estadístico) |
| EURUSD | 45 ops · PF 1,21 · +1,5 % | 2 ops · PF 1,99 | ✔ (2 operaciones: sin valor estadístico) |
| BTCUSD | 32 ops · PF 0,66 · −2,0 % | 7 ops · PF 1,49 | ✘ |

**Ninguno tiene ventaja demostrada.** Se activaron los cuatro en DEMO por decisión del usuario, para acumular resultados reales.

## Interferencias conocidas

- **BOT_Cierre_Positivo** (el EA que cierra todo con +10 USD), si está activo en el terminal, puede cerrar también las posiciones de la Mesa. La Mesa no lo toca. Desactívalo o exclúyele el magic 7700000 si vas a operar en demo.
- La `DEEPSEEK_API_KEY` del entorno de Windows respondió **401 (no autorizada)** el 2026-12-05. Mientras no se renueve, los roles 2, 3 y 6 funcionan solo con reglas.

## Tests

```
python -m pytest
```

54 tests:
- sizing (nunca excede el riesgo);
- límites (modo, demo/real, confianza, spread, posiciones, ops/día, stop diario, SL/TP);
- Escéptico (spread, noticia, contra tendencia, R:R efectivo);
- Jefe (el LLM no puede subir la confianza ni cambiar SL/TP; si el LLM cae o devuelve basura, se usan las reglas);
- RSS y Telegram (solo el chat autorizado);
- topes del `.env`;
- simulador (spread pagado, SL primero en vela ambigua, máximo de ops por día).
