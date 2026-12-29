import json,os,pickle,pandas as pd
H=os.path.dirname(os.path.abspath(__file__))
r=json.load(open(os.path.join(H,'resultados.json')))
names={
'a_base':'(a) Base',
'b_mesa_max2':'(b) MESA máx 2',
'c_mesa_max3':'(c) MESA máx 3',
'd2_mesa_ea_max2':'(d) MESA+EA máx 2',
'd3_mesa_ea_max3':'(d) MESA+EA máx 3',
'd4_mesa_ea_max4':'(d) MESA+EA máx 4',
'e_cripto_max1':'(e) Cripto MESA máx 1',
'e2_cripto_max1_mesa_ea':'(e2) Cripto MESA+EA máx 1 (extra)'}
def table(sc,scope):
 out=['| Variante | Periodo | Trades | Neto $ | Neto R | PF | PF $ | Max DD $ | Días + % | Golazos/día | Peor día $ |',
 '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
 for n,v in r[sc].items():
  for per in ['IS','OOS']:
   x=v[per][scope]
   out.append(f"| {names[n]} | {per} | {x['n']} | {x['usd']:+,.0f} | {x['R']:+.1f} | {x['pf']:.3f} | {x['pf_usd']:.3f} | {x['dd']:,} | {x['green']:.1f} | {x['golpd']:.3f} ({x['gol']}) | {x['worst']:,} |")
 return '\n'.join(out)
L=[]
NL=chr(10)
L.append("""# Límite de exposición simultánea en la misma dirección — MESA (29-dic-2026)

Solo investigación. Sin cambios en producción y sin conexión a MT5.

**Veredicto: RECHAZAR todas las variantes.** Ninguna mejora de forma robusta en IS y OOS sin reducir golazos.

## Método
- Mismo motor, datos y corte de `research/rentab_20261229/` (ad6093c): `/workspace/cierre_positivo/lab2.py` + `/workspace/mesa_blocks/port.py`.
  La base reproduce exactamente IS n=938, PF 1.175, +112.4R, +$18,433 y OOS n=620, PF 1.331, +132.3R, +$15,039.
- Corte IS/OOS por símbolo: GOLD y US100Cash 7-oct-2025; BTCUSD y ETHUSD 19-oct-2025. Datos hasta 10-dic-2026.
  (Las investigaciones 945a691 y 1892d64 usaron 26-may-2025; aquí se mantiene el corte de la base de referencia.)
- Simulación cronológica entre símbolos: una señal bloqueada se descarta (sin entradas tardías) y libera el símbolo para señales posteriores,
  conservando pausas por pérdidas, topes diarios y anti-cobertura del motor.
- Compras y ventas se cuentan por separado. En empates de hora: BTCUSD, ETHUSD, GOLD, US100Cash.
- Todas las variantes limitan solo nuevas entradas de MESA; no cierran posiciones ni cambian a los EA.
- (d): si MESA + EA ya tienen el máximo de posiciones abiertas en esa dirección, MESA no abre otra.
- (e2) es una variante extra que cuenta también EA dentro del grupo cripto.
- EA reconstruidos con `/workspace/aprender_ganadoras/ea_trades.pkl` (todos los motores simulados de GOLD, BTC, ETH y US100;
  USD con el tamaño propio de cada EA, guardado en esa investigación). Se tratan como fijos. Si un EA abre en la misma vela, se considera anterior a MESA.
- PF = sobre R, como en la investigación anterior; PF $ = sobre dólares. Días en UTC-6; % días positivos sobre días con cierres.
  Golazo = operación > +$100; golazos/día sobre días calendario (626 IS, 417 OOS). Drawdown sobre resultados cerrados.
""")
for sc,title in [('primary','Principal: base original'),('live_existing_ea_rules','Secundario: aplicando también las reglas actuales de MESA frente a EA')]:
 L.append('## '+title+NL)
 if sc!='primary':
  L.append("MESA no abre si un EA ya tiene una posición en el mismo símbolo (anti-cobertura y BLOQUEADO_APILAMIENTO_SIMBOLO). Los EA siguen siendo fijos."+NL)
 L.append('### MESA sola'+NL+NL+table(sc,'mesa')+NL)
 L.append('### Combinado MESA + EA'+NL+NL+table(sc,'combined')+NL)

L.append("""## Sensibilidad (cambio del neto de MESA en $ frente a la base de cada escenario, IS / OOS)
- reverse_order: orden inverso de símbolos en empates.
- sensitivity_gold429: GOLD_NEXUS v4.29 de `gold_protection_20261229` (usado en 945a691) y ETH S6 apagado.
- sensitivity_no_us100_ea: anterior, sin EA de US100 (en vivo no ha abierto operaciones automáticas).
- live_*: igual, aplicando las reglas actuales de MESA frente a EA.
""")
scs=['primary','reverse_order','sensitivity_gold429','sensitivity_no_us100_ea','live_existing_ea_rules','live_gold429','live_no_us100_ea','live_reverse_order']
L.append('| Variante | '+' | '.join(scs)+' |')
L.append('|---|'+'---|'*len(scs))
for n in list(names)[1:]:
 cells=[]
 for sc in scs:
  d=[r[sc][n][per]['mesa']['usd']-r[sc]['a_base'][per]['mesa']['usd'] for per in ['IS','OOS']]
  cells.append(f"{d[0]:+,.0f} / {d[1]:+,.0f}")
 L.append('| '+names[n]+' | '+' | '.join(cells)+' |')

L.append("""
## Conclusión
- (b) máx 2: casi el mismo neto en la prueba principal, más drawdown y 13–16% menos golazos.
  En el escenario secundario con reglas actuales mejora IS y OOS, pero ese efecto desaparece en OOS al usar GOLD_NEXUS v4.29.
- (c) máx 3: mejora algo en IS y empeora en OOS.
- (d): reduce mucho la cantidad de operaciones y de golazos.
- (e): reduce el drawdown, pero baja el neto de OOS y pierde alrededor de 20–23% de los golazos.
- En producción, `MAX_POSICIONES_POR_GRUPO` tiene valor predeterminado 2, lo que permite BTC y ETH a la vez.

## Límites
Solo módulo AGIL de MESA, igual que la base de referencia. Los EA son reconstrucciones y no reaccionan a MESA.
Drawdown sin pérdida flotante. No se implementa ninguna regla en `mesa/risk.py`.

Reproducir en el box: `python3 -B research/exposicion_direccion_20261229/backtest.py && python3 -B research/exposicion_direccion_20261229/report.py`.
""")
open(os.path.join(H,'RESUMEN.md'),'w').write('\n'.join(L))

