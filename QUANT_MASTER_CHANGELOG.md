# QUANT MASTER — Changelog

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
