import { Suspense, useCallback, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import * as THREE from 'three'
import { Experience, type CameraGoal } from './components/scene/Experience'
import { Hud } from './components/ui/Hud'
import { SidePanel } from './components/ui/SidePanel'
import { AGENTS, CAMERA_PRESETS, STATIONS, type CameraPresetId } from './data/office'
import { useEstadoMesa } from './data/mesa'

export type Selection = { type: 'agent' | 'station'; id: string } | null

export default function App() {
  const [selection, setSelection] = useState<Selection>(null)
  const [preset, setPreset] = useState<CameraPresetId | null>('overview')
  const [goal, setGoal] = useState<CameraGoal>({ ...CAMERA_PRESETS.overview, nonce: 0 })
  // Estado REAL de la Mesa: nada aquí se simula (ver src/data/mesa.ts)
  const mesa = useEstadoMesa()


  const goPreset = useCallback((id: CameraPresetId) => {
    setPreset(id)
    setGoal((g) => ({ ...CAMERA_PRESETS[id], nonce: g.nonce + 1 }))
  }, [])

  const selectAgent = useCallback((id: string) => {
    const a = AGENTS.find((x) => x.id === id)
    if (!a) return
    setSelection({ type: 'agent', id })
    setPreset(null)
    const [x, , z] = a.position
    // cámara detrás-arriba del agente, mirando hacia donde mira él
    // cámara de lado y un poco al frente, para ver el visor y la pantalla
    const fx = Math.sin(a.rotationY)
    const fz = Math.cos(a.rotationY)
    const back = a.roaming ? [3.2, 1.6, 3.2] : [fx * 2.8 + fz * 2.0, 1.4, fz * 2.8 - fx * 2.0]
    setGoal((g) => ({
      position: [x + back[0], 1.1 + back[1], z + back[2]],
      target: [x, 1.1, z],
      nonce: g.nonce + 1,
      follow: a.roaming ? a.id : undefined,
    }))
  }, [])

  const selectStation = useCallback((id: string) => {
    const s = STATIONS.find((x) => x.id === id)
    if (!s) return
    setSelection({ type: 'station', id })
    setPreset(null)
    const [x, , z] = s.position
    if (id === 'central') {
      setGoal((g) => ({ ...CAMERA_PRESETS.central, nonce: g.nonce + 1 }))
      return
    }
    // mirar el pod desde el lado abierto (hacia la mesa central)
    const dir = new THREE.Vector2(-Math.cos(s.facing), -Math.sin(s.facing))
    setGoal((g) => ({
      position: [x + dir.x * 7, 5.2, z + dir.y * 7],
      target: [x, 0.9, z],
      nonce: g.nonce + 1,
    }))
  }, [])

  return (
    <div className="relative h-full w-full font-sans text-slate-800">
      <Canvas
        shadows
        dpr={[1, 2]}
        camera={{ position: CAMERA_PRESETS.overview.position, fov: 42, near: 0.1, far: 200 }}
        gl={{ antialias: true, toneMapping: THREE.ACESFilmicToneMapping }}
      >
        <Suspense fallback={null}>
          <Experience
            estados={mesa.porAgente}
            goal={goal}
            selection={selection}
            onSelectAgent={selectAgent}
            onSelectStation={selectStation}
            onClear={() => setSelection(null)}
          />
        </Suspense>
      </Canvas>

      <Hud preset={preset} onPreset={goPreset} selection={selection} onSelectAgent={selectAgent} mesa={mesa} />
      <SidePanel selection={selection} estados={mesa.porAgente} resumen={mesa.resumen} lineas={mesa.lineas}
                 onClose={() => setSelection(null)} onSelectAgent={selectAgent} />
    </div>
  )
}
