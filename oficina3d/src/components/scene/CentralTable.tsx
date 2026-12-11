import { useMemo, useRef } from 'react'
import { useFrame, type ThreeEvent } from '@react-three/fiber'
import * as THREE from 'three'
import { rng } from '../../lib/textures'
import { PuzzlePiece } from './PuzzlePiece'
import { hdr } from '../../lib/hdr'

const tableMat = new THREE.MeshPhysicalMaterial({ color: '#f5f7f9', roughness: 0.3, clearcoat: 0.8 })
const baseMat = new THREE.MeshStandardMaterial({ color: '#dfe6ec', roughness: 0.5 })
const neon = new THREE.MeshBasicMaterial({ color: hdr('#22d3ee', 3), toneMapped: false })
const amber = new THREE.MeshBasicMaterial({ color: hdr('#fbbf6a', 3), toneMapped: false })

interface Props {
  position: [number, number, number]
  selected: boolean
  onSelect: (id: string) => void
}

export function CentralTable({ position, selected, onSelect }: Props) {
  const holo = useRef<THREE.Group>(null)
  const beam = useRef<THREE.MeshBasicMaterial>(null)

  const { nodes, lines } = useMemo(() => {
    const r = rng(11)
    const pts: THREE.Vector3[] = []
    for (let i = 0; i < 46; i++) {
      // puntos sobre una esfera achatada, en capas tipo red neuronal
      const layer = i % 4
      const a = r() * Math.PI * 2
      const rad = 0.35 + layer * 0.32
      pts.push(new THREE.Vector3(Math.cos(a) * rad, (r() - 0.5) * 1.1, Math.sin(a) * rad))
    }
    const segs: number[] = []
    pts.forEach((p, i) => {
      const near = pts
        .map((q, j) => ({ j, d: p.distanceTo(q) }))
        .filter((o) => o.j !== i)
        .sort((x, y) => x.d - y.d)
        .slice(0, 3)
      near.forEach(({ j }) => {
        if (j > i) segs.push(p.x, p.y, p.z, pts[j].x, pts[j].y, pts[j].z)
      })
    })
    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.Float32BufferAttribute(segs, 3))
    return { nodes: pts, lines: geo }
  }, [])

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime()
    if (holo.current) {
      holo.current.rotation.y = t * 0.18
      holo.current.position.y = 2.35 + Math.sin(t * 0.8) * 0.06
    }
    if (beam.current) beam.current.opacity = 0.1 + Math.sin(t * 2) * 0.03
  })

  const click = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation()
    onSelect('central')
  }

  return (
    <group position={position} onClick={click}>
      <mesh position={[0, 0.78, 0]} material={tableMat} castShadow receiveShadow>
        <cylinderGeometry args={[2.1, 2.1, 0.1, 96]} />
      </mesh>
      <mesh position={[0, 0.84, 0]} rotation={[-Math.PI / 2, 0, 0]} material={neon}>
        <ringGeometry args={[0.55, 0.62, 64]} />
      </mesh>
      <mesh position={[0, 0.84, 0]} rotation={[-Math.PI / 2, 0, 0]} material={neon}>
        <ringGeometry args={[1.98, 2.02, 96]} />
      </mesh>
      <mesh position={[0, 0.39, 0]} material={baseMat}>
        <cylinderGeometry args={[0.55, 0.8, 0.78, 48]} />
      </mesh>
      <mesh position={[0, 0.06, 0]} rotation={[-Math.PI / 2, 0, 0]} material={neon}>
        <ringGeometry args={[0.85, 0.9, 64]} />
      </mesh>

      {/* haz de proyección */}
      <mesh position={[0, 1.55, 0]}>
        <cylinderGeometry args={[1.25, 0.55, 1.4, 48, 1, true]} />
        <meshBasicMaterial ref={beam} color="#5ee7ff" transparent opacity={0.1} side={THREE.DoubleSide} depthWrite={false} toneMapped={false} />
      </mesh>

      {/* holograma de red neuronal */}
      <group ref={holo} position={[0, 2.35, 0]}>
        {nodes.map((p, i) => (
          <mesh key={i} position={p} material={i % 7 === 0 ? amber : neon}>
            <sphereGeometry args={[i % 7 === 0 ? 0.06 : 0.04, 12, 12]} />
          </mesh>
        ))}
        <lineSegments geometry={lines}>
          <lineBasicMaterial color="#67e8f9" transparent opacity={0.55} toneMapped={false} />
        </lineSegments>
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[1.45, 0.008, 8, 120]} />
          <meshBasicMaterial color="#67e8f9" transparent opacity={0.6} toneMapped={false} />
        </mesh>
      </group>

      <PuzzlePiece color="#3b82f6" position={[-1.2, 1.35, 0.4]} scale={0.6} float />
      <PuzzlePiece color="#22c55e" position={[1.1, 1.3, -0.5]} scale={0.55} float spin={-0.4} />

      {selected && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, 0]} material={neon}>
          <ringGeometry args={[4.2, 4.3, 128]} />
        </mesh>
      )}
    </group>
  )
}
