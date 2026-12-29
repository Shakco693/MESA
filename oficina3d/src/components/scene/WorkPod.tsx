import { useMemo } from 'react'
import * as THREE from 'three'
import type { ThreeEvent } from '@react-three/fiber'
import { holoTexture } from '../../lib/textures'
import { hdr } from '../../lib/hdr'
import type { Station } from '../../data/office'

const deskMat = new THREE.MeshPhysicalMaterial({ color: '#f6f8fa', roughness: 0.35, clearcoat: 0.6 })
const baseMat = new THREE.MeshStandardMaterial({ color: '#e4e9ee', roughness: 0.6 })
const glassMat = new THREE.MeshPhysicalMaterial({
  color: '#cfefff', roughness: 0.05, transmission: 0.6, transparent: true, opacity: 0.28, side: THREE.DoubleSide, depthWrite: false,
})
const neon = new THREE.MeshBasicMaterial({ color: hdr('#22d3ee', 3), toneMapped: false })
const keyboardMat = new THREE.MeshStandardMaterial({ color: '#2b3540', roughness: 0.6 })

const SPAN = (160 * Math.PI) / 180
const R_IN = 2.75
const R_OUT = 3.55

function arcShape(phi1: number, phi2: number, rIn: number, rOut: number) {
  const s = new THREE.Shape()
  const steps = 48
  for (let i = 0; i <= steps; i++) {
    const p = phi1 + ((phi2 - phi1) * i) / steps
    const x = Math.cos(p) * rOut
    const y = -Math.sin(p) * rOut
    if (i === 0) s.moveTo(x, y)
    else s.lineTo(x, y)
  }
  for (let i = steps; i >= 0; i--) {
    const p = phi1 + ((phi2 - phi1) * i) / steps
    s.lineTo(Math.cos(p) * rIn, -Math.sin(p) * rIn)
  }
  return s
}

interface Props {
  station: Station
  selected: boolean
  onSelect: (id: string) => void
  seed: number
}

export function WorkPod({ station, selected, onSelect, seed }: Props) {
  const phi1 = station.facing - SPAN / 2
  const phi2 = station.facing + SPAN / 2

  const deskGeo = useMemo(() => {
    const g = new THREE.ExtrudeGeometry(arcShape(phi1, phi2, R_IN, R_OUT), { depth: 0.07, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.02, bevelSegments: 3 })
    g.rotateX(-Math.PI / 2)
    return g
  }, [phi1, phi2])

  const screens = useMemo(
    () =>
      [-55, 0, 55].map((d, i) => {
        const p = station.facing + (d * Math.PI) / 180
        return {
          key: i,
          position: [Math.cos(p) * (R_OUT + 0.05), 1.55, Math.sin(p) * (R_OUT + 0.05)] as [number, number, number],
          rotationY: Math.atan2(-Math.cos(p), -Math.sin(p)),
          texture: holoTexture(seed * 10 + i, i === 1 ? 'chart' : i === 0 ? 'code' : 'mixed'),
        }
      }),
    [station.facing, seed],
  )

  const keyboards = [-42, 0, 42].map((d) => {
    const p = station.facing + (d * Math.PI) / 180
    return { p, pos: [Math.cos(p) * 3.0, 0.83, Math.sin(p) * 3.0] as [number, number, number] }
  })

  const click = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation()
    onSelect(station.id)
  }

  return (
    <group position={station.position} onClick={click}>
      <mesh geometry={deskGeo} position={[0, 0.74, 0]} material={deskMat} castShadow receiveShadow />
      {/* borde luminoso del escritorio */}
      <group rotation={[0, -phi2, 0]} position={[0, 0.8, 0]}>
        <mesh rotation={[-Math.PI / 2, 0, 0]} material={neon}>
          <torusGeometry args={[R_IN - 0.02, 0.018, 8, 96, SPAN]} />
        </mesh>
      </group>
      {/* pedestales */}
      {[phi1 + 0.15, station.facing, phi2 - 0.15].map((p, i) => (
        <mesh key={i} position={[Math.cos(p) * 3.15, 0.37, Math.sin(p) * 3.15]} rotation={[0, Math.atan2(Math.cos(p), Math.sin(p)), 0]} material={baseMat} castShadow>
          <boxGeometry args={[0.08, 0.74, 0.6]} />
        </mesh>
      ))}
      {/* separador de vidrio curvo */}
      <mesh position={[0, 1.2, 0]} material={glassMat}>
        <cylinderGeometry args={[R_OUT + 0.08, R_OUT + 0.08, 0.85, 64, 1, true, Math.PI / 2 - phi2, SPAN]} />
      </mesh>
      {/* pantallas holográficas */}
      {screens.map((s) => (
        <mesh key={s.key} position={s.position} rotation={[0, s.rotationY, 0]}>
          <planeGeometry args={[1.7, 1.06]} />
          <meshBasicMaterial map={s.texture} color={hdr('#ffffff', 1.6)} transparent side={THREE.DoubleSide} toneMapped={false} depthWrite={false} />
        </mesh>
      ))}
      {/* teclados */}
      {keyboards.map((k, i) => (
        <mesh key={i} position={k.pos} rotation={[0, Math.atan2(Math.cos(k.p), Math.sin(k.p)), 0]} material={keyboardMat}>
          <boxGeometry args={[0.55, 0.02, 0.18]} />
        </mesh>
      ))}
      {/* anillo de selección */}
      {selected && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.02, 0]} material={neon}>
          <ringGeometry args={[3.9, 4.0, 96]} />
        </mesh>
      )}
    </group>
  )
}
