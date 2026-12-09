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
| saber por qué algo está como está | [docs/adr/](docs/adr/) |

## Lo esencial

- **Solo opera DON** (ruptura Donchian + régimen EMA200, solo compras, trailing ATR), al **0,10 %** por
  operación. PA apagada, consenso cortado.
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
```

## Cómo crece esta documentación

Cada decisión nueva → un [ADR](docs/adr/) con sus seis apartados, **incluido «lo que cuesta»**.
Cada error nuevo → una entrada en [PUNTOS-EN-COMUN](docs/PUNTOS-EN-COMUN.md) con su contador.
Cada medición nueva → actualizar el grado en [CONOCIMIENTO](docs/CONOCIMIENTO.md).

Las skills se alimentan de ahí: no se escriben a mano, se destilan de lo que ya pasó.
