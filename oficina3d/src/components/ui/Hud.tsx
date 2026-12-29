import { useState, type ReactNode } from 'react'
import { Activity, Bot, ChevronDown, ChevronUp, CircleDot, Eye, LayoutGrid, MousePointerClick, Radar, Wallet, WifiOff } from 'lucide-react'
import { AGENTS, CAMERA_PRESETS, STATUS_META, type CameraPresetId } from '../../data/office'
import type { EstadoMesa } from '../../data/mesa'
import type { Selection } from '../../App'

const PRESET_ICONS: Record<CameraPresetId, typeof LayoutGrid> = {
  overview: LayoutGrid,
  central: CircleDot,
  radar: Radar,
  esceptico: Eye,
}

interface Props {
  preset: CameraPresetId | null
  onPreset: (id: CameraPresetId) => void
  selection: Selection
  onSelectAgent: (id: string) => void
  mesa: EstadoMesa
}

const dinero = (n: number, moneda = 'USD') =>
  n.toLocaleString('es', { style: 'currency', currency: moneda, maximumFractionDigits: 2 })

export function Hud({ preset, onPreset, selection, onSelectAgent, mesa }: Props) {
  const [rosterOpen, setRosterOpen] = useState(true)
  const c = mesa.cuenta
  const abiertas = c?.posiciones?.length ?? 0
  const flotante = (c?.posiciones ?? []).reduce((a, p) => a + (p.pnl ?? 0), 0)
  const trabajando = AGENTS.filter((a) => mesa.porAgente[a.id] === 'active').length
  const pnl = c?.pnl_hoy ?? 0

  return (
    <>
      {/* marca + métricas reales de la cuenta */}
      <header className="glass pointer-events-auto absolute left-4 top-4 flex flex-wrap items-center gap-4 rounded-2xl px-4 py-3">
        <div className="flex items-center gap-3">
          <div className="grid h-10 w-10 place-items-center rounded-xl bg-slate-900 text-cyan-300 shadow-[0_0_18px_rgba(34,211,238,0.45)]">
            <Bot size={20} />
          </div>
          <div>
            <h1 className="text-[15px] font-semibold leading-tight tracking-tight text-slate-900">Mesa de Trading</h1>
            <p className="text-xs text-slate-500">
              {mesa.conectado
                ? <>Cuenta {c?.modo ?? 'demo'}{c?.pausado ? ' · en pausa' : ''} · analizando {mesa.simbolo ?? '—'}</>
                : <span className="text-rose-600">sin conexión con el servicio</span>}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <Stat icon={<Activity size={14} />} label="Trabajando" value={`${trabajando}/${AGENTS.length}`} />
          <Stat icon={<Wallet size={14} />} label="Equity" value={c?.equity != null ? dinero(c.equity, c.moneda) : '—'} />
          <Stat
            icon={<span className={`h-2 w-2 rounded-full ${pnl >= 0 ? 'bg-emerald-500' : 'bg-rose-500'}`} />}
            label="Hoy"
            value={c ? `${pnl >= 0 ? '+' : ''}${dinero(pnl, c.moneda)} · ${c.ops_hoy ?? 0} ops` : '—'}
            accent
          />
          <Stat
            icon={<span className="h-2 w-2 rounded-full bg-cyan-500" />}
            label="Abiertas"
            value={abiertas ? `${abiertas} · ${flotante >= 0 ? '+' : ''}${dinero(flotante, c?.moneda)}` : '0'}
          />
        </div>
      </header>

      {!mesa.conectado && (
        <div className="glass pointer-events-none absolute left-1/2 top-4 flex -translate-x-1/2 items-center gap-2 rounded-full px-4 py-2 text-xs font-medium text-rose-700">
          <WifiOff size={14} /> No se puede leer /api/estado — lo que se ve es la última lectura conocida
        </div>
      )}

      {/* presets de cámara */}
      <nav aria-label="Vistas de cámara" className="glass pointer-events-auto absolute right-4 top-4 flex flex-wrap gap-1 rounded-2xl p-1.5">
        {(Object.keys(CAMERA_PRESETS) as CameraPresetId[]).map((id) => {
          const Icon = PRESET_ICONS[id]
          const on = preset === id
          return (
            <button
              key={id}
              onClick={() => onPreset(id)}
              className={`flex min-h-10 items-center gap-2 rounded-xl px-3 text-sm font-medium transition ${
                on ? 'bg-slate-900 text-white shadow-[0_0_16px_rgba(34,211,238,0.35)]' : 'text-slate-700 hover:bg-white/70'
              }`}
            >
              <Icon size={16} className={on ? 'text-cyan-300' : 'text-slate-500'} />
              <span className="hidden sm:inline">{CAMERA_PRESETS[id].label}</span>
            </button>
          )
        })}
      </nav>

      {/* los seis agentes, con lo que dice cada uno ahora mismo */}
      <aside className="glass pointer-events-auto absolute bottom-4 left-4 w-80 max-w-[calc(100vw-2rem)] overflow-hidden rounded-2xl">
        <button onClick={() => setRosterOpen((o) => !o)} className="flex w-full items-center justify-between px-4 py-3 text-sm font-semibold text-slate-900">
          Agentes ({AGENTS.length})
          {rosterOpen ? <ChevronDown size={16} /> : <ChevronUp size={16} />}
        </button>
        {rosterOpen && (
          <ul className="max-h-[42vh] overflow-y-auto px-2 pb-2">
            {AGENTS.map((a) => {
              const on = selection?.type === 'agent' && selection.id === a.id
              const st = mesa.porAgente[a.id] ?? a.status
              return (
                <li key={a.id}>
                  <button
                    onClick={() => onSelectAgent(a.id)}
                    className={`flex w-full items-start gap-2.5 rounded-xl px-2.5 py-2 text-left text-sm transition ${on ? 'bg-slate-900 text-white' : 'hover:bg-white/70'}`}
                  >
                    <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${STATUS_META[st].tw}`} />
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium">{a.name}</span>
                      <span className={`block truncate text-xs ${on ? 'text-slate-300' : 'text-slate-500'}`}>
                        {mesa.resumen[a.id] || STATUS_META[st].label}
                      </span>
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </aside>

      <div className="glass pointer-events-none absolute bottom-4 left-1/2 hidden -translate-x-1/2 items-center gap-2 rounded-full px-4 py-2 text-xs text-slate-600 md:flex">
        <MousePointerClick size={14} /> Arrastra para orbitar · rueda para zoom · clic en un agente o estación
      </div>
    </>
  )
}

function Stat({ icon, label, value, accent }: { icon: ReactNode; label: string; value: string; accent?: boolean }) {
  return (
    <div className="flex items-center gap-2 rounded-xl bg-white/60 px-3 py-1.5">
      <span className={accent ? 'text-amber-500' : 'text-cyan-600'}>{icon}</span>
      <span className="text-slate-500">{label}</span>
      <span className="font-semibold tabular-nums text-slate-900">{value}</span>
    </div>
  )
}
