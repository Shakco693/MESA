import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'

// Pieza de rompecabezas: cuadrado con dos pestañas y una muesca
const puzzleGeometry = (() => {
  const s = new THREE.Shape()
  const k = 0.17 // radio de pestaña
  s.moveTo(-0.5, -0.5)
  s.lineTo(-0.12 - 0.05, -0.5)
  s.absarc(0, -0.5, k, Math.PI, 0, false) // muesca abajo (hacia adentro)
  s.lineTo(0.5, -0.5)
  s.lineTo(0.5, -0.17)
  s.absarc(0.5 + 0.12, 0, k, -Math.PI * 0.75, Math.PI * 0.75, false) // pestaña derecha
  s.lineTo(0.5, 0.5)
  s.lineTo(0.17, 0.5)
  s.absarc(0, 0.5 + 0.12, k, -Math.PI * 0.25, Math.PI * 1.25, false) // pestaña arriba
  s.lineTo(-0.5, 0.5)
  s.lineTo(-0.5, -0.5)
  const g = new THREE.ExtrudeGeometry(s, { depth: 0.22, bevelEnabled: true, bevelThickness: 0.06, bevelSize: 0.05, bevelSegments: 4, curveSegments: 24 })
  g.center()
  return g
})()

interface Props {
  color: string
  position?: [number, number, number]
  scale?: number
  spin?: number
  float?: boolean
}

export function PuzzlePiece({ color, position = [0, 0, 0], scale = 1, spin = 0.3, float = false }: Props) {
  const ref = useRef<THREE.Mesh>(null)
  const material = useMemo(
    () => new THREE.MeshPhysicalMaterial({ color, roughness: 0.25, clearcoat: 1, clearcoatRoughness: 0.2, emissive: color, emissiveIntensity: 0.12 }),
    [color],
  )
  const offset = useMemo(() => Math.random() * 10, [])

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime() + offset
    if (!ref.current) return
    ref.current.rotation.y = t * spin
    ref.current.rotation.x = Math.sin(t * 0.7) * 0.35
    if (float) ref.current.position.y = position[1] + Math.sin(t * 1.1) * 0.15
  })

  return <mesh ref={ref} geometry={puzzleGeometry} material={material} position={position} scale={scale * 0.32} castShadow />
}
