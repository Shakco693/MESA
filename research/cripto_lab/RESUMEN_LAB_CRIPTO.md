# Laboratorio Cuantitativo Cripto (BTCUSD & ETHUSD) — 26 Dic 2026

## 1. Datos y Metodología (Sin Lookahead + Spreads Reales XM)
- **Datasets:** `data/btcusd_h1_multi.csv` y `data/ethusd_h1_multi.csv` (`2021-01-01` a `2026-12-06`, `49,140` velas H1 por activo, ~5.93 años), más verificación M15 en `data/btcusd_m15_largo.csv` (`2024-02-07` a `2026-12-06`, `98,925` velas M15).
- **Split estricto:** **IS 60%** (`2021-01-01` → `2024-09-08`) / **OOS 40%** (`2024-09-08` → `2026-12-06`).
- **Ejecución realista:** señal al cierre de vela `i`, entrada en `open[i+1]` pagando el spread real de XM de cada vela del CSV (con piso `$30` BTCUSD / `$2.00` ETHUSD; mediana CSV 2025–2026 `$50–$60` BTC y `$4.90` ETH, más conservador que el spread vivo actual `$30` / `$2.50`). En caso de choque intravela SL vs TP, gana SL (peor caso); BE y trailing se actualizan después de evaluar el SL de la vela.

## 2. Comparativa de las 4 Familias Evaluadas (Mejor Candidata por Familia)

| Familia | Activo | Trades (t/mes) | WR | PF IS | PF OOS | Total R | MaxDD | Golazos >=3R | % Sem+ | % Días+ | Estabilidad Grid (4/4 PF>1) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **C — `MOM_H1` (DON Rápido 30 H1)** | **BTCUSD** | **801 (11.8/m)** | **38.3%** | **1.210** | **1.184** | **+98.25R** | **25.50R** | **69** | **45.8%** | **39.7%** | **565 / 1,008 (56.1%)** |
| **C — `MOM_H1` (DON Rápido 30 H1)** | **ETHUSD** | **802 (11.8/m)** | **39.0%** | **1.236** | **1.200** | **+108.05R** | **43.21R** | **76** | **43.0%** | **40.9%** | **565 / 1,008 (56.1%)** |
| A — `SQUEEZE` H1 (BB/KC 1.4, brk10, EMA100) | BTCUSD | 624 (9.2/m) | 31.7% | 1.044 | 1.275 | +58.35R | 38.16R | 61 | 36.7% | — | 2 / 135 (1.5%) |
| A — `SQUEEZE` H1 (BB/KC 1.4, brk10, EMA100) | ETHUSD | 599 (8.8/m) | 31.1% | 1.009 | 1.085 | +15.81R | 64.48R | 51 | 34.8% | — | 2 / 135 (1.5%) |
| D — `PULLBACK_H1` (EMA20/100, ADX>=18) | BTCUSD | 1,038 (15.3/m) | 30.3% | 1.053 | 1.166 | +71.60R | 48.63R | 88 | 38.9% | — | 0 / 36 (falla ETH OOS) |
| D — `PULLBACK_H1` (EMA20/100, ADX>=18) | ETHUSD | 1,021 (15.0/m) | 29.3% | 1.005 | 0.871 | -35.80R | 98.67R | 84 | 37.0% | — | 0 / 36 (falla ETH OOS) |
| B — `SWEEP` H1 (Barrida 20v + rechazo) | BTCUSD | 367 (5.4/m) | 34.1% | 0.865 | 0.856 | -33.29R | 54.51R | 47 | 34.7% | — | 0 / 54 (descartada) |
| B — `SWEEP` H1 (Barrida 20v + rechazo) | ETHUSD | 335 (4.9/m) | 36.4% | 0.953 | 1.065 | -1.58R | 55.27R | 49 | 41.0% | — | 0 / 54 (descartada) |

*Verificación M15 en `BTCUSD` (2024–2026):* `SWEEP M15` (`PF OOS 0.72–0.75`, `-22R a -86R`) y `SQUEEZE M15` (`PF OOS 0.87–0.90`, `-96R a -122R`) pierden dinero tras spreads reales de XM. En cripto sobre XM, **H1** es el marco estructural correcto para absorber el spread y capturar swings limpios.

## 3. Validación Anti-Sobreajuste de la Ganadora (`MOM_H1`)
Parámetros exactos: `Donchian N=30 H1` (bidireccional), filtro `EMA100 H1` (compra `close > EMA100`, venta `close < EMA100`), anti-chase `<= 2.0 ATR H1`, `SL = 2.2 ATR H1`, `BE = +1.5R` (con colchón `+0.10R`), `Trailing = 6.0 ATR H1`, `TP seguridad = 12R`, `max_bars = 168 H1` (7 días), sin exigir H4 tendencial.

1. **Meseta de parámetros:** en el vecindario `N in [25, 30, 35]`, `SL in [2.0, 2.2]`, `Trail in [5.0, 6.0]`, **12 / 12 (100%)** son rentables simultáneamente en IS y OOS tanto en `BTCUSD` como en `ETHUSD`.
2. **Estrés de spread 1.5x (ultra-exigente):**
   - `BTCUSD 1.5x`: `PF_IS = 1.145`, `PF_OOS = 1.113`, `+65.00R`, `MaxDD = 26.97R`, `67 golazos >=3R`.
   - `ETHUSD 1.5x`: `PF_IS = 1.137`, `PF_OOS = 1.025`, `+43.36R`, `MaxDD = 50.02R`, `70 golazos >=3R`.
3. **Desglose Bidireccional:**
   - `BTCUSD`: Compras `PF_IS 1.202 / PF_OOS 1.220 (+60.25R)` y Ventas `PF_IS 1.074 / PF_OOS 1.168 (+29.53R)`.
   - `ETHUSD`: Compras `+38.55R` (dominan ciclo alcista) + Ventas `+38.94R` (dominan corrección 2025–2026) → juntas `+108.05R` con `PF_IS 1.236 / PF_OOS 1.200`.
4. **Aporte en Cartera (`DON + AGIL` vs `DON + AGIL + MOM_H1`):**
   - **`82.5%` de los trades en BTCUSD** y **`82.0%` en ETHUSD** se abren mientras `DON + AGIL` están sin posición.
   - **`37.7%` (BTC) y `40.5%` (ETH)** ocurren cuando **H4 está lateral** (donde `AGIL` se bloquea).
   - **BTCUSD cartera:** `Total R` sube `+122.86R → +221.10R (+80%)`, `PF OOS 1.139 → 1.159`, `R/DD 3.13 → 3.67`, Golazos `80 → 149`, frecuencia `12.0 → 23.8 trades/mes`.
   - **ETHUSD cartera:** `Total R` sube `+35.90R → +143.95R (+301%)`, `PF OOS 1.018 → 1.105`, `R/DD 0.74 → 1.77`, Golazos `75 → 151`, frecuencia `11.6 → 23.4 trades/mes`.
5. **Hallazgo clave de ejecución:** NO aplicar el filtro `spread/ATR <= 0.15` a `MOM_H1`, porque en cripto corta justamente las rupturas desde compresión de baja volatilidad (las que producen los mejores golazos). Usar únicamente el piso natural `SL >= 4x spread`.
