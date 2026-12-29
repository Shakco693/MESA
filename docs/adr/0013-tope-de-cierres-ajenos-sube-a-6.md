# ADR-0013 · El tope de cierres ajenos sube de 2 a 6

**Estado:** aceptada (9-dic-2026) · **Grado:** C (observación del día, sin remedición)

Ajusta — no revierte — [ADR-0009](0009-parar-si-otro-cierra-nuestras-posiciones.md), que sigue vigente
en todo lo demás.

## Contexto

El 9-dic a las 20:00 la Mesa dejó de abrir y siguió avisando por Telegram. La auditoría dio el motivo
exacto, el mismo en **7 de las 38 señales distintas del día**:

```
otro sistema ha cerrado 4 posiciones nuestras hoy (máx 2): abrir más solo alimenta la fuga
```

Los cuatro cierres fueron reales: US100Cash +97,12 · US100Cash +50,14 · GOLD +50,54 · GOLD +50,18.

Pero el log del terminal MT5 (`MQL5/Logs/20261209.log`) enseña algo que el contador no sabe:

```
04:41:36  [BCP v2] Iniciado Monto=10.00 Acumulado=2869.30 Cierres=77
04:41:40  [BCP] Nuevo monto objetivo: 30.00 → 20.00 → 80.00
18:18:01  [BCP] Nuevo monto objetivo: 50.00
19:15:05  [BCP] CIERRE OK 643302650 GOLD @ 3789.15
19:38:16  [BCP v2] Detenido Acumulado=3019.75 Cierres=80
```

`CLOSED.ex5` **se detuvo a las 19:38** y no ha vuelto a escribir una línea. La Mesa estuvo bloqueada
cuatro horas por el rastro de un EA que ya no corría, y el contador solo se reinicia a medianoche.

El usuario también le subió el techo de 10 a 50 USD durante el día. A 0,25 % de riesgo (1 R ≈ 205 USD)
un techo de 50 corta en +0,24 R, no en +0,12 R. Sigue siendo un techo, pero no el mismo.

## Decisión

`MAX_CIERRES_AJENOS=6` en el `.env`. La guarda no se quita: se le da margen para no bloquear el resto
del día por un episodio ya terminado. El valor por omisión del código **sigue siendo 2**: quien arranque
sin `.env` conserva la defensa de ADR-0009 intacta.

## Evidencia

Ninguna sobre el 6. Es un margen elegido, no un número medido — por eso el grado es **C** y no B.

Lo único verificable es el hecho que motiva el cambio, y se remide así:

```bash
python -c "import datetime as dt; from mesa.config import load_settings; from mesa.mt5_client import MT5; \
s=load_settings(); m=MT5(s); m.conectar(); print(m.cierres_ajenos_hoy(dt.date.today()))"
```

Y el estado del EA, en `%APPDATA%/MetaQuotes/Terminal/<id>/MQL5/Logs/<fecha>.log`, buscando `BCP`.
Si aparece `Iniciado` sin un `Detenido` posterior, **el EA está activo y este ADR no aplica**: en ese
caso lo correcto es quitarlo del gráfico, no subir el tope.

## Lo que cuesta

Con el tope en 6, si `CLOSED.ex5` vuelve a enchufarse, la Mesa aguanta **seis** posiciones recortadas
antes de pararse, no dos. Al 0,25 % eso son hasta seis ganadoras cortadas en +0,24 R mientras las
perdedoras siguen costando 1 R entera.

La aritmética de ADR-0009 no ha cambiado: con un techo activo, DON pasa de PF 1,76 a 0,04. Triplicar el
tope triplica la exposición a esa fuga. Se acepta porque el EA está detenido y porque es cuenta demo.

## Lo que NO se puede hacer

Seguir sin saber si el EA está activo. La guarda cuenta cierres pasados; no puede preguntarle al
terminal si `CLOSED.ex5` sigue adjunto a un gráfico. Mientras eso siga así, cualquier tope es un
compromiso entre bloquear de más y sangrar de más.

**El arreglo de verdad no es este ADR**: es que `CLOSED.ex5` no esté adjunto a ningún gráfico mientras
la Mesa opere en esta cuenta. Esto solo compra tiempo.

## Cómo se revierte

Borrar `MAX_CIERRES_AJENOS` del `.env` (vuelve al 2 por omisión del código), o ponerlo a 0 para quitar
la guarda del todo — con el coste que mide [ADR-0009](0009-parar-si-otro-cierra-nuestras-posiciones.md).
