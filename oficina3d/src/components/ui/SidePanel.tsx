import { CheckCircle2, CircleSlash, FileText, ListTodo, Puzzle, X } from 'lucide-react'
import { AGENTS, PIECE_COLORS, STATIONS, STATUS_META, type Agent, type AgentStatus } from '../../data/office'
import type { Selection } from '../../App'

interface Props {
  selection: Selection
  estados: Record<string, AgentStatus>
  resumen: Record<string, string>
  lineas: Record<string, string[]>
  onClose: () => void
  onSelectAgent: (id: string) => void
}

export function SidePanel({ selection, estados, resumen, lineas, onClose, onSelectAgent }: Props) {
  const open = selection !== null
  return (
    <aside
      aria-hidden={!open}
      className={`glass pointer-events-auto absolute right-4 top-24 bottom-4 w-[380px] max-w-[calc(100vw-2rem)] overflow-y-auto rounded-3xl p-5 transition-all duration-300 ${
        open ? 'translate-x-0 opacity-100' : 'pointer-events-none translate-x-8 opacity-0'
      }`}
    >
      <button onClick={onClose} aria-label="Cerrar panel" className="absolute right-3 top-3 grid h-9 w-9 place-items-center rounded-full text-slate-500 hover:bg-white/80">
        <X size={18} />
      </button>
      {selection?.type === 'agent' && (
        <AgentView
          agent={AGENTS.find((a) => a.id === selection.id)!}
          status={estados[selection.id]}
          resumen={resumen[selection.id]}
          lineas={lineas[selection.id]}
        />
      )}
      {selection?.type === 'station' && <StationView id={selection.id} estados={estados} resumen={resumen} onSelectAgent={onSelectAgent} />}
    </aside>
  )
}

function AgentView({ agent, status, resumen, lineas }: { agent: Agent; status?: AgentStatus; resumen?: string; lineas?: string[] }) {
  const meta = STATUS_META[status ?? agent.status]
  const station = STATIONS.find((s) => s.id === agent.stationId)
  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center gap-3 pr-8">
        <RobotAvatar color={meta.color} />
        <div className="min-w-0">
          <h2 className="truncate text-lg font-semibold text-slate-900">{agent.name}</h2>
          <p className="text-sm text-slate-500">{agent.role}</p>
          <span className="mt-1 inline-flex items-center gap-1.5 rounded-full bg-white/70 px-2.5 py-0.5 text-xs font-medium text-slate-700">
            <span className={`h-2 w-2 rounded-full ${meta.tw}`} /> {meta.label}
          </span>
        </div>
      </div>

      <section className="rounded-2xl bg-white/60 p-4">
        <h3 className="mb-1.5 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500"><ListTodo size={14} /> Qué hace</h3>
        <p className="text-sm leading-relaxed text-slate-800">{agent.task}</p>
        <p className="mt-2 text-xs text-slate-500">{station?.name}</p>
      </section>

      {/* lo que este agente dijo en el ciclo en curso; si aún no ha hablado, se dice así */}
      <section className="rounded-2xl bg-white/60 p-4">
        <h3 className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500"><FileText size={14} /> En este ciclo</h3>
        {resumen ? <p className="text-sm font-medium leading-relaxed text-slate-900">{resumen}</p> : null}
        {lineas?.length ? (
          <ul className="mt-2 flex flex-col gap-1.5 border-t border-slate-200/70 pt-2">
            {lineas.map((l, i) => (
              <li key={i} className="text-xs leading-relaxed text-slate-600">{l}</li>
            ))}
          </ul>
        ) : null}
        {!resumen && !lineas?.length ? <p className="text-sm text-slate-500">Todavía no ha intervenido en este ciclo.</p> : null}
      </section>

      <section className="rounded-2xl bg-white/60 p-4">
        <h3 className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500"><Puzzle size={14} /> Fuentes que consulta</h3>
        <ul className="flex flex-col gap-2">
          {agent.modules.map((m) => (
            <li key={m.name} className="flex items-center gap-3 text-sm">
              <span className="grid h-7 w-7 place-items-center rounded-lg" style={{ background: `${PIECE_COLORS[m.color]}22`, color: PIECE_COLORS[m.color] }}>
                <Puzzle size={15} />
              </span>
              <span className="font-medium text-slate-800">{m.name}</span>
              {m.connected ? (
                <span className="ml-auto inline-flex items-center gap-1 text-xs text-emerald-600"><CheckCircle2 size={14} /> En uso</span>
              ) : (
                <span className="ml-auto inline-flex items-center gap-1 text-xs text-rose-500"><CircleSlash size={14} /> Sin datos</span>
              )}
            </li>
          ))}
        </ul>
      </section>

      <p className="text-xs leading-relaxed text-slate-500">
        Esta vista solo observa. Para pausar la Mesa o pedir un análisis, usa el panel principal.
      </p>
    </div>
  )
}

function StationView({ id, estados, resumen, onSelectAgent }: {
  id: string
  estados: Record<string, AgentStatus>
  resumen: Record<string, string>
  onSelectAgent: (id: string) => void
}) {
  const station = STATIONS.find((s) => s.id === id)!
  const members = AGENTS.filter((a) => a.stationId === id)
  return (
    <div className="flex flex-col gap-5">
      <div className="pr-8">
        <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Estación</p>
        <h2 className="text-lg font-semibold text-slate-900">{station.name}</h2>
        <p className="mt-1 text-sm text-slate-600">{station.description}</p>
      </div>
      <ul className="flex flex-col gap-1.5">
        {members.map((a) => {
          const st = estados[a.id] ?? a.status
          return (
            <li key={a.id}>
              <button onClick={() => onSelectAgent(a.id)} className="flex w-full items-start gap-3 rounded-xl bg-white/60 px-3 py-2.5 text-left text-sm hover:bg-white/90">
                <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${STATUS_META[st].tw}`} />
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{a.name}</span>
                  <span className="block text-xs text-slate-500">{resumen[a.id] || STATUS_META[st].label}</span>
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function RobotAvatar({ color }: { color: string }) {
  return (
    <svg width="56" height="56" viewBox="0 0 56 56" aria-hidden="true" className="shrink-0">
      <circle cx="28" cy="28" r="27" fill="white" fillOpacity="0.7" />
      <ellipse cx="28" cy="27" rx="19" ry="16" fill="#f5f8fa" stroke="#d5dee6" />
      <rect x="14" y="18" width="28" height="17" rx="8.5" fill="#0b1118" />
      <rect x="20" y="22" width="5" height="9" rx="2.5" fill={color} />
      <rect x="31" y="22" width="5" height="9" rx="2.5" fill={color} />
      <circle cx="9" cy="27" r="4" fill="#e3e9ee" stroke={color} strokeWidth="2" />
      <circle cx="47" cy="27" r="4" fill="#e3e9ee" stroke={color} strokeWidth="2" />
    </svg>
  )
}
