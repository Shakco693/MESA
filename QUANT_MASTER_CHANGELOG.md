# QUANT MASTER — Changelog

## 2026-12-29
- pa: SL/TP medidos desde el ask/bid actual, no desde el cierre H1; si el precio ya pasó el stop, no se entra. Las operaciones PA
  anteriores a este cambio no son comparables con el backtest.
- f2: si el precio ya superó el nuevo stop chandelier se cierra a mercado (antes: rechazo 10016 en cada ciclo).
- runner: el fallo de un instrumento no deja sin gestión a los demás; MODO=real exige estrategia VALIDADA.
- mt5_client: un error de lectura de MT5 bloquea en vez de contar como 0 posiciones/operaciones; los cierres externos de posiciones
  de más de 4 días cuentan en el stop diario y en la racha.
- journal: con el estado corrupto se arranca en pausa.
- tests: `tests/test_seguridad_ejecucion.py` (160 pruebas en total).

## 2026-12-06
- risk: límites de cartera: 2 posiciones globales, 6 ops/día globales, 3 pérdidas seguidas, riesgo abierto ≤ 0,50 %.
- config: stop diario −1 % → −0,75 % (tope no relajable).
- mt5_client: `riesgo_abierto_usd()`, `perdidas_seguidas_hoy()`.
- centro: RISK DETECTED solo con riesgo concreto y con la causa visible; sentimiento y cruce H4 se muestran como contexto.
- tests: `tests/test_cartera.py` (103 pruebas en total).
- docs: QUANT_MASTER_AUDIT.md, QUANT_MASTER_RISK_REPORT.md.
- research/ilms: protocolo pre-registrado (+ enmienda 1: tope de score 100), estrategia ILMS-PA M15, arnés walk-forward 60/20/20,
  tests sin lookahead. Resultado: INSUFFICIENT_SAMPLE en los 4 activos; no se despliega.
- informes: QUANT_MASTER_BACKTEST.html, QUANT_MASTER_METRICS.csv.
