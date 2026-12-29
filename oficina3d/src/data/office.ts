/**
 * La sala de agentes de la Mesa, en 3D.
 *
 * Los seis agentes son los REALES del proyecto (mesa/panel.py → roles_def): Radar, Noticias,
 * Sentimiento, Gráficos, Escéptico y Jefe. Sus estados llegan en vivo de /api/estado, así que esto
 * solo define quiénes son y dónde se sientan; lo que hacen lo dice la Mesa.
 *
 * Distribución: los cuatro que analizan trabajan en pods propios alrededor de la mesa central; el
 * Escéptico se sitúa frente a ellos —su trabajo es buscar razones para NO operar— y el Jefe preside
 * la mesa central, que es donde se decide.
 */

export type AgentStatus = 'active' | 'thinking' | 'waiting' | 'error' | 'idle'

export interface Module {
  name: string
  color: 'blue' | 'orange' | 'green'
  connected: boolean
}

export interface Agent {
  id: string
  name: string
  role: string
  status: AgentStatus
  task: string
  modules: Module[]
  stationId: string
  piece?: Module['color']
  position: [number, number, number]
  rotationY: number
  seated: boolean
  roaming?: { radius: number; speed: number; phase: number }
}

export interface Station {
  id: string
  name: string
  kind: 'pod' | 'central' | 'hub' | 'roaming'
  description: string
  position: [number, number, number]
  facing: number
}

export const STATUS_META: Record<AgentStatus, { label: string; color: string; tw: string }> = {
  active: { label: 'Trabajando', color: '#22d3ee', tw: 'bg-cyan-400' },
  thinking: { label: 'Ya opinó', color: '#fbbf6a', tw: 'bg-amber-300' },
  waiting: { label: 'Alerta', color: '#fb923c', tw: 'bg-orange-400' },
  error: { label: 'Veto o error', color: '#fb7185', tw: 'bg-rose-400' },
  idle: { label: 'En espera', color: '#94a3b8', tw: 'bg-slate-400' },
}

/**
 * Los estados que publica la Mesa (mesa/bitacora.py) → estado visual del robot.
 * Son exactamente estos siete; cualquier otro cae en 'idle' sin romper la vista.
 */
export const ESTADO_MESA: Record<string, AgentStatus> = {
  en_espera: 'idle',       // aún no le toca en este ciclo
  trabajando: 'active',
  listo: 'thinking',       // ya entregó su análisis
  alerta: 'waiting',       // algo que mirar, pero no veta
  veto: 'error',           // se opone a operar
  error: 'error',
  omitido: 'idle',         // el ciclo terminó antes de llegar a él
}

export const PIECE_COLORS: Record<Module['color'], string> = {
  blue: '#3b82f6',
  orange: '#fb923c',
  green: '#22c55e',
}

const outward = (x: number, z: number) => Math.atan2(z, x)

export const STATIONS: Station[] = [
  { id: 'radar', name: 'Radar', kind: 'pod', description: 'Precio, ATR y tendencias H1/H4/D1.', position: [-10, 0, -5], facing: outward(-10, -5) },
  { id: 'noticias', name: 'Noticias', kind: 'pod', description: 'Titulares por instrumento, calendario económico y alertas de alto impacto.', position: [-10, 0, 6], facing: outward(-10, 6) },
  { id: 'sentimiento', name: 'Sentimiento', kind: 'pod', description: 'Fear & Greed y funding en cripto, VIX e índice dólar en índices y oro.', position: [10, 0, 6], facing: outward(10, 6) },
  { id: 'graficos', name: 'Gráficos', kind: 'pod', description: 'Donchian, Bollinger, estructura y niveles.', position: [11, 0, -4], facing: outward(11, -4) },
  { id: 'central', name: 'Mesa de decisión', kind: 'central', description: 'Donde el Jefe reúne los votos y pasa los filtros duros.', position: [0, 0, 1], facing: 0 },
  { id: 'esceptico', name: 'Puesto del Escéptico', kind: 'hub', description: 'Busca razones para NO operar: spread, R:R efectivo, noticias de alto impacto y contratendencia.', position: [13, 0, -12], facing: 0 },
  { id: 'roaming', name: 'Instrumentos en revisión', kind: 'roaming', description: 'El ciclo recorre BTCUSD, US100Cash, GOLD y ETHUSD.', position: [0, 0, 1], facing: 0 },
]

const m = (name: string, color: Module['color'], connected = true): Module => ({ name, color, connected })

/** Los seis de `roles_def`, cada uno con las fuentes de datos que realmente consulta. */
type Seed = Omit<Agent, 'position' | 'rotationY' | 'seated' | 'stationId'>

export const AGENTES_MESA: Record<string, Seed> = {
  radar: {
    id: 'radar', name: 'Radar', role: 'Precio y tendencia',
    status: 'idle', task: 'Mide precio, ATR y la tendencia en H1, H4 y D1.',
    modules: [m('Velas MT5', 'blue'), m('ATR 14', 'green'), m('EMA 50/200', 'green')],
  },
  noticias: {
    id: 'noticias', name: 'Noticias', role: 'Titulares y calendario',
    status: 'idle', task: 'Lee titulares por instrumento y vigila el calendario económico.',
    modules: [m('RSS por instrumento', 'orange'), m('ForexFactory', 'blue'), m('Alto impacto', 'orange')],
  },
  sentimiento: {
    id: 'sentimiento', name: 'Sentimiento', role: 'Posicionamiento del mercado',
    status: 'idle', task: 'Fear & Greed y funding en cripto; VIX y dólar en índices y oro.',
    modules: [m('Fear & Greed', 'orange'), m('Funding Binance', 'blue'), m('VIX / USDX', 'green')],
  },
  graficos: {
    id: 'graficos', name: 'Gráficos', role: 'Estructura y niveles',
    status: 'idle', task: 'Canales Donchian, Bollinger, estructura de máximos y mínimos.',
    modules: [m('Donchian 20/200', 'blue'), m('Bollinger', 'green'), m('Soportes', 'green')],
  },
  esceptico: {
    id: 'esceptico', name: 'Escéptico', role: 'Busca razones para NO operar',
    status: 'idle', task: 'Veta por spread, R:R efectivo insuficiente, noticia de alto impacto o contratendencia.',
    modules: [m('Tope de spread', 'orange'), m('R:R mínimo', 'blue'), m('Veto por noticias', 'orange')],
  },
  jefe: {
    id: 'jefe', name: 'Jefe', role: 'Decide y aplica los filtros duros',
    status: 'idle', task: 'Reúne los votos, ajusta la confianza y pasa los límites de riesgo.',
    modules: [m('Votos del consenso', 'green'), m('Límites de riesgo', 'blue'), m('Tamaño de posición', 'green')],
  },
}

const deg = (d: number) => (d * Math.PI) / 180

/** Un agente por pod, sentado frente a su escritorio curvo. */
function podAgents(): Agent[] {
  return (['radar', 'noticias', 'sentimiento', 'graficos'] as const).map((clave) => {
    const st = STATIONS.find((s) => s.id === clave)!
    const ang = st.facing
    const r = 2.05
    const x = st.position[0] + Math.cos(ang) * r
    const z = st.position[2] + Math.sin(ang) * r
    return {
      ...AGENTES_MESA[clave],
      stationId: st.id,
      position: [x, 0, z] as [number, number, number],
      rotationY: Math.atan2(Math.cos(ang), Math.sin(ang)),
      seated: true,
    }
  })
}

/** El Jefe preside la mesa central. */
function jefeAgent(): Agent {
  const c = STATIONS.find((s) => s.id === 'central')!.position
  const ang = deg(250)
  const x = c[0] + Math.cos(ang) * 3.1
  const z = c[2] + Math.sin(ang) * 3.1
  return {
    ...AGENTES_MESA.jefe,
    stationId: 'central',
    position: [x, 0, z] as [number, number, number],
    rotationY: Math.atan2(c[0] - x, c[2] - z),
    seated: false,
  }
}

/** El Escéptico, en su puesto apartado y mirando a la mesa. */
function escepticoAgent(): Agent {
  const st = STATIONS.find((s) => s.id === 'esceptico')!
  const c = STATIONS.find((s) => s.id === 'central')!.position
  const [x, , z] = st.position
  return {
    ...AGENTES_MESA.esceptico,
    stationId: st.id,
    position: [x, 0, z] as [number, number, number],
    rotationY: Math.atan2(c[0] - x, c[2] - z),
    seated: true,
  }
}

export const AGENTS: Agent[] = [...podAgents(), jefeAgent(), escepticoAgent()]

export type CameraPresetId = 'overview' | 'central' | 'radar' | 'esceptico'

export const CAMERA_PRESETS: Record<CameraPresetId, { label: string; position: [number, number, number]; target: [number, number, number] }> = {
  overview: { label: 'Sala completa', position: [19, 16, 23], target: [0, 0, -1] },
  central: { label: 'Mesa de decisión', position: [5.5, 5, 8.5], target: [0, 1.6, 1] },
  radar: { label: 'Puesto del Radar', position: [-3.5, 4.2, 2.5], target: [-10, 1, -5] },
  esceptico: { label: 'El Escéptico', position: [5, 4.8, -2], target: [13, 1.6, -12] },
}

/** Posición del agente en un instante (ninguno se desplaza: la sala es fija). */
export function agentPositionAt(agent: Agent, t: number): [number, number, number] {
  if (!agent.roaming) return agent.position
  const c = STATIONS.find((s) => s.id === 'central')!.position
  const a = agent.roaming.phase + t * agent.roaming.speed
  return [c[0] + Math.cos(a) * agent.roaming.radius, 0, c[2] + Math.sin(a) * agent.roaming.radius]
}
