import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { RoundedBox } from '@react-three/drei'
import * as THREE from 'three'
import { foliageTexture, metricsTexture, signTexture, skylineTexture } from '../../lib/textures'
import { hdr } from '../../lib/hdr'
import { PuzzlePiece } from './PuzzlePiece'

const W = 44
const D = 32
const H = 5.2

const wallMat = new THREE.MeshStandardMaterial({ color: '#f2f4f6', roughness: 0.85 })
const trimMat = new THREE.MeshStandardMaterial({ color: '#e3e8ed', roughness: 0.7 })
const white = new THREE.MeshPhysicalMaterial({ color: '#f7f9fb', roughness: 0.35, clearcoat: 0.5 })
const neon = new THREE.MeshBasicMaterial({ color: hdr('#22d3ee', 2.6), toneMapped: false })
const warm = new THREE.MeshBasicMaterial({ color: hdr('#fbbf6a', 2.2), toneMapped: false })
const glass = new THREE.MeshPhysicalMaterial({
  color: '#dff4ff', roughness: 0.05, transmission: 0.5, transparent: true, opacity: 0.22, side: THREE.DoubleSide, depthWrite: false,
})
const potMat = new THREE.MeshStandardMaterial({ color: '#f4f6f8', roughness: 0.5 })
const leafMats = ['#2f8a45', '#3fa257', '#267a3c'].map((c) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.7 }))

function useTileTexture() {
  return useMemo(() => {
    const c = document.createElement('canvas')
    c.width = c.height = 256
    const ctx = c.getContext('2d')!
    ctx.fillStyle = '#dfe4e9'
    ctx.fillRect(0, 0, 256, 256)
    ctx.fillStyle = '#e8ecf0'
    ctx.fillRect(4, 4, 248, 248)
    const t = new THREE.CanvasTexture(c)
    t.wrapS = t.wrapT = THREE.RepeatWrapping
    t.repeat.set(W / 2, D / 2)
    t.colorSpace = THREE.SRGBColorSpace
    t.anisotropy = 8
    return t
  }, [])
}

export function Office() {
  const tiles = useTileTexture()
  return (
    <group>
      {/* suelo técnico */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[W, D]} />
        <meshStandardMaterial map={tiles} roughness={0.35} metalness={0.05} />
      </mesh>

      <Walls />
      <WindowWall />
      <Ceiling />
      <OpsBooth />
      <CollaborationHub />
      <GreenColumn position={[-5.8, 0, -11.5]} />
      <GreenColumn position={[5.8, 0, -11.5]} />
      <Lounge />

      {[
        [-19.6, -14.2], [-19.6, 13], [20.5, 13.5], [7.2, -14.4], [-7.4, -14.3], [20.4, -1], [-2.5, 13.8],
      ].map(([x, z], i) => (
        <Plant key={i} position={[x, 0, z]} scale={i % 2 ? 1.15 : 0.9} />
      ))}

      {/* piezas flotando en el aire */}
      <PuzzlePiece color="#3b82f6" position={[-6.5, 3.2, -1.5]} scale={0.9} float />
      <PuzzlePiece color="#fb923c" position={[-4.2, 2.6, 4.5]} scale={0.8} float spin={-0.35} />
      <PuzzlePiece color="#22c55e" position={[6.5, 3.4, 2.2]} scale={0.9} float />
      <PuzzlePiece color="#3b82f6" position={[4.2, 2.4, -5.5]} scale={0.7} float spin={0.5} />
      <PuzzlePiece color="#fb923c" position={[13.5, 3, 2]} scale={0.75} float />
    </group>
  )
}

function Walls() {
  return (
    <group>
      {/* muro trasero con banda curva superior */}
      <mesh position={[0, H / 2, -D / 2]} material={wallMat} receiveShadow>
        <planeGeometry args={[W, H]} />
      </mesh>
      <mesh position={[0, 0.06, -D / 2 + 0.05]} material={neon}>
        <boxGeometry args={[W, 0.04, 0.04]} />
      </mesh>
      {/* muro derecho */}
      <mesh position={[W / 2, H / 2, 0]} rotation={[0, -Math.PI / 2, 0]} material={wallMat} receiveShadow>
        <planeGeometry args={[D, H]} />
      </mesh>
      {/* esquina curva trasera derecha */}
      <mesh position={[W / 2 - 3, H / 2, -D / 2 + 3]} material={wallMat}>
        <cylinderGeometry args={[3, 3, H, 32, 1, true, 0, Math.PI / 2]} />
      </mesh>
    </group>
  )
}

function WindowWall() {
  const sky = skylineTexture()
  const x = -W / 2
  const mullions = Array.from({ length: 12 }, (_, i) => -D / 2 + 1 + i * ((D - 2) / 11))
  return (
    <group>
      {/* horizonte urbano */}
      <mesh position={[x - 9, 5, 0]} rotation={[0, Math.PI / 2, 0]}>
        <planeGeometry args={[70, 26]} />
        <meshBasicMaterial map={sky} toneMapped={false} />
      </mesh>
      <mesh position={[x, H / 2, 0]} rotation={[0, Math.PI / 2, 0]} material={glass}>
        <planeGeometry args={[D, H]} />
      </mesh>
      {mullions.map((z, i) => (
        <mesh key={i} position={[x + 0.05, H / 2, z]} material={white}>
          <boxGeometry args={[0.12, H, 0.14]} />
        </mesh>
      ))}
      <mesh position={[x + 0.2, 0.25, 0]} material={trimMat}>
        <boxGeometry args={[0.4, 0.5, D]} />
      </mesh>
      <mesh position={[x + 0.2, H - 0.15, 0]} material={trimMat}>
        <boxGeometry args={[0.5, 0.3, D]} />
      </mesh>
    </group>
  )
}

function Ceiling() {
  const group = useRef<THREE.Group>(null)
  // el techo se oculta cuando la cámara está por encima, para ver la oficina desde arriba
  useFrame(({ camera }) => {
    if (group.current) group.current.visible = camera.position.y < H - 0.2
  })
  const lights: [number, number][] = [[-10, -5], [-10, 6], [10, 6], [11, -4], [0, -8], [-16, 0], [16, 0]]
  return (
    <group ref={group}>
      <mesh position={[0, H, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <planeGeometry args={[W, D]} />
        <meshStandardMaterial color="#f4f6f8" roughness={0.9} />
      </mesh>
      <mesh position={[0, H - 0.05, 1]} rotation={[Math.PI / 2, 0, 0]} material={neon}>
        <torusGeometry args={[3.2, 0.06, 12, 96]} />
      </mesh>
      {lights.map(([lx, lz], i) => (
        <mesh key={i} position={[lx, H - 0.02, lz]} rotation={[Math.PI / 2, 0, 0]} material={i % 3 === 0 ? warm : neon}>
          <torusGeometry args={[1.1, 0.04, 8, 64]} />
        </mesh>
      ))}
    </group>
  )
}

function OpsBooth() {
  const sign = signTexture('MESA DE TRADING')
  const scr1 = metricsTexture(3, 'Ciclo de decisión')
  const scr2 = metricsTexture(9, 'Filtros de riesgo')
  const R = 3.6
  return (
    <group position={[0, 0, -12.2]}>
      <mesh position={[0, 1.8, 0]} receiveShadow>
        <cylinderGeometry args={[R, R, 3.6, 64, 1, true, Math.PI - 1.15, 2.3]} />
        <meshPhysicalMaterial color="#f5f7f9" roughness={0.4} clearcoat={0.4} side={THREE.DoubleSide} />
      </mesh>
      <mesh position={[0, 3.62, 0]} rotation={[-Math.PI / 2, 0, 0]} material={neon}>
        <ringGeometry args={[R - 0.05, R + 0.02, 64, 1, Math.PI / 2 - 1.15, 2.3]} />
      </mesh>
      <mesh position={[0, 3.05, -R + 0.25]}>
        <planeGeometry args={[3.4, 0.53]} />
        <meshBasicMaterial map={sign} transparent toneMapped={false} />
      </mesh>
      <mesh position={[-1.25, 1.75, -R + 0.45]} rotation={[0, 0.36, 0]}>
        <planeGeometry args={[2.1, 1.18]} />
        <meshBasicMaterial map={scr1} toneMapped={false} />
      </mesh>
      <mesh position={[1.25, 1.75, -R + 0.45]} rotation={[0, -0.36, 0]}>
        <planeGeometry args={[2.1, 1.18]} />
        <meshBasicMaterial map={scr2} toneMapped={false} />
      </mesh>
    </group>
  )
}

function CollaborationHub() {
  const sign = signTexture('PUESTO DEL ESCÉPTICO', '#fbbf6a')
  const screen = metricsTexture(21, 'Motivos para no operar')
  const x0 = 8.5
  const z0 = -8.8
  const w = W / 2 - x0
  const d = D / 2 + z0
  return (
    <group>
      {/* paredes de vidrio */}
      <mesh position={[x0 + w / 2, H / 2, z0]} material={glass}>
        <planeGeometry args={[w, H]} />
      </mesh>
      <mesh position={[x0, H / 2, z0 - d / 2]} rotation={[0, Math.PI / 2, 0]} material={glass}>
        <planeGeometry args={[d, H]} />
      </mesh>
      <mesh position={[x0, H / 2, z0]} material={white}>
        <boxGeometry args={[0.12, H, 0.12]} />
      </mesh>
      <mesh position={[x0 + w / 2, 0.04, z0]} material={warm}>
        <boxGeometry args={[w, 0.03, 0.05]} />
      </mesh>
      <mesh position={[x0 + w / 2 - 1, 3.9, z0 + 0.02]}>
        <planeGeometry args={[4.6, 0.72]} />
        <meshBasicMaterial map={sign} transparent toneMapped={false} />
      </mesh>
      {/* pantalla interior */}
      <mesh position={[x0 + w / 2, 2.3, -D / 2 + 0.03]}>
        <planeGeometry args={[4.2, 2.36]} />
        <meshBasicMaterial map={screen} toneMapped={false} />
      </mesh>
      {/* mesa de reuniones */}
      <RoundedBox args={[5.2, 0.1, 2]} radius={0.05} position={[x0 + w / 2, 0.76, z0 - d / 2]} castShadow>
        <meshPhysicalMaterial color="#f6f8fa" roughness={0.3} clearcoat={0.6} />
      </RoundedBox>
      <mesh position={[x0 + w / 2, 0.38, z0 - d / 2]} material={trimMat}>
        <boxGeometry args={[0.6, 0.76, 0.6]} />
      </mesh>
      {[-1.8, -0.6, 0.6, 1.8].flatMap((dx) =>
        [-1.4, 1.4].map((dz) => (
          <RoundedBox key={`${dx}${dz}`} args={[0.55, 0.9, 0.55]} radius={0.12} position={[x0 + w / 2 + dx, 0.45, z0 - d / 2 + dz]} castShadow>
            <meshStandardMaterial color="#e6ebf0" roughness={0.6} />
          </RoundedBox>
        )),
      )}
    </group>
  )
}

function GreenColumn({ position }: { position: [number, number, number] }) {
  const leaves = foliageTexture()
  return (
    <group position={position}>
      <mesh position={[0, H / 2, 0]} material={white} castShadow>
        <boxGeometry args={[1.8, H, 1.8]} />
      </mesh>
      <mesh position={[0, H / 2 - 0.2, 0.91]}>
        <planeGeometry args={[1.5, H - 0.9]} />
        <meshStandardMaterial map={leaves} roughness={0.9} />
      </mesh>
      <mesh position={[0.91, H / 2 - 0.2, 0]} rotation={[0, Math.PI / 2, 0]}>
        <planeGeometry args={[1.5, H - 0.9]} />
        <meshStandardMaterial map={leaves} roughness={0.9} />
      </mesh>
      <mesh position={[0, 0.03, 0]} rotation={[-Math.PI / 2, 0, 0]} material={neon}>
        <ringGeometry args={[1.35, 1.4, 4, 1, Math.PI / 4]} />
      </mesh>
    </group>
  )
}

function Lounge() {
  return (
    <group position={[-14, 0, -12.5]}>
      <RoundedBox args={[4, 0.45, 1.2]} radius={0.18} position={[0, 0.3, 0]} castShadow>
        <meshStandardMaterial color="#dfe6ec" roughness={0.8} />
      </RoundedBox>
      <RoundedBox args={[4, 0.8, 0.35]} radius={0.16} position={[0, 0.7, -0.5]} castShadow>
        <meshStandardMaterial color="#d3dce4" roughness={0.8} />
      </RoundedBox>
      <mesh position={[0, 0.35, 1.5]} castShadow>
        <cylinderGeometry args={[0.6, 0.6, 0.06, 40]} />
        <meshPhysicalMaterial color="#f6f8fa" roughness={0.3} clearcoat={0.6} />
      </mesh>
      <mesh position={[0, 0.17, 1.5]} material={trimMat}>
        <cylinderGeometry args={[0.08, 0.08, 0.34, 12]} />
      </mesh>
    </group>
  )
}

function Plant({ position, scale = 1 }: { position: [number, number, number]; scale?: number }) {
  const leaves = useMemo(() => {
    const out: { p: [number, number, number]; s: number; m: number }[] = []
    for (let i = 0; i < 9; i++) {
      const a = (i / 9) * Math.PI * 2
      out.push({ p: [Math.cos(a) * 0.22, 0.85 + (i % 3) * 0.22, Math.sin(a) * 0.22], s: 0.26 + (i % 3) * 0.05, m: i % 3 })
    }
    return out
  }, [])
  return (
    <group position={position} scale={scale}>
      <mesh position={[0, 0.3, 0]} material={potMat} castShadow>
        <cylinderGeometry args={[0.32, 0.25, 0.6, 32]} />
      </mesh>
      {leaves.map((l, i) => (
        <mesh key={i} position={l.p} material={leafMats[l.m]} castShadow>
          <icosahedronGeometry args={[l.s, 0]} />
        </mesh>
      ))}
    </group>
  )
}
