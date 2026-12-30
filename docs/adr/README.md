# Registro de decisiones (ADR)

Cada decisión que cambia cómo opera la Mesa deja aquí un documento. No es burocracia: es lo que evita
volver a discutir lo ya medido y, sobre todo, lo que deja escrito **qué costó** cada decisión.

## Formato

Cada ADR lleva seis apartados y ninguno es opcional:

1. **Estado** — propuesta · aceptada · revertida · sustituida por ADR-NNNN
2. **Contexto** — qué se observó y qué pregunta había que responder
3. **Decisión** — qué se hizo, en una frase
4. **Evidencia** — los números, con su [grado de conocimiento](../CONOCIMIENTO.md)
5. **Lo que cuesta** — qué se pierde al decidir esto. Si no hay coste, probablemente falta medir
6. **Cómo se revierte** — el cambio concreto que deshace la decisión

## Reglas

- Un ADR se escribe **cuando se toma la decisión**, no después.
- Si una decisión se revierte, el ADR **no se borra**: se marca `revertida` y se enlaza el que la sustituye.
- Si un ADR cita un número, ese número tiene que poder remedirse con un script del repositorio.

## Índice

| # | Decisión | Estado | Grado |
|---|---|---|---|
| [0001](0001-don-pasa-a-activa.md) | DON pasa a ACTIVA | aceptada | A |
| [0002](0002-universo-cerrado.md) | El universo se cierra en cuatro instrumentos | aceptada | A |
| [0003](0003-distancia-minima-del-sl.md) | Distancia mínima del SL en spreads | aceptada | A |
| [0004](0004-canal-por-instrumento.md) | Canal Donchian por instrumento | aceptada | B |
| [0005](0005-no-se-protege-la-ganancia.md) | No se protege la ganancia | aceptada | A |
| [0006](0006-pa-apagada.md) | PA se apaga | sustituida por 0011 | A |
| [0007](0007-no-se-tocan-los-umbrales.md) | No se bajan los umbrales del consenso | aceptada | A |
| [0008](0008-no-se-trocea-por-sesion.md) | No se trocea por sesión | aceptada | A |
| [0009](0009-parar-si-otro-cierra-nuestras-posiciones.md) | Parar si otro cierra nuestras posiciones | aceptada, ajustada por 0013 | A |
| [0010](0010-frecuencia-diaria-no-alcanzable.md) | La frecuencia diaria no es alcanzable | aceptada | D |
| [0011](0011-pa-reactivada-sin-ep.md) | PA vuelve a operar, sin el patrón EP | aceptada | D |
| [0012](0012-suelo-del-consenso-bajado.md) | El suelo del consenso baja a 35/15 | aceptada | D |
| [0013](0013-tope-de-cierres-ajenos-sube-a-6.md) | El tope de cierres ajenos sube a 6 | aceptada | C |
| [0014](0014-gestor-del-consenso.md) | El consenso gana gestor: break-even a 1,5 R | aceptada | D |
| [0015](0015-geometria-del-consenso.md) | Geometría del consenso: SL 2,5 ATR y TP 4,5 ATR | aceptada | B |
| [0016](0016-no-se-corta-por-tiempo.md) | No se corta por tiempo | aceptada | A |
| [0017](0017-consenso-apagado.md) | El consenso se apaga | aceptada | A |
| [0018](0018-pa-apagada-por-entrada-tardia.md) | PA se apaga: la entrada llega tarde por construcción | aceptada | A |
| [0019](0019-don-opera-con-filtros-que-no-se-midieron.md) | DON opera con tres filtros que nunca se midieron | aceptada | A / S |
| [0020](0020-la-gestion-no-depende-del-comentario-del-broker.md) | La gestión y las alarmas, sobre datos nuestros y cubriendo lo que opera | aceptada | A |
| [0021](0021-don-sin-veto-de-noticias.md) | DON deja de pasar por el veto de noticias | aceptada | S |
| [0022](0022-motor-de-simulacion-en-rust.md) | El simulador de Monte Carlo se reescribe en Rust | aceptada | A |
| [0023](0023-el-veto-de-tendencia-no-era-el-que-se-midio.md) | El veto de tendencia que se midió no es el que corre; se retira de DON | aceptada | A / B |
| [0024](0024-la-politica-de-vetos-se-pasa-no-se-asume.md) | La política de vetos se pasa, no se asume | aceptada | A |
| [0025](0025-orb-en-hora-de-servidor.md) | ORB de oro opera en la hora en que se validó | propuesta | B |
| [0026](0026-don-sin-filtro-de-spread.md) | El filtro spread/ATR de DON se apaga antes de que alguien lo active | propuesta | B |
| [0027](0027-el-jefe-llm-no-veta-a-las-exentas.md) | El LLM no veta a las familias exentas y sus alertas necesitan prueba | propuesta | S |
| [0028](0028-se-pausan-mom-y-squeeze.md) | MOM en ETHUSD y GOLD y SQUEEZE se pausan; ORB pasa a EXPERIMENTAL | aceptada | C |
| [0029](0029-agil-riesgo-minimo-y-pausa-en-ethereum.md) | AGIL baja al riesgo mínimo y se pausa en ETHUSD | aceptada | C |
| [0030](0030-agil-se-pausa-en-eurusd.md) | AGIL se pausa en EURUSD | aceptada | A |
| [0031](0031-recorte-por-volatilidad.md) | DON, MOM y ORB arriesgan menos con el activo agitado | propuesta | B |
| [0032](0032-mercado-actual.md) | Mercado actual: dos estrategias por activo y LH apagada | propuesta | B |
