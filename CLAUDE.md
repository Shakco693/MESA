# Mesa de Trading — guía del proyecto

Mesa algorítmica sobre MT5 (cuenta **demo** 345557367, XMGlobal-MT5). Seis agentes analizan, varias
familias de estrategia proponen y una capa de riesgo decide. Todo en español.

## Antes de tocar nada

| Si vas a… | Lee |
|---|---|
| proponer una estrategia, un parámetro o aflojar un filtro | [protocolo-de-medicion](.claude/skills/protocolo-de-medicion/SKILL.md) |
| dar por bueno un número | [trampas-conocidas](.claude/skills/trampas-conocidas/SKILL.md) |
| comprobar el estado o investigar por qué no abre | [auditoria-de-la-mesa](.claude/skills/auditoria-de-la-mesa/SKILL.md) |
| entender qué se sabe y con cuánta seguridad | [docs/CONOCIMIENTO.md](docs/CONOCIMIENTO.md) |
| saber por qué DON lleva días sin abrir | [ADR-0019](docs/adr/0019-don-opera-con-filtros-que-no-se-midieron.md) |
| saber por qué algo está como está | [docs/adr/](docs/adr/) |

## Lo esencial (29-dic-2026)

Todo al **0,10 %** por operación. Medido en el mercado actual, 2024-2026 ([informe](research/mercado_actual_20261229/RESUMEN.md)):

| Abren | Dónde |
|---|---|
| DON, ruptura H1, solo compras (canal 200 en GOLD y BTCUSD, 150 en US100Cash y ETHUSD) | los cuatro |
| DIA, tendencia diaria, dos lados (canal 10) | BTCUSD, ETHUSD |
| AGIL, M15 con filtro H1 (y SWEEP en oro) | BTCUSD, GOLD, US100Cash |
| MOM_H1 | BTCUSD |
| ORB de Londres, hora de servidor | GOLD |
| F2, régimen diario | BTCUSD |

- **Apagadas:** consenso (ADR-0017), PA (0018), MOM en GOLD y ETHUSD y SQUEEZE (0028), AGIL en ETHUSD y EURUSD (0029, 0030), LH (0032).
- Caben **dos estrategias distintas** por activo, en la misma dirección y solo en demo ([ADR-0032](docs/adr/0032-mercado-actual.md)).
- **Nada se despliega por debajo del grado B.** Nada se afloja sin remedir contra el azar.
- La cuenta la comparten otros sistemas. El magic de la Mesa es **7700000** y solo ese.
- El H1 de XM trae velas **diarias** antes de 2013-2017: usar `banco.desde_h1` en cualquier estudio largo.

## Expectativa

Unas 675 operaciones al año y **una de cada tres gana**: la ganadora media vale 2,8 R y la perdedora 1. El 10 % mejor aporta toda la
ganancia, así que rachas largas de pérdidas son normales. Subir el acierto acercando el objetivo **hace perder dinero**: está medido.

## Comandos

```bash
python -m mesa servicio          # arrancar
python scripts/auditoria.py      # auditoría completa
python -m pytest tests -q        # pruebas
cd oficina3d && npm run build    # recompilar la sala 3D (/oficina/) tras tocar su src/
python scripts/compilar_motor.py # recompilar el motor de Rust (motor/) tras tocar su src/
python scripts/ensayo_don.py     # ¿abriría una señal DON hoy? Recorre la cadena sin abrir nada
python scripts/vigilante_don.py  # avisa (y a Telegram) si la Mesa abre o si hay ruptura sin orden
```

Los tres vigilantes miran cosas distintas y no se sustituyen: `guardian.py` que el proceso **viva**,
`mesa/vigilancia.py` que la estrategia **gane** (reglas de corte), y `vigilante_don.py` que una
ruptura **salga como orden**. El tercero nació el 17-dic, el día que dos señales murieron por un veto
y nadie se enteró hasta horas después.

El [motor de Rust](motor/README.md) solo acelera el Monte Carlo de `research/` y el bloque 8 de la
auditoría; **la Mesa en vivo no lo usa**. Si no está compilado, `base.py` se cae al motor de Python y
todo da lo mismo, más despacio. La referencia es y sigue siendo `base.operaciones_py`
([ADR-0022](docs/adr/0022-motor-de-simulacion-en-rust.md)).

El panel está en <http://127.0.0.1:8777>: la vista principal, `/centro` para el detalle y `/oficina/`
para la [sala 3D de los agentes](oficina3d/README.md), que se sirve ya compilada desde
`mesa/static/oficina/` (versionada: la Mesa no necesita Node para arrancar).

## Cómo crece esta documentación

Cada decisión nueva → un [ADR](docs/adr/) con sus seis apartados, **incluido «lo que cuesta»**.
Cada error nuevo → una entrada en [PUNTOS-EN-COMUN](docs/PUNTOS-EN-COMUN.md) con su contador.
Cada medición nueva → actualizar el grado en [CONOCIMIENTO](docs/CONOCIMIENTO.md).

Las skills se alimentan de ahí: no se escriben a mano, se destilan de lo que ya pasó.
