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

## Lo esencial

- **Opera DON** (ruptura Donchian + régimen EMA200, solo compras, trailing ATR) en los cuatro
  instrumentos, y **DIA** (tendencia en velas diarias) en BTCUSD y ETHUSD, las dos al **0,10 %** por
  operación. DON es ACTIVA; DIA nació EXPERIMENTAL el 14-dic. Ninguna de las dos ha abierto todavía.
- Las otras dos familias se apagaron el 12-dic después de medirlas: el consenso con PF 0,56 y
  t −18,68 sobre 5.723 operaciones ([ADR-0017](docs/adr/0017-consenso-apagado.md)) y PA con PF 0,67 y
  t −12,53, que además entra tarde por construcción ([ADR-0018](docs/adr/0018-pa-apagada-por-entrada-tardia.md)).
- Canal **150** en US100Cash y ETHUSD, **200** en GOLD y BTCUSD.
- **Nada se despliega por debajo del grado B.** Nada se afloja sin remedir contra el azar.
- La cuenta la comparten otros sistemas. El magic de la Mesa es **7700000** y solo ese.

## Expectativa

~97 operaciones al año entre los cuatro instrumentos, una cada 3,8 días. **Días sin abrir son
normales**: DON solo compra en régimen alcista y el 11 % del tiempo los cuatro están bajistas.

Que una familia abra muchas operaciones no la hace útil: PA era la más activa y la que más perdía.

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
