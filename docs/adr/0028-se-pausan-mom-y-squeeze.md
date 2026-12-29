# ADR-0028 · MOM en ETHUSD y GOLD y SQUEEZE se pausan; ORB pasa a EXPERIMENTAL

**Estado:** aceptada (29-dic-2026) · **Grado:** C — ninguna llega al B que exige `CONOCIMIENTO.md` para operar

## Contexto

Las cuatro figuraban como ACTIVA. Al descontar el swap y compararlas con entradas al azar, su ventaja no se distingue del ruido.

## Decisión

- MOM_H1 no abre en ETHUSD ni GOLD. Sigue en BTCUSD.
- SQUEEZE_H1 no abre en ninguno, aunque el `.env` tenga `SQUEEZE_H1=1`.
- ORB_LON_GOLD pasa de ACTIVA a EXPERIMENTAL y sigue operando con el mismo riesgo, 0,10 %.
- Las posiciones ya abiertas conservan su break-even, su trailing y su cierre por tiempo.

## Evidencia

Neto desde 2021 (`research/revision_20261229`): MOM GOLD t 1,21 y percentil 25; MOM ETHUSD t 0,56 y 88; SQUEEZE BTCUSD t 0,62 y
73; SQUEEZE ETHUSD t −0,71 y 56. MOM y SQUEEZE juntas dieron +3,4 % al año con 14,8 % de caída; DON sola, +4,8 % con 2,8 %.
ORB pierde en 2001-2016 (PF 0,82).

## Lo que cuesta

Menos operaciones y, según el histórico, algo menos de beneficio bruto: SQUEEZE BTCUSD sumó +36 R, MOM GOLD +46 R y MOM ETHUSD
+35 R en casi seis años. El estudio del 29-dic en `research/rentab_20261229` recomendaba mantener casi todas, sin descontar swap.
EXPERIMENTAL es hoy una etiqueta: la vigilancia automática no corta ORB.

## Cómo se revierte

Quitar el símbolo de `SIMBOLOS_PAUSADOS` en `estrategia_mom.py` o `estrategia_squeeze.py`; para ORB, el estado en `runner._ciclo`.
