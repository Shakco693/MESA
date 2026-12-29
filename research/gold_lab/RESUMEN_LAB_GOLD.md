# Laboratorio Cuantitativo de Oro (GOLD) — 26 Dic 2026

## 1. Diagnóstico del Estado Actual (Dos Sistemas en Oro)

### A. `mesa_trading_btc` en `GOLD`
- **`DON` (ACTIVA, `0.10%` riesgo):** Donchian `200` H1, solo compras, régimen `EMA200 D1`, `SL 1.5 ATR`, `Trail 6.0 ATR`, `TP 12.0 ATR`, `max_velas 120`. Sólida en 10.2 años (`PF IS 1.430 / OOS 1.705`, `+113.83R`, percentil `95.3%` vs azar), pero de **baja frecuencia** (`2.3 ops/mes`) y drawdown prolongado (`29.47R`, `R/DD 3.86`).
- **`AGIL` (EXPERIMENTAL, M15/H1 bidireccional):** En el backtest sobre `data/gold_m15.csv` (`50,000` velas M15, `2024-10-22` → `2026-12-04`), genera `2,680` operaciones (`105.5/mes`) con `PF IS 0.976 / OOS 1.043`, `R = +2.10R`, `MaxDD = 67.41R` (`R/DD = 0.03`) y cae a **`PF OOS 0.984`** bajo estrés `1.5×` spread. En `operaciones_cerradas.jsonl` (5 cierres recientes en GOLD, 23–24 dic), 3 fueron ventas en sesión Asia/NY con resultado neto prácticamente plano (`+$17.36` total entre 5 ops).
- **Spread real medido en XM:** mediana histórica en CSV `$0.30–$0.40` (`30–40 pts`); mediana en vivo dic-2026 (`decisiones.csv`, `5,000` filas) **`$0.55`** (`p25 $0.53`, `p95 $0.57`, tope configurado `$1.00`).

### B. `GOLD_NEXUS` (`v4.20-NEXUS`, magic `20261124`)
Auditoría de `GOLD_NEXUS.mq5`, `NEXUS_RUN402_v4.mqh`, `NEXUS_SESS_v4.mqh`, `NEXUS_SCORE416_v4.mqh` y logs MT5 del `17` al `26 dic 2026`:
1. **Estrangulamiento severo de entradas automáticas:** `16,140` bloqueos `SCORE_BAJO`, `1,896` `TEND_LEJOS`, `1,083` `ESPERA_GATILLO`, `527` `H1_CONTRA` y `273` `CONFLICTO_TF`. Del `23` al `26 dic`, **`0` aperturas automáticas** (solo entradas `SHAKO MANUAL` el 24 dic).
2. **Fuga cuantificada por BE ultra-temprano (`RUN402`):** los logs del 22 y 24 dic muestran `BE por +0.80` y `+2.50` USD sobre stops de `$10–$14` (`+0.08R` a `+0.25R`). En nuestra prueba controlada sobre `10.2` años de H1, mover el BE en `+0.25R` destruye el sistema: baja el retorno de **`+173.66R`** (`BE +1.5R`) / **`+184.35R`** (`BE +2.0R`) a **`+69.28R`**, sube el `MaxDD` de `18–21R` a **`35.01R`**, y desploma `R/DD` de **`8.35–10.12`** a **`1.98`**.
3. **Calibración invertida del score (documentada en `NEXUS_SCORE416_v4.mqh`):** correlación histórica `score ↔ R = -0.096` (scores altos 76–92 promediaban R negativo por perseguir impulsos).

---

## 2. Datos y Metodología (Cero Lookahead + Spreads Reales XM)
- **Dataset principal H1:** `data/gold_h1_multi.csv` — `60,000` velas H1 (`2016-10-04 21:00` → `2026-12-04 22:00`, **10.17 años**).
  - **IS 60%:** `36,000` velas (`2016-10-04` → `2022-11-11`).
  - **OOS 40%:** `24,000` velas (`2022-11-11` → `2026-12-04`, incluye el rally `+64.1%` de 2025 y la corrección bajista `-13.6%` de 2026).
- **Dataset M15 (baseline `AGIL`):** `data/gold_m15.csv` — `50,000` velas M15 (`2024-10-22` → `2026-12-04`, `2.12` años).
- **Validación larga (25 años):** `data/universo/GOLD.csv` — `83,757` velas H1 (`2001-06-04` → `2026-12-11`).
- **Ejecución realista:** señal al cierre de vela `i`, entrada en `open[i+1]` pagando spread real del CSV con piso `$0.35` (+ prueba de estrés `1.5×` spread y prueba con spread fijo vivo `$0.55`). En choque intravela SL vs TP gana SL; BE y trailing se actualizan después de evaluar el SL.

---

## 3. Tabla Comparativa de Hipótesis (10.2 Años H1, salvo H0b en M15)

| Hipótesis | Trades (t/m) | WR | PF IS | PF OOS | Total R | MaxDD | R/DD | Golazos >=3R | Meseta IS&OOS | Stress 1.5x (PF OOS / R) | Live $0.55 (PF OOS) | Percentil vs Azar |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| **H0a — `DON200_D1` (baseline actual)** | 285 (2.3/m) | 24.6% | 1.430 | 1.705 | +113.83R | 29.47R | 3.86 | 38 | — | 1.696 / +109.8R | 1.695 | **95.3%** |
| **H0b — `AGIL_M15` (2024–2026, M15)** | 2,680 (105.5/m) | 36.2% | 0.976 | 1.043 | +2.10R | 67.41R | 0.03 | 154 | — | **0.984** (negativo) | — | — |
| **H2 — `ORB_LON_LONG_MH24` (GANADORA #1)** | **651 (5.3/m)** | **43.2%** | **1.473** | **1.553** | **+184.26R** | **24.86R** | **7.41** | **74** | **246/256 (96.1%)** | **1.506 / +152.8R** | **1.454** | **100.0%** |
| **H2 — `ORB_LON_LONG_MH96`** | 574 (4.7/m) | 44.9% | 1.516 | 1.751 | +193.08R | 32.40R | 5.96 | 65 | 246/256 (96.1%) | 1.721 / +171.6R | 1.720 | **100.0%** |
| **H1 — `MOM_D30_LONG_24h` (GANADORA #2)** | **578 (4.7/m)** | **46.2%** | **1.540** | **1.582** | **+173.66R** | **20.81R** | **8.35** | **59** | **419/432 (97.0%)** | **1.551 / +152.5R** | **1.550** | 83.3% (PF 89.3%) |
| **H1 — `MOM_D30_LONG_LNNY` (07–19 UTC)** | 483 (4.0/m) | 45.1% | 1.423 | 1.792 | +150.24R | 17.04R | **8.81** | 54 | 419/432 (97.0%) | 1.733 / +143.0R | 1.732 | 82.0% (PF 87.3%) |
| H1 — `MOM_D30_BIDIR_LNNY` | 812 (6.7/m) | 41.1% | 1.195 | 1.581 | +161.54R | 24.49R | 6.60 | 79 | 273/432 (63.2%) | 1.533 / +141.0R | 1.533 | — |
| H2 — `ORB_LON_BIDIR_MH96` | 1,055 (8.7/m) | 42.9% | 1.249 | 1.286 | +157.53R | 53.00R | 2.97 | 91 | — | 1.256 / +126.1R | 1.256 | — |
| H3 — `PULLBACK_LONG_24h` (ADX>=25) | 464 (3.8/m) | 42.5% | 1.223 | 1.837 | +121.62R | 17.56R | 6.93 | 47 | 181/288 (62.8%) | 1.808 / +103.1R | 1.807 | 85.3% |

### Validación de 25 Años (`data/universo/GOLD.csv`, `2001–2026`, `83,757` velas H1)
- `DON200_D1`: `n=341`, `PF IS 1.884 / OOS 1.331`, `+144.3R`, `R/DD 4.90`, `49` golazos.
- `MOM_D30_LONG_24h`: `n=797`, `PF IS 1.414 / OOS 1.428`, `+187.2R`, `R/DD 5.49`, `79` golazos.
- `MOM_D30_LONG_LNNY`: `n=629`, `PF IS 1.278 / OOS 1.633`, `+150.7R`, `R/DD 6.74`, `64` golazos.
- `ORB_LON_LONG_MH24`: `n=853`, `PF IS 1.314 / OOS 1.364`, `+166.9R`, `R/DD 4.26`, `85` golazos.

---

## 4. Hipótesis H4 — Sesgo Long/Short, Sesiones y Gestión de BE
- **Asimetría Long vs Short (confirmada en las 5 familias H1):** las ventas destruyen capital a lo largo de 10 años (`MOM 24h`: Longs `+155.1R` vs Shorts `-51.0R`; `ORB`: Longs `+171.1R` vs Shorts `-36.6R`; `PULLBACK`: Longs `+121.6R` vs Shorts `-15.3R`). Incluso en el año bajista **2026 (`-13.6%`)**, las estrategias solo-compras terminaron en fuerte positivo (`DON +13.78R`, `MOM_LNNY +23.11R`, `ORB_MH24 +21.96R`).
- **Sesiones en `MOM_D30_LONG_24h`:** Asia (`+59.9R`, `PF OOS 2.65`), Londres (`+44.1R`, `PF OOS 1.51`) y NY (`+68.5R`, `PF OOS 1.45`) aportan; **`20:00–23:59 UTC` es peso muerto** (`83` ops, `PF IS 1.00 / OOS 1.07`, `+1.2R`).
- **Efecto del BE prematuro:** `BE +0.25R` (`R/DD 1.98`, `+69.3R`) vs `BE +1.50R` (`R/DD 8.35`, `+173.7R`) vs `BE +2.00R` (`R/DD 10.12`, `+184.4R`).

---

## 5. Sinergia de Portafolio en `GOLD` (10.2 Años H1)

| Portafolio | Trades (t/m) | PF IS | PF OOS | Total R | MaxDD | R/DD | Golazos >=3R | % Ops con DON flat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `DON200_D1` solo | 285 (2.3/m) | 1.430 | 1.705 | +113.83R | 29.47R | 3.86 | 38 | — |
| `DON + MOM_D30_LONG_24h` | 863 (7.1/m) | 1.498 | 1.633 | +287.49R | 35.64R | 8.07 | 97 | **87.4%** |
| `DON + ORB_LON_LONG_MH24` | 936 (7.7/m) | 1.458 | 1.611 | +298.09R | 45.56R | 6.54 | 112 | **80.0%** |
| **`DON + MOM_24h + ORB_MH24`** | **1,514 (12.4/m)** | **1.488** | **1.601** | **+471.75R** | **50.42R** | **9.36** | **171** | — |
| **`DON + MOM_LNNY + ORB_MH24`** | **1,419 (11.6/m)** | **1.447** | **1.665** | **+448.33R** | **47.44R** | **9.45** | **166** | — |

---

## 6. Artefactos Reproducibles
- `research/gold_lab/audit_gold.py` — auditoría de datasets, operaciones cerradas, `decisiones.csv` y logs MT5.
- `research/gold_lab/audit_strategies.py` y `audit_gn.py` — auditoría de `.env`, `GOLD_NEXUS.mq5` y bloqueos/eventos.
- `research/gold_lab/lab_gold.py` + `stage1_gold.json` — grids IS/OOS completos de H0, H1, H2 y H3.
- `research/gold_lab/stage2_validate.py` + `stage2_validation.json` — estrés `1.5×` y `$0.55`, Monte Carlo vs azar, H4, baseline `AGIL` M15, sinergia de portafolio y validación 25 años.
