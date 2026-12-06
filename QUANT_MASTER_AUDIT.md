# QUANT MASTER — Auditoría integral del repositorio (2026-12-06)

Alcance: `mesa_trading_btc` (Mesa de Trading, cuenta XM **DEMO** 345557367, magic 7700000).
Controles DEMO verificados y **no modificados**: `MODO=demo`, sin órdenes reales, sin credenciales en código
(token/chat_id solo en `.env`, que no está en git). Bots ajenos (NEXUS, `Experts\Bitcoin`) no se tocan.

## 1. Inventario de componentes

| Componente | Archivo(s) | Estado |
|---|---|---|
| Servicio continuo (ciclo 30 s, tarea programada `MesaTradingBTC`) | `mesa/runner.py`, `mesa/__main__.py` | En producción demo |
| Radar (precio, ATR, tendencias H1/H4/D1, cruce EMA H4) | `mesa/strategy.py`, `runner.py` | Operativo |
| Noticias (RSS cripto, alto impacto) | `mesa/news.py` | Operativo, solo BTC |
| Sentimiento (Fear & Greed, funding) | `mesa/sentiment.py` | Operativo, solo BTC; ajusta confianza −5/−10, **no veta** |
| Gráficos / Escéptico (propuesta + vetos) | `mesa/strategy.py` | Operativo; el veto de tendencia no aplica a F2 |
| Jefe (decisión, LLM opcional, filtros duros) | `mesa/boss.py`, `mesa/risk.py` | Operativo |
| Estrategia en vivo F2 (régimen EMA50/200 D1 + chandelier) | `mesa/estrategia_f2.py` | INCUBACIÓN en GOLD, US100Cash, BTCUSD (riesgo 0,10 %) |
| Despliegue por instrumento | `research/instrumentos/despliegue.json` | EURUSD = SOLO_ANALIZA |
| Vigilancia (reglas de corte, informe semanal) | `mesa/vigilancia.py` | Operativo (cada hora, lunes 08:00) |
| Cliente MT5 (solo magic propio) | `mesa/mt5_client.py` | Operativo |
| Panel / Command Center | `mesa/panel.py`, `mesa/static/*.html` | `127.0.0.1:8777` |
| Diario y bitácora | `mesa/journal.py`, `mesa/bitacora.py` | CSV + eventos.jsonl |
| Laboratorio de investigación | `research/oro/`, `research/instrumentos/` | Simulador con costes reales, protocolos pre-registrados |
| Datos | `data/*_h1_multi.csv` (H1 ~10 años), `data/*_m15.csv` (M15: BTC 17 meses, resto ~25 meses) | Sin histórico M5/M1 útil |
| Tests | `tests/` | 103 pruebas, todas pasan |

## 2. Diagnóstico técnico (priorizado)

**P0 — seguridad / riesgo de cartera** (corregido en esta entrega)
- No había tope GLOBAL de posiciones: con 4 instrumentos podían coexistir 4 posiciones. → máx. 2.
- No había tope de pérdidas consecutivas ni de riesgo abierto agregado. → 3 pérdidas seguidas/día; riesgo abierto ≤ 0,50 %.
- Stop diario era −1 %. → −0,75 % (tope no relajable en `config.py`).
- Máx. operaciones solo por instrumento (3). → además 6 por día en toda la cartera.

**P1 — transparencia de decisiones**
- "RISK DETECTED" se encendía con cualquier rol en alerta, incluido sentimiento extremo o un cruce H4, sin decir por qué.
  → Ahora cada alerta lleva `causa` y `tipo_alerta` (riesgo / contexto / señal). RISK DETECTED solo con riesgo concreto
  (noticia de alto impacto, veto) y muestra la causa bajo el indicador; el contexto se muestra como "Contexto (no veta)". *(hecho)*
- El Jefe ya explica la condición que falta y el precio para re-evaluar en F2
  (p. ej. "régimen D1 bajista; sin señal: espera cierre < X (mín. 20 días)"). Se mantiene.

**P2 — estrategia / ventaja**
- Ninguna familia probada (v1, v2 F0–F6, R3, escenario de costes, R4) aprobó IS+OOS con el protocolo.
  Las familias de tipo SMC/ILMS (F6 barrida de liquidez M15, R4 ruptura+retroceso) **ya fallaron**.
- F2 está en incubación: OOS 2023+ positivo en los tres instrumentos, pero con sesgo de selección; no es una ventaja demostrada.
- Con riesgo 0,10 % y lote mínimo ≤ 0,25 %, GOLD y US100Cash casi nunca pueden abrir (el lote mínimo arriesga 0,35 % / 0,27 %).
  Subir el tope es decisión del usuario.

**P3 — datos**
- No hay histórico M5/M1 de longitud útil (M5 ~8 meses, M1 ~7 semanas en el terminal). La confirmación M5 obligatoria del
  prompt no puede validarse con ≥ 200 operaciones por activo → se marcará `INSUFFICIENT_SAMPLE` en vez de inventarla.
- M15: ~17–25 meses por activo. Suficiente para un walk-forward 60/20/20, probablemente no para 200 operaciones de setups A/A+.

**P4 — deuda menor**
- `mesa/backtest.py` describe la antigua estrategia M5 (retirada); se conserva como referencia.
- Avisos de pandas (`weekday`) en tests: cosméticos.

## 3. Plan por fases

| Fase | Contenido | Estado |
|---|---|---|
| A | Auditoría, inventario, diagnóstico | Hecho (este documento) |
| B | Gestor de riesgo de cartera (2 pos., 6 ops, 3 pérdidas, 0,50 % abierto, −0,75 % diario) + tests | Hecho |
| C | RISK DETECTED con causa; sentimiento como contexto | Hecho |
| D | ILMS-PA como candidato de investigación: protocolo pre-registrado, score 0–100 (A ≥ 80, A+ ≥ 90), RR ≥ 2, walk-forward 60/20/20 en M15, ≥ 200 operaciones o INSUFFICIENT_SAMPLE | Hecho: **INSUFFICIENT_SAMPLE en los 4** (27–53 ops) y negativo en GOLD/NAS/BTC |
| E | Informes QUANT_MASTER_BACKTEST.html / METRICS.csv con los resultados reales de D (sin datos simulados presentados como reales) | Hecho |
| F | Solo si D aprueba: despliegue en INCUBACIÓN con la regla de siempre; si no, queda SOLO_ANALIZA | No aplica: ILMS-PA no se despliega |

Reglas que no cambian: no se relajan filtros para operar más; nada pasa a VALIDADA sin aprobar el protocolo; el usuario decide MODO, credenciales y topes de riesgo.

## 4. Resultado de la fase D (ILMS-PA, walk-forward 60/20/20, M15, costes reales)

| Activo | n | PF | R total | TRAIN | VALID | TEST | Veredicto |
|---|---|---|---|---|---|---|---|
| GOLD | 30 | 0,74 | −4,4 | −0,3 R | −3,0 R | −1,1 R | INSUFFICIENT_SAMPLE |
| US100Cash | 27 | 0,64 | −4,7 | −0,7 R | −2,9 R | −1,2 R | INSUFFICIENT_SAMPLE |
| EURUSD | 53 | 1,15 | +4,1 | +3,1 R | +1,9 R | −0,9 R | INSUFFICIENT_SAMPLE |
| BTCUSD | 37 | 0,41 | −16,0 | −9,1 R | −5,2 R | −1,6 R | INSUFFICIENT_SAMPLE |

- Embudo: setups completos (barrido + CHOCH + desplazamiento + zona + confirmación) en ~2 años: 42–105 por activo; con score ≥ 80 y
  sin solapes quedan 27–53. **El mínimo de 200 es inalcanzable con el histórico del broker** (M15 desde 2022; BTC desde 2024).
- Con la muestra disponible no hay indicio de ventaja: tres activos pierden y EURUSD falla TEST, vecindad y costes ×1,5.
- El tramo M15 2022–2024 (BTC 2024–2025) no se ha usado: queda reservado como fuera de muestra limpio para un candidato futuro.
- Desvío declarado: confirmación en M15, no en M5 (sin histórico M5 suficiente); sin filtro histórico de noticias.
- Detalle: QUANT_MASTER_BACKTEST.html, QUANT_MASTER_METRICS.csv, research/ilms/resultados.json.
