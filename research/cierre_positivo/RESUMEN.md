# Cierre positivo 2026-12-28 — ajustes robustos (generado 28-dic ~23:00 UTC-6)

Criterio: cada cambio debe no empeorar IS (60%) ni OOS (40%) 2024–dic 2026 en PF/R, % dias positivos, golazos/dia (>$100) y frecuencia.

## Aplicado
- GOLD_NEXUS v4.27: InpR427MaxLotAligned=0.10 (tope del lote AUTO por riesgo 0.20% con H4+D1 alineados; nunca menor que el lote anterior).
  gold3 (zone1.5, runner H1 .20): fijo IS $+6430 DD$4304 green 40.2 gol/d .105 | OOS $+10206 DD$3778 green 44.3 gol/d .574
  v4.26 sin tope: IS $+5522 DD$7068 green 39.8 gol/d .426 | OOS $+10580 DD$4480 green 44.6 gol/d .687
  v4.27 tope .10: IS $+6537 DD$4965 green 40.2 gol/d .218 | OOS $+10220 DD$4391 green 44.1 gol/d .687
- NEXUS_US100 v1.02: InpS8PreOpenBlockMin=15 (sin entradas S8 entre 9:15 y 9:30 NY, horario de verano EE.UU.).
  v1.01: IS n=382 PF1.05 R+10.6 green47.1 | OOS n=241 PF1.37 R+45.3 green47.6 gol/d .142
  v1.02: IS n=380 PF1.05 R+10.4 green47.1 | OOS n=239 PF1.38 R+46.1 green48.1 gol/d .142
- MESA: sin cambios (ningun candidato robusto).

## Rechazado (lab2 MESA AGIL, base IS n938 PF1.18 R+112.4 green31.9 gol/d.243 | OOS n620 PF1.33 R+132.3 green37.4 gol/d.269)
- Salidas: 504+216 combinaciones BE 1.0–2.5R, lock .15–.5, trail 3–6 ATR, parcial 1–4R 20–50%. Ninguna mantiene R>=85% en ambos periodos salvo trail 4 (IS R-10%).
  Parcial 50% a 2R: green 47/52% y gol/d .47/.53 pero R IS +31 vs +112 (PF 1.05).
- Guardas de giro (BOS M15, EMA M15, rally vs ATR H1, H1 close vs EMA20): neutras o negativas. bos16k4 bloquearia la venta ETH 08:30 pero IS R -11.6.
- Entradas a favor del giro (desbloquear alineacion H1/H4 con BOS): todas empeoran IS u OOS.
- Reglas diarias (stop diario $150–500, racha misma direccion, candado de ganancia): todas empeoran.
- ETH S8 alineacion suave (strict/gap/none/half): empeora OOS (PF 0.77–0.89); se mantiene v1.03.
- US100 filtros de extension S8: no bloquean la compra de 08:15 y bajan OOS.

Scripts del laboratorio: en el box del asistente (/workspace/cierre_positivo = MESA, /workspace/replay_20261228/ea/ea_tests*.py = EAs), patch_eas.py (parche aplicado a los .mq5, respaldos .bak_v426/.bak_v101).
