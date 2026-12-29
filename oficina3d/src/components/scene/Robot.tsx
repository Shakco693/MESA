import { useMemo, useRef, useState } from 'react'
import { useFrame, type ThreeEvent } from '@react-three/fiber'
import * as THREE from 'three'
import { PuzzlePiece } from './PuzzlePiece'
import { hdr } from '../../lib/hdr'
import { PIECE_COLORS, STATUS_META, agentPositionAt, type Agent } from '../../data/office'

const white = new THREE.MeshPhysicalMaterial({ color: '#f4f7fa', roughness: 0.28, clearcoat: 1, clearcoatRoughness: 0.15 })
const grey = new THREE.MeshStandardMaterial({ color: '#9aa7b3', roughness: 0.45, metalness: 0.3 })
const dark = new THREE.MeshStandardMaterial({ color: '#3a4652', roughness: 0.5, metalness: 0.4 })
const visor = new THREE.MeshPhysicalMaterial({ color: '#05080c', roughness: 0.08, clearcoat: 1, clearcoatRoughness: 0.05 })

// Cuerpo con forma de huevo (perfil girado)
const bodyGeometry = (() => {
  const pts: THREE.Vector2[] = []
  for (let i = 0; i <= 20; i++) {
    const t = i / 20
    const y = t * 0.56
    const r = 0.06 + Math.sin(Math.PI * (0.15 + t * 0.85)) * 0.24 * (1 - t * 0.25)
    pts.push(new THREE.Vector2(r, y))
  }
  return new THREE.LatheGeometry(pts, 40)
})()

// Visor: parche frontal de esfera
const visorGeometry = new THREE.SphereGeometry(0.362, 48, 32, Math.PI / 2 - 0.95, 1.9, Math.PI / 2 - 0.6, 1.15)

interface Props {
  agent: Agent
  selected: boolean
  onSelect: (id: string) => void
}

export function Robot({ agent, selected, onSelect }: Props) {
  const root = useRef<THREE.Group>(null)
  const hover = useRef<THREE.Group>(null)
  const eyes = useRef<THREE.Group>(null)
  const ring = useRef<THREE.Mesh>(null)
  const [hovered, setHovered] = useState(false)
  const statusColor = STATUS_META[agent.status].color

  const glow = useMemo(
    () => new THREE.MeshBasicMaterial({ color: hdr(statusColor, 4), toneMapped: false }),
    [statusColor],
  )
  const glowSoft = useMemo(
    () => new THREE.MeshBasicMaterial({ color: statusColor, transparent: true, opacity: 0.35, toneMapped: false, depthWrite: false }),
    [statusColor],
  )

  const seed = useMemo(() => agent.id.split('').reduce((a, c) => a + c.charCodeAt(0), 0), [agent.id])

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime()
    if (root.current && agent.roaming) {
      const [x, , z] = agentPositionAt(agent, t)
      const a = agent.roaming.phase + t * agent.roaming.speed
      root.current.position.set(x, 0, z)
      // tangente al círculo
      root.current.rotation.y = Math.atan2(-Math.sin(a), Math.cos(a))
    }
    if (hover.current) {
      hover.current.position.y = (agent.seated ? 0.62 : 0.5) + Math.sin(t * 1.6 + seed) * 0.05
      hover.current.rotation.z = Math.sin(t * 0.9 + seed) * 0.03
    }
    if (eyes.current) {
      // parpadeo de vez en cuando; los que esperan input parpadean rápido
      const period = agent.status === 'waiting' || agent.status === 'error' ? 0.9 : 4 + (seed % 3)
      const phase = (t + seed * 0.37) % period
      eyes.current.scale.y = phase < 0.12 ? 0.15 : 1
    }
    if (ring.current) {
      const s = 1 + Math.sin(t * 3) * 0.06
      ring.current.scale.set(s, s, s)
    }
  })

  const handleClick = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation()
    onSelect(agent.id)
  }

  const highlight = selected || hovered

  return (
    <group ref={root} position={agent.position} rotation={[0, agent.rotationY, 0]} scale={1.15}>
      {agent.seated && <Chair />}

      {/* halo en el suelo */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.015, 0]} material={glowSoft}>
        <circleGeometry args={[0.42, 40]} />
      </mesh>
      {highlight && (
        <mesh ref={ring} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, 0]} material={glow}>
          <ringGeometry args={[0.62, 0.7, 48]} />
        </mesh>
      )}

      <group
        ref={hover}
        onClick={handleClick}
        onPointerOver={(e) => {
          e.stopPropagation()
          setHovered(true)
          document.body.style.cursor = 'pointer'
        }}
        onPointerOut={() => {
          setHovered(false)
          document.body.style.cursor = 'auto'
        }}
      >
        {/* propulsor */}
        <mesh position={[0, -0.02, 0]} material={dark}>
          <cylinderGeometry args={[0.1, 0.14, 0.06, 24]} />
        </mesh>
        <mesh position={[0, -0.056, 0]} rotation={[Math.PI / 2, 0, 0]} material={glow}>
          <circleGeometry args={[0.09, 24]} />
        </mesh>
        <mesh position={[0, -0.25, 0]} material={glowSoft}>
          <coneGeometry args={[0.16, 0.38, 24, 1, true]} />
        </mesh>

        {/* cuerpo */}
        <mesh geometry={bodyGeometry} material={white} castShadow />
        <mesh position={[0, 0.17, 0]} rotation={[Math.PI / 2, 0, 0]} material={grey}>
          <torusGeometry args={[0.285, 0.022, 12, 40]} />
        </mesh>
        <mesh position={[0, 0.34, 0.25]} material={glow}>
          <sphereGeometry args={[0.035, 16, 16]} />
        </mesh>

        {/* brazos */}
        {[-1, 1].map((side) => (
          <group key={side} position={[side * 0.3, 0.38, 0.02]} rotation={[agent.piece ? -1.1 : -0.5, 0, side * 0.25]}>
            <mesh position={[0, -0.13, 0]} material={grey} castShadow>
              <capsuleGeometry args={[0.045, 0.18, 8, 12]} />
            </mesh>
            <mesh position={[0, -0.27, 0]} material={dark}>
              <sphereGeometry args={[0.055, 16, 16]} />
            </mesh>
          </group>
        ))}

        {/* cabeza */}
        <group position={[0, 0.86, 0]}>
          <mesh scale={[1, 0.86, 0.92]} material={white} castShadow>
            <sphereGeometry args={[0.36, 48, 32]} />
          </mesh>
          <mesh geometry={visorGeometry} scale={[1.01, 0.87, 0.93]} material={visor} />
          <group ref={eyes} position={[0, 0.01, 0.335]}>
            {[-0.1, 0.1].map((x) => (
              <mesh key={x} position={[x, 0, 0]} material={glow}>
                <capsuleGeometry args={[0.038, 0.06, 8, 16]} />
              </mesh>
            ))}
          </group>
          {[-1, 1].map((side) => (
            <group key={side} position={[side * 0.345, 0, 0]} rotation={[0, side * Math.PI / 2, 0]}>
              <mesh material={grey}>
                <cylinderGeometry args={[0.085, 0.085, 0.05, 32]} />
              </mesh>
              <mesh position={[0, 0.03, 0]} rotation={[Math.PI / 2, 0, 0]} material={glow}>
                <torusGeometry args={[0.065, 0.014, 12, 32]} />
              </mesh>
            </group>
          ))}
        </group>

        {agent.piece && (
          <PuzzlePiece color={PIECE_COLORS[agent.piece]} position={[0, 0.3, 0.42]} scale={0.55} spin={0.6} />
        )}
      </group>
    </group>
  )
}

const chairWhite = new THREE.MeshStandardMaterial({ color: '#f1f4f7', roughness: 0.55 })
const chairGrey = new THREE.MeshStandardMaterial({ color: '#b8c3cd', roughness: 0.5, metalness: 0.2 })
const chairDark = new THREE.MeshStandardMaterial({ color: '#4b5866', roughness: 0.6, metalness: 0.3 })

function Chair() {
  return (
    <group position={[0, 0, -0.18]}>
      <mesh position={[0, 0.48, 0]} material={chairWhite} castShadow>
        <boxGeometry args={[0.6, 0.08, 0.56]} />
      </mesh>
      <mesh position={[0, 0.86, -0.3]} rotation={[-0.12, 0, 0]} material={chairWhite} castShadow>
        <boxGeometry args={[0.58, 0.62, 0.07]} />
      </mesh>
      <mesh position={[0, 0.25, 0]} material={chairGrey}>
        <cylinderGeometry args={[0.035, 0.035, 0.42, 12]} />
      </mesh>
      {[0, 1, 2, 3, 4].map((i) => (
        <group key={i} rotation={[0, (i / 5) * Math.PI * 2, 0]}>
          <mesh position={[0.18, 0.05, 0]} rotation={[0, 0, 0.12]} material={chairGrey}>
            <boxGeometry args={[0.36, 0.035, 0.05]} />
          </mesh>
          <mesh position={[0.36, 0.03, 0]} material={chairDark}>
            <sphereGeometry args={[0.035, 10, 10]} />
          </mesh>
        </group>
      ))}
    </group>
  )
}
