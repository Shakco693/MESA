---
name: trampas-conocidas
description: Errores que ya se han cometido en la Mesa de Trading y cómo detectarlos. Consúltalo antes de dar por bueno cualquier número, al escribir pruebas de ramas críticas, y siempre que cruces datos de MT5 con los registros del proyecto.
---

# Trampas conocidas

Ocho patrones, cada uno ya cometido. El detalle y las fuentes están en
[PUNTOS-EN-COMUN](../../../docs/PUNTOS-EN-COMUN.md).

## La pregunta que las evita todas

> **«¿Comparado con qué?»**

Las ocho son la misma equivocación: dar por bueno un número sin preguntarse contra qué se compara.

## Las ocho

| # | Trampa | Señal de alarma | Antídoto |
|---|---|---|---|
| 1 | Batir al azar ≠ ganar dinero | percentil alto con R medio negativo | exigir percentil **y** R>0 **y** t≥2 |
| 2 | Los agregados tapan instrumentos | una media de cartera justificando algo por instrumento | desglosar siempre |
| 3 | Los valores heredados mienten | un número sin fecha de medición | remedir, no leer |
| 4 | Zonas horarias de MT5 (**+2 h**) | horas que no cuadran por 2-3 h | restar el huso de servidor; `decisiones.csv` tiene el UTC bueno |
| 5 | Pruebas que replican en vez de ejecutar | la prueba en verde y el servicio caído | llamar al código real o comprobar su fuente |
| 6 | Más acierto ≠ más ganancia | «sube el acierto del 28 % al 45 %» | mirar el total en R |
| 7 | Aflojar un filtro cuesta dinero | «con esto abriríamos más» | remedir contra el azar antes de aflojar |
| 8 | Prueba que pasa sola y falla en suite | verde aislada, roja en conjunto | estado compartido: `conftest.py` aísla `os.environ` |

## Las dos que más caro han salido

**Zonas horarias (3 veces).** `mt.velas()` y `fromtimestamp(deal.time)` devuelven hora de **servidor**
(Europe/Athens, +2/+3). Una vez dejó la ventana de F2 abierta 3-4 h en vez de 1. Otra me hizo concluir
que una estrategia apagada seguía operando, cuando la operación era anterior. Otra me hizo anunciar un
desfase en el CSV que **no existía**.

> Comprobación rápida: `mt5.symbol_info_tick(sym).time` vía `fromtimestamp` frente a `datetime.now()`.
> La diferencia es el huso del servidor.

**Aflojar filtros (4 veces).** Persecución 2,5→3,0: −118,48 USD reales. Trailing ancho: parecía +20 %
y era deriva. Umbrales del consenso: empeoran de forma monótona. Canal 150: tumbó dos instrumentos bajo
el listón.

## Antes de dar un número por bueno

1. ¿Tiene fecha de medición o es heredado?
2. ¿Es un agregado que tapa un desglose?
3. ¿Contra qué referencia se compara?
4. Si viene de MT5, ¿en qué huso está?
5. Si lo respalda una prueba, ¿esa prueba **ejecuta** el código?
