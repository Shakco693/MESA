# ADR-0030 · AGIL se pausa en EURUSD

**Estado:** aceptada (29-dic-2026) · **Grado:** A — 5.303 operaciones, pierde los cuatro años y con cualquier orden de ejecución

## Contexto

La revisión de AGIL (ADR-0029) midió cuatro activos. Al arrancar la Mesa con precios reales se vio que AGIL también busca entradas en
EURUSD, que viene en la lista por defecto y no se había medido. Ahí usa otra salida: parcial a 1,4R, objetivo 4,5R y cierre a las 2 h.

## Decisión

AGIL no abre en EURUSD. Se aplica la regla ya fijada en el ADR-0029: pausar con 300 o más operaciones y ganancia neta ≤ 0. Las posiciones
abiertas se siguen gestionando.

## Evidencia

M15 de XM, mar-2023 a dic-2026, señales de producción (`research/revision_20261229/agil_eurusd.py`):

| Supuesto dentro de la vela | n | PF | R medio | R total | t |
|---|---:|---:|---:|---:|---:|
| Stop antes que avance | 5.303 | 0,58 | −0,208 | −1.105 | −15,8 |
| Avance antes que stop | 5.303 | 0,59 | −0,204 | −1.083 | −15,5 |
| Avance antes que stop, sin spread | 5.303 | 0,92 | −0,031 | −165 | −2,4 |

El spread cuesta 0,2R en una operación típica, porque el stop suele ser el mínimo de 5 spreads. La simulación no aplica los frenos diarios
de la Mesa, que en vivo reducen el número de operaciones, no su signo.

**Con el histórico M15 de XM (4 años) se repitieron los activos que en el ADR-0029 tenían 17 meses:**

| Activo | Desde | n | PF | R total | t | Percentil azar |
|---|---|---:|---:|---:|---:|---:|
| GOLD | oct-2022 | 446 | 1,49 | +144 | 2,56 | 99,3 |
| US100Cash | sep-2022 | 350 | 1,22 | +52 | 1,08 | 96,0 |

GOLD ya cumple el criterio del ADR-0029 para volver al riesgo normal. **No se sube aquí**: entrar al azar a favor de la tendencia ya ganaba
+0,224R de los +0,324R, y las ventas no aportan (t 0,55). Buena parte es la subida del oro. Lo decide el dueño.

## Lo que cuesta

Nada medible: no hay ningún año en que AGIL ganara en EURUSD.

## Cómo se revierte

Quitar `EURUSD` de `AGIL_SIMBOLOS_DESACTIVADOS` en `runner.py`.
