import { useEffect, useRef } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import { ContactShadows, Environment, Lightformer, OrbitControls } from '@react-three/drei'
import { Bloom, EffectComposer, ToneMapping, Vignette } from '@react-three/postprocessing'
import { ToneMappingMode } from 'postprocessing'
import * as THREE from 'three'
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib'
import { Office } from './Office'
import { FloorCircuits } from './FloorCircuits'
import { WorkPod } from './WorkPod'
import { CentralTable } from './CentralTable'
import { Robot } from './Robot'
import { AGENTS, STATIONS, agentPositionAt, type AgentStatus } from '../../data/office'

export interface CameraGoal {
  position: [number, number, number]
  target: [number, number, number]
  /** cambia en cada petición para reiniciar la animación */
  nonce: number
  /** id de agente a seguir (los que se desplazan) */
  follow?: string
}

interface Props {
  /** estado real de cada agente según la Mesa; lo que no llegue se queda como está */
  estados: Record<string, AgentStatus>
  goal: CameraGoal
  selection: { type: 'agent' | 'station'; id: string } | null
  onSelectAgent: (id: string) => void
  onSelectStation: (id: string) => void
  onClear: () => void
}

export function Experience({ estados, goal, selection, onSelectAgent, onSelectStation, onClear }: Props) {
  const pods = STATIONS.filter((s) => s.kind === 'pod')
  const central = STATIONS.find((s) => s.id === 'central')!

  return (
    <>
      <color attach="background" args={['#e9eef3']} />
      <fog attach="fog" args={['#e9eef3', 45, 90]} />

      <hemisphereLight args={['#ffffff', '#c3cfda', 0.72]} />
      <directionalLight
        position={[12, 22, 10]}
        intensity={1.15}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-24}
        shadow-camera-right={24}
        shadow-camera-top={18}
        shadow-camera-bottom={-18}
        shadow-bias={-0.0004}
      />
      <pointLight position={[0, 3.5, 1]} color="#67e8f9" intensity={18} distance={10} />
      <pointLight position={[-18, 3, 0]} color="#a78bfa" intensity={10} distance={14} />

      {/* reflejos suaves para el plástico brillante de los robots (sin descargar HDRIs) */}
      <Environment resolution={256} frames={1} environmentIntensity={0.45}>
        <Lightformer intensity={1} position={[0, 6, 0]} rotation={[Math.PI / 2, 0, 0]} scale={[20, 20, 1]} />
        <Lightformer intensity={1.2} color="#67e8f9" position={[-8, 2, 4]} scale={[6, 2, 1]} />
        <Lightformer intensity={1} color="#fbbf6a" position={[8, 2, -4]} scale={[6, 2, 1]} />
        <Lightformer intensity={0.8} position={[0, 2, 10]} scale={[16, 4, 1]} />
      </Environment>

      <group onPointerMissed={onClear}>
        <Office />
        <FloorCircuits />
        {pods.map((p, i) => (
          <WorkPod key={p.id} station={p} seed={i + 1} selected={selection?.type === 'station' && selection.id === p.id} onSelect={onSelectStation} />
        ))}
        <CentralTable position={central.position} selected={selection?.type === 'station' && selection.id === 'central'} onSelect={onSelectStation} />
        {AGENTS.map((a) => (
          <Robot
            key={a.id}
            agent={estados[a.id] ? { ...a, status: estados[a.id] } : a}
            selected={selection?.type === 'agent' && selection.id === a.id}
            onSelect={onSelectAgent}
          />
        ))}
      </group>

      <ContactShadows position={[0, 0.01, 0]} scale={46} resolution={1024} far={3} blur={2.4} opacity={0.22} />

      <CameraRig goal={goal} />

      <EffectComposer multisampling={4}>
        <Bloom mipmapBlur luminanceThreshold={1.1} luminanceSmoothing={0.15} intensity={0.75} radius={0.65} />
        <Vignette offset={0.25} darkness={0.35} />
        <ToneMapping mode={ToneMappingMode.ACES_FILMIC} />
      </EffectComposer>
    </>
  )
}

/** OrbitControls + transición suave hacia los presets de cámara. */
function CameraRig({ goal }: { goal: CameraGoal }) {
  const controls = useRef<OrbitControlsImpl>(null)
  const camera = useThree((s) => s.camera)
  const animating = useRef(true)
  const tmpPos = useRef(new THREE.Vector3())
  const tmpTarget = useRef(new THREE.Vector3())
  const offset = useRef(new THREE.Vector3())

  useEffect(() => {
    animating.current = true
    if (goal.follow) {
      offset.current.set(goal.position[0] - goal.target[0], goal.position[1] - goal.target[1], goal.position[2] - goal.target[2])
    }
  }, [goal])

  useEffect(() => {
    const c = controls.current
    if (!c) return
    const stop = () => {
      animating.current = false
    }
    c.addEventListener('start', stop)
    return () => c.removeEventListener('start', stop)
  }, [])

  useFrame(({ clock }, dt) => {
    const c = controls.current
    if (!c || !animating.current) return
    let target = goal.target
    let position = goal.position
    if (goal.follow) {
      const agent = AGENTS.find((a) => a.id === goal.follow)
      if (agent) {
        const [x, , z] = agentPositionAt(agent, clock.getElapsedTime())
        target = [x, 1.1, z]
        position = [x + offset.current.x, 1.1 + offset.current.y, z + offset.current.z]
      }
    }
    const k = 1 - Math.pow(0.0025, dt)
    tmpPos.current.set(...position)
    tmpTarget.current.set(...target)
    camera.position.lerp(tmpPos.current, k)
    c.target.lerp(tmpTarget.current, k)
    c.update()
    if (!goal.follow && camera.position.distanceTo(tmpPos.current) < 0.02 && c.target.distanceTo(tmpTarget.current) < 0.02) {
      animating.current = false
    }
  })

  return (
    <OrbitControls
      ref={controls}
      makeDefault
      enableDamping
      dampingFactor={0.08}
      minDistance={3}
      maxDistance={48}
      maxPolarAngle={Math.PI / 2.08}
      target={[0, 0, -1]}
    />
  )
}
