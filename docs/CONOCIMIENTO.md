# Grado de conocimiento

Todo lo que este proyecto afirma lleva un grado. Sirve para una cosa: **saber cuánto apostar por una
idea sin volver a discutirla**. Un grado no es una opinión sobre la idea, es una medida de lo que se ha
hecho para comprobarla.

## La escala

| Grado | Nombre | Qué hace falta para ganarlo |
|---|---|---|
| **A** | Confirmado | ≥10 años de datos · walk-forward positivo en todos los bloques · percentil ≥95 contra 400 carteras al azar · t ≥ 3 · replicado en ≥2 instrumentos sin reajustar |
| **B** | Probable | t ≥ 2 y percentil ≥90, pero le falta una pata: una sola época, un solo instrumento, o percentil entre 90 y 95 |
| **C** | Indicio | n < 100, o sin prueba contra el azar, o medido a posteriori sobre una muestra elegida después de mirar los datos |
| **D** | Refutado | Medido y negativo. Se documenta para no volver a probarlo |
| **S** | Sin medir | Se cree, no se ha comprobado. No se despliega nada en S |

**Regla dura:** nada opera por debajo de **B**. Y todo lo que opere en B lleva su carencia escrita.

## Por qué el percentil contra el azar está en la escala

Porque es lo único que separa una ventaja de la deriva del mercado. Una estrategia que solo compra, en
un activo que sube, gana dinero sin tener ninguna habilidad. La prueba es: 400 carteras que entran en
velas **al azar** dentro del mismo régimen y con la misma gestión. Si la estrategia no las bate, lo que
mide no es su criterio de entrada: es estar largo.

Con Donchian 50 y sin filtro de régimen, el Oro salía en el **percentil 48** — indistinguible del azar.
Con 200, en el 92-100 según el instrumento. El mismo código, distinto parámetro.

## Lo que sabemos hoy (15-dic-2026)

| Afirmación | Grado | Evidencia |
|---|---|---|
| La ruptura Donchian con filtro de régimen, solo compras y trailing ATR tiene ventaja | **A** | 1.525 ops · 24 años · walk-forward 6/6 épocas · t +5,98 en cartera · [ADR-0001](adr/0001-don-pasa-a-activa.md) |
| ETHUSD y US100Cash mantienen esa ventaja con canal 150 | **A** | percentil 98-99 remedido · [ADR-0004](adr/0004-canal-por-instrumento.md) |
| BTCUSD la mantiene con canal 200 | **B** | percentil 95,8 (al filo) · [ADR-0004](adr/0004-canal-por-instrumento.md) |
| El régimen diario sirve en todos los instrumentos | **D** | con el MISMO parámetro de 200 días: Oro mejora (5,81→6,62 de R por caída), Nasdaq queda igual, **Bitcoin empeora un 22 %** (7,04→5,51) y Ethereum también. No hay un plazo bueno para los cuatro · [BITCOIN](../research/familias/BITCOIN.md) |
| Un stop inicial más ancho mejora Bitcoin | **D** | parece +70 % de R por caída con SL 2,5 ATR, y contra entradas al azar **con el mismo stop** la ventaja neta BAJA de +0,379 a +0,236 R y el percentil cae a 92,8 %. Era deriva de mercado |
| Piramidar sobre la ganadora mejora un seguidor de tendencia | **D** | la caída pasa de 35,8 a 98,4 R y el total se vuelve negativo: la unidad añadida entra más cara y comparte stop, así que pierden las dos |
| Salir por ruptura de canal en vez de por trailing | **C** | sube la ventaja neta de +0,379 a +0,620 R y replica en BTCUSD y ETHUSD, pero su percentil es 95,2 % (en el ruido del listón) y **empeora Oro y Nasdaq**. 2 de 4 no es réplica |
| El régimen de Oro se mide en DÍAS, no en horas | **B** | la EMA200 sobre H1 son 8 días de mercado; medido en días el percentil contra el azar sube de 93,0 % a **96,2 %** —cruza el listón por primera vez— y la caída baja de 36,4 a 27,1 R. Replica en XAUEUR (t +3,06) y PALL (+2,54) · [ORO](../research/familias/ORO.md) |
| El momento de 6/9/12 meses funciona en Oro | **D** | t +0,95 el mejor; con 12 meses pierde (−0,21) |
| El filtro de eficiencia de Kaufman arregla las falsas rupturas de Oro | **D** | t +1,40 el mejor de cuatro variantes |
| El retroceso en tendencia sirve para Oro | **D** | t +3,08 en Oro y **no replica**: XAUEUR +0,48, Platino −1,57. Ajustado al instrumento |
| **GOLD** la mantiene | **B** | t +2,89 y PF 1,70 sobre 403 ops, pero percentil **91,9** — no llega a 95 en ningún canal · [ADR-0004](adr/0004-canal-por-instrumento.md) |
| La diversificación entre los cuatro reduce la caída | **A** | 108,8 R de caídas sueltas → 39,7 R juntas · [ADR-0001](adr/0001-don-pasa-a-activa.md) |
| Un SL a menos de 4 spreads se lo come el deslizamiento | **A** | medido en las salidas reales + 3 hipótesis de coste · [ADR-0003](adr/0003-distancia-minima-del-sl.md) |
| Proteger la ganancia (stop a entrada o cierre parcial) empeora | **A** | 14 variantes, todas negativas, sobre 1.438 ops · [ADR-0005](adr/0005-no-se-protege-la-ganancia.md) |
| Acercar el trailing para proteger antes de +3 R mejora | **D** | medido el 14-dic, monótono y sin excepción: proteger en +0,33 R deja la cartera en **+297,9 R** frente a +906,3 R, y la ventaja neta sobre el azar cae de +0,331 a +0,131 R · `research/montecarlo/trail_cerca.py` |
| El objetivo de 12 ATR (+8 R) está demasiado lejos | **D** | lo alcanza el 11,4 % de las operaciones y **esas 193 aportan +1.498,6 R**; el 83 % que sale por trailing o stop aporta −1.058,9 R neto. Acercarlo mata la cola que paga · `research/montecarlo/que_gana.py` |
| Las operaciones ganadoras tienen un patrón de entrada replicable | **D** | ganadoras y perdedoras son indistinguibles al abrir: distancia a la EMA200 +7,47 vs +7,30 ATR, volatilidad 0,73 % vs 0,70 %. Solo las separan las horas en posición (65 vs 17), que es un resultado · `research/montecarlo/que_gana.py` |
| Se puede tener la mayoría de días en verde sin perder rentabilidad | **D** | el 69 % de los días con cierre acaban en rojo y la cuenta gana igual (día verde +5,68 R, rojo −1,38 R). Subir los días verdes del 31 % al 45 % con un objetivo en +1,5 R lleva el total de **+841,3 R a −21,7 R** · `research/montecarlo/objetivo_vs_dias.py` |
| La barrida de liquidez con filtro de régimen funciona (pista de BRAIN) | **D** | el cerebro mostraba 71-75 % de acierto en **54** operaciones; medido sobre **25.155** en cuatro instrumentos da **38,4 %** y pierde con y sin filtro. 1 de 20 combinaciones acaba en positivo, con t +0,12 · `research/familias/barrida.py` |
| BRAIN contiene conocimiento que la Mesa no esté usando | **D** | 47.022 escaneos leídos: su mejor hallazgo es `breakout_up_50` en BTCUSD H1, que **es DON**. Confirma desde fuera que la ventaja está en marcos lentos (M1 0,12 % de supervivientes, H4 0,98 %) · [BRAIN](../research/BRAIN.md) |
| Existe una familia de acierto alto rentable en este universo | **D** | 88 combinaciones (reversión con filtro de rango, ruptura fallida, Bollinger, desviación del día) × 2 objetivos × 4 instrumentos: **cero** con R medio > 0. Las de 60-65 % de acierto promedian PF 0,63 · [ACIERTO-ALTO](../research/familias/ACIERTO-ALTO.md) |
| Un stop diario reduce los días rojos | **D** | parar al llegar a −2 R deja el total en +824,5 R con los MISMOS 31 % de días verdes: el sistema abre una operación cada varios días, no hay nada que parar · `research/montecarlo/stop_diario.py` |
| DON opera en vivo la MISMA estrategia que se validó | **D** | no: el Escéptico le añade tres filtros que no entraron en ninguna medición —noticia de alto impacto, contra tendencia H4/D1 y R:R≥1,5—. El de noticias mató la única señal DON de diez días (GOLD 9-dic: ruptura válida, R:R 7,85, entrada sin perseguir) · [ADR-0019](adr/0019-don-opera-con-filtros-que-no-se-midieron.md) |
| El veto de contra-tendencia H4/D1 estrangula a DON | **D** | sospecha razonable y falsa: tumba el 1,2 % de las señales (17 de 1.427 en 10-25 años) y la cartera da **+874,0 R con y sin él**. Son redundantes por construcción: quien rompe 150-200 velas sobre la EMA200 no está en `close < EMA50 < EMA200` en H4 · `research/don/vetos.py` |
| El veto por noticia de alto impacto ayuda a DON | **S** | sin medir y no medible hacia atrás: haría falta calendario económico de 10-25 años. Activo el 3,1 % de los ciclos (7,0 % en BTCUSD). Y el solape no es aleatorio: los datos macro salen en punto y DON evalúa al cierre de la vela H1 · [ADR-0019](adr/0019-don-opera-con-filtros-que-no-se-midieron.md) |
| La falta de operaciones de DON es un fallo | **D** | es el diseño: de 19.078 evaluaciones (8→15-dic) el 80,6 % no pasa el filtro de régimen, con BTCUSD al 97,7 % bajista y ETHUSD al 92,5 %. DON solo compra en tendencia alcista · [ADR-0019](adr/0019-don-opera-con-filtros-que-no-se-midieron.md) |
| La familia PA tiene ventaja negativa | **A** | 5.221 ops · PF 0,67 · t −12,53 · apagada el 12-dic ([ADR-0018](adr/0018-pa-apagada-por-entrada-tardia.md)) · [ADR-0006](adr/0006-pa-apagada.md) |
| PA entra tarde **por construcción**: el stop se ancla al extremo barrido y la entrada flota | **A** | 1.376 entradas: tardanza mediana 1,19 ATR, p90 2,12; solo el tramo ≤0,50 ATR no pierde · [ADR-0018](adr/0018-pa-apagada-por-entrada-tardia.md) |
| Poner tope a la tardanza de PA la vuelve rentable | **D** | ahorra 121,9 R al año y la deja en PF 0,61 y t −3,15: sigue perdiendo · `research/pa/tardanza.py` |
| El consenso opera con umbral 35-45 | **D** | medido: −123,5 R en Oro y −457,3 R en Nasdaq sobre 10 años, con caídas de 182,7 y 459,2 R. Por debajo de 50 el umbral deja de filtrar · [ADR-0012](adr/0012-suelo-del-consenso-bajado.md) |
| El consenso de agentes no tiene ventaja a ningún umbral | **A** | Oro 10 años y Bitcoin 7,7, cinco umbrales cada uno · [ADR-0007](adr/0007-no-se-tocan-los-umbrales.md) |
| El consenso pierde en los **cuatro** instrumentos con la geometría desplegada | **A** | apagado el 12-dic ([ADR-0017](adr/0017-consenso-apagado.md)) · 5.723 ops, ~10 años: PF 0,56 · R medio −0,390 · total −2.230,4 R · **t −18,68**. Por instrumento: BTCUSD 0,82 / US100Cash 0,75 / GOLD 0,90 / ETHUSD **0,29**. En vivo: 65 ops cerradas, 60 % ganan, −195,69 USD · `research/consenso/contradiccion.py` |
| Cerrar por tiempo acota la pérdida de una operación larga | **D** | los 7 horizontes empeoran; a 19 h cuesta −936,0 R y multiplica las operaciones de 5.723 a 10.297 · [ADR-0016](adr/0016-no-se-corta-por-tiempo.md) |
| Las operaciones de 19 h o más son anómalas | **D** | el 44 % dura eso o más; las que alcanzan objetivo tardan 26 h de mediana · [ADR-0016](adr/0016-no-se-corta-por-tiempo.md) |
| Vetar las entradas contra una ruptura en marcha arregla el consenso | **D** | es real pero es ruido: +27,4 R sobre −2.230,4 R, y solo 2 de 69 entradas reales · `research/consenso/contradiccion.py` |
| El lado corto no tiene ventaja | **D** | espejo exacto de DON: t +0,90 sobre 999 ops, el doble de caída |
| Acelerar el filtro de régimen daría más operaciones | **D** | cero operaciones extra: quien rompe 200 velas ya está sobre cualquier media |
| Restringir a la sesión de Nueva York mejoraría | **D** | es la peor sesión: +280,6 R frente a +625,6 del resto · [ADR-0008](adr/0008-no-se-trocea-por-sesion.md) |
| Hay más instrumentos que califiquen | **D** | 105 probados el 13-dic con el criterio de cartera corregido: 2 sobreviven a Benjamini-Hochberg y los dos son duplicados de los que ya operamos (US100-DEC26 y XAUEUR) · `research/montecarlo/universo2.py` · [ADR-0002](adr/0002-universo-cerrado.md) |
| Existe una segunda familia: tendencia en velas **diarias** (EMA 20/50 + canal 20 d) | **B** en BTCUSD, **C** en GOLD | BTCUSD t +3,63 · percentil 100 % · walk-forward 5 de 5 · meseta 24/24 · solape con DON 44,7 %. GOLD t +2,24 y percentil 99,5 % pero walk-forward 6 de 9 · [PROTOCOLO](../research/familias/PROTOCOLO.md) |
| La reversión a la media sirve como segunda familia | **D** | «exceso y vuelta» da t −0,41 en Oro y **−3,93** en Bitcoin: perder apostando contra la tendencia es sistemático, no mala suerte |
| Comprar retrocesos en tendencia replica entre instrumentos | **D** | funciona en Oro (t +3,08) y falla en Bitcoin (t −0,28): en cripto el retroceso suele ser el principio de la caída |
| La ruptura del rango de apertura funciona en Oro por la sesión nocturna | **D** | t +0,32 en Oro y +0,90 en Bitcoin: la hipótesis era razonable y el dato la tumba en los dos |
| H4 serviría como segunda familia | **D** | 86-91 % de sus señales caen dentro de una posición H1 abierta |
| Se puede operar **una vez al día** (~250 ops/año) manteniendo la ventaja | **D** | barrido de canal 200→50 en los cuatro, con percentil contra el azar remedido en cada celda: el techo es **164,7 ops/año** a canal 50, y ahí solo **2 de 4** instrumentos conservan el listón. El único canal donde pasan los cuatro es 200, con 93,2 · `research/don/frecuencia.py` |
| BTCUSD aguanta un canal más corto que 200 | **D** | es el cuello de botella de toda la frecuencia: 150→90 %, 100→91 %, 70→80 % contra el azar. Solo el 200 le da 100 % · `research/don/frecuencia.py` |
| **US100Cash** aguanta canal 50 | **B** | confirmado con el protocolo entero: n 611 · 40,3 ops/año (+44 %) · PF 1,55 · t +3,58 · percentil **98,0 %** con 400 carteras · walk-forward **5 de 5** · meseta **5 de 5** · sobrevive Benjamini-Hochberg (q=0,10, rango 1 de 23 pruebas). En cartera: +17,3 ops/año y la caída solo sube de 34,1 a 35,7 R, con R/caída casi intacto (23,48→23,18). Le falta la pata de «replicar sin reajustar»: es un ajuste por instrumento · `research/don/confirmar_canal.py` |
| **ETHUSD** aguanta canal 50 | **D** | pasa el listón en lo formal (percentil 97,2 · t +2,85 · BH ok) y **se rechaza por riesgo**: su caída individual se duplica (19,6 → **43,0 R**) y hunde el R/caída de la cartera de 23,48 a **17,49**. Su walk-forward además se apaga: +1,35 · +0,50 · +0,07 · +0,06 · `research/don/cartera_canal.py` |
| **GOLD** aguanta canal 100 | **D** | percentil **94,8 %** con 400 carteras: por debajo del listón de 95. Y su caída sube de 27,1 a 43,7 R · `research/don/confirmar_canal.py` |
| Más operaciones salen gratis | **D** | monótono en cartera: 134,2 ops/año → R/caída 23,48; 151,5 → 23,18; 174,7 → 17,49; 182,5 → **16,89**. El R total sube siempre y el rendimiento por unidad de caída baja siempre · `research/don/cartera_canal.py` |
| Se pueden hacer ~98 operaciones **al día** manteniendo la ventaja | **D** | techo medido ~10/día y a ese ritmo no hay ventaja: el spread se come el 33-81 % del riesgo en M5 · [ADR-0010](adr/0010-frecuencia-diaria-no-alcanzable.md) |
| Las hipótesis minadas de BRAIN sirven | **D** | 150 marcadas DISCOVERY, tabla `discoveries` vacía, mejores escaneos con rendimiento negativo |
| ORB de oro en hora de servidor | **B** | PF neto 1,39 / 1,47 y percentil 100 desde 2016; pierde en 2013-2016 (antes no hay H1 real) · [ADR-0025](adr/0025-orb-en-hora-de-servidor.md) |
| ORB de oro en hora UTC | **D** | percentil 27: era un error de huso · [ADR-0025](adr/0025-orb-en-hora-de-servidor.md) |
| MOM_H1 en GOLD y ETHUSD, y SQUEEZE_H1, tienen ventaja | **C** | netas de swap no llegan a t 2 desde 2021 y su percentil es 25, 88, 73 y 56 · [REVISIÓN](../research/revision_20261229/RESUMEN.md) |
| AGIL gana en EURUSD | **D** | 5.303 ops: PF 0,58, t −15,8 · pausada · [ADR-0030](adr/0030-agil-se-pausa-en-eurusd.md) |
| AGIL gana en ETHUSD | **D** | 789 ops en 5 años: R neto −1 · pausada · [ADR-0029](adr/0029-agil-riesgo-minimo-y-pausa-en-ethereum.md) |
| AGIL gana en BTCUSD, GOLD y US100Cash | **C** | t 0,93, 2,56 y 1,08 (oro y Nasdaq con 4 años de XM) · a 0,10 % · [ADR-0030](adr/0030-agil-se-pausa-en-eurusd.md) · [ADR-0029](adr/0029-agil-riesgo-minimo-y-pausa-en-ethereum.md) |
| Las señales A+ de AGIL merecen más riesgo | **C** | t de la diferencia 1,25; en GOLD y US100Cash pierden · [ADR-0029](adr/0029-agil-riesgo-minimo-y-pausa-en-ethereum.md) |
| Bajar el riesgo cuando el activo está más agitado de lo normal mejora DON, MOM y ORB | **B** | Sharpe 1,34 → 1,41, percentil 99; replica en 6 combinaciones no usadas (t +3,3), pero no en índices, y con 10.000 USD el lote mínimo lo anula · [ADR-0031](adr/0031-recorte-por-volatilidad.md) |
| El histórico H1 de XM tiene 24 años | **D** | trae **una vela por día** hasta may-2013 en GOLD, jun-2016 en US100Cash y may-2017 en BTCUSD. Hay que comprobar los estudios «a 24 años» · [GS-QUANT](../research/gs_quant_20261229/RESUMEN.md) |
| Entrar cerca del dato de empleo o de la Fed perjudica a DON, MOM y ORB | **D** | son 23 de 3.374 operaciones; quitarlas baja el Sharpe 0,02 · [GS-QUANT](../research/gs_quant_20261229/RESUMEN.md) |
| RSI, MACD o Bollinger diarios mejoran las rupturas | **D** | los tres empeoran el Sharpe (−0,07 a −0,33) · [GS-QUANT](../research/gs_quant_20261229/RESUMEN.md) |
| Tamaño por correlación, freno en caída o paridad de riesgo mejoran la cartera | **D** | percentiles 60, 46 y 64 contra el mismo peso desplazado · [GS-QUANT](../research/gs_quant_20261229/RESUMEN.md) |
| Dos estrategias distintas a la vez en el mismo activo y dirección mejoran el sistema | **B** | 2024-26: Sharpe 1,65 → 2,02 y 1,81 → 2,17 en los dos tramos, P 0,027; la caída sube de 31 a 46 R · [ADR-0032](adr/0032-mercado-actual.md) |
| Con objetivos cercanos se acierta la mayoría de señales y se gana | **D** | a 0,5 R se acierta el 68 % y el sistema pierde 369 R en 2024-26; con la salida actual se acierta el 32 % y gana 490 · [MERCADO-ACTUAL](../research/mercado_actual_20261229/RESUMEN.md) |
| LH acierta el 71-78 % | **D** | usaba el cierre de una vela H4 sin terminar; en vivo da 0 señales y, corregida, −14 R en 49 · [ADR-0032](adr/0032-mercado-actual.md) |
| DON en corto sirve en el mercado actual | **D** | 2024-26: BTCUSD −17 R, US100Cash −6, GOLD 0, ETHUSD +14 (t 0,47) · [MERCADO-ACTUAL](../research/mercado_actual_20261229/RESUMEN.md) |
| El swap se puede ignorar | **D** | se lleva entre el 14 % y el 33 % del beneficio de DON y MOM · [REVISIÓN](../research/revision_20261229/RESUMEN.md) |

## Cómo se sube de grado

No se sube discutiendo. Se sube **midiendo lo que falta**. Si algo está en B porque le falta
walk-forward, se corre el walk-forward. Si está en C porque n = 60, se espera a tener n = 300.

Y se **baja** cuando una medición nueva lo contradice. Pasó el 9-dic: dos percentiles guardados como
100 resultaron ser 95,8 y 91,9 al remedirlos. GOLD bajó de A a B.
