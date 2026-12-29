/**
 * Estado en vivo de la Mesa.
 *
 * La oficina 3D no inventa nada: pregunta a `/api/estado` y traduce lo que responde la Mesa al estado
 * visual de cada robot. Las dos fuentes son las que ya usa el panel 2D:
 *   - `vivo.roles`  → qué está haciendo ahora mismo cada agente (estado, resumen y líneas de detalle)
 *   - `cuenta`      → balance, equity, posiciones abiertas y resultado del día (data/panel.json)
 * Si el servicio no contesta se conserva lo último conocido y se avisa en el HUD; nunca se simula.
 */
import { useEffect, useState } from 'react'
import { ESTADO_MESA, type AgentStatus } from './office'

export interface RolVivo {
  nombre?: string
  funcion?: string
  estado?: string
  resumen?: string
  lineas?: string[]
}

export interface Cuenta {
  balance?: number
  equity?: number
  moneda?: string
  modo?: string
  pausado?: boolean
  mt5_ok?: boolean
  ops_hoy?: number
  pnl_hoy?: number
  posiciones?: { ticket: number; simbolo: string; lado: string; volumen: number; pnl: number }[]
}

export interface EstadoMesa {
  /** estado visual por clave de agente (radar, noticias, …) */
  porAgente: Record<string, AgentStatus>
  /** resumen de una línea que publicó cada agente en el ciclo en curso */
  resumen: Record<string, string>
  /** detalle completo por agente, para el panel lateral */
  lineas: Record<string, string[]>
  /** instrumento del ciclo en curso */
  simbolo: string | null
  /** ciclos distintos en los que ha intervenido cada agente (ventana de eventos.jsonl) */
  ciclos: Record<string, number>
  cuenta: Cuenta | null
  /** true mientras el servicio responde */
  conectado: boolean
  error: string | null
}

const VACIO: EstadoMesa = {
  porAgente: {}, resumen: {}, lineas: {}, simbolo: null, ciclos: {},
  cuenta: null, conectado: false, error: null,
}

/** Cuántos ciclos distintos ha tocado cada agente en la ventana de eventos que devuelve el panel. */
function contarCiclos(eventos: { rol?: string; ciclo?: string }[]): Record<string, number> {
  const vistos: Record<string, Set<string>> = {}
  for (const e of eventos) {
    if (!e?.rol || !e?.ciclo) continue
    ;(vistos[e.rol] ??= new Set()).add(e.ciclo)
  }
  return Object.fromEntries(Object.entries(vistos).map(([k, v]) => [k, v.size]))
}

export function useEstadoMesa(cadaMs = 3000): EstadoMesa {
  const [estado, setEstado] = useState<EstadoMesa>(VACIO)

  useEffect(() => {
    let montado = true
    const pedir = async () => {
      try {
        const r = await fetch('/api/estado', { cache: 'no-store' })
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        const d = await r.json()
        if (!montado) return

        const roles: Record<string, RolVivo> = d.vivo?.roles ?? {}
        const porAgente: Record<string, AgentStatus> = {}
        const resumen: Record<string, string> = {}
        const lineas: Record<string, string[]> = {}
        for (const [clave, rol] of Object.entries(roles)) {
          porAgente[clave] = ESTADO_MESA[rol?.estado ?? ''] ?? 'idle'
          if (rol?.resumen) resumen[clave] = rol.resumen
          if (Array.isArray(rol?.lineas) && rol.lineas.length) lineas[clave] = rol.lineas
        }

        setEstado({
          porAgente,
          resumen,
          lineas,
          simbolo: d.vivo?.simbolo ?? null,
          ciclos: contarCiclos(Array.isArray(d.eventos) ? d.eventos : []),
          cuenta: d.cuenta ?? null,
          conectado: true,
          error: null,
        })
      } catch (e) {
        if (!montado) return
        // se conserva lo último conocido y se marca el fallo: no se inventan estados
        setEstado((p) => ({ ...p, conectado: false, error: String(e).slice(0, 120) }))
      }
    }
    pedir()
    const id = setInterval(pedir, cadaMs)
    return () => { montado = false; clearInterval(id) }
  }, [cadaMs])

  return estado
}
