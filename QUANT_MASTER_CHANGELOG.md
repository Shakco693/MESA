# QUANT MASTER — Changelog

## 2026-12-06
- risk: límites de cartera: 2 posiciones globales, 6 ops/día globales, 3 pérdidas seguidas, riesgo abierto ≤ 0,50 %.
- config: stop diario −1 % → −0,75 % (tope no relajable).
- mt5_client: `riesgo_abierto_usd()`, `perdidas_seguidas_hoy()`.
- centro: RISK DETECTED solo con riesgo concreto y con la causa visible; sentimiento y cruce H4 se muestran como contexto.
- tests: `tests/test_cartera.py` (103 pruebas en total).
- docs: QUANT_MASTER_AUDIT.md, QUANT_MASTER_RISK_REPORT.md.
