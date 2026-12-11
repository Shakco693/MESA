import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { STATIONS } from '../../data/office'
import { hdr } from '../../lib/hdr'

type P = [number, number]

/** Rutas en "L" desde cada estación hacia la mesa central, como pistas de un circuito. */
function buildPaths(): P[][] {
  const c = STATIONS.find((s) => s.id === 'central')!.position
  const paths: P[][] = []
  for (const s of STATIONS.filter((x) => x.kind === 'pod')) {
    const [px, , pz] = s.position
    const side = Math.sign(px)
    const sx = px - Math.cos(s.facing) * 0.9
    const sz = pz - Math.sin(s.facing) * 0.9
    const lane = side * 3.4
    paths.push([[sx, sz], [lane, sz], [lane, c[2]], [side * 2.3, c[2]]])
    // ramal secundario más delgado
    paths.push([[sx, sz + 0.5 * Math.sign(c[2] - sz)], [lane + side * 0.6, sz + 0.5 * Math.sign(c[2] - sz)], [lane + side * 0.6, c[2] + 0.7], [side * 2.2, c[2] + 0.7]])
  }
  // hacia la cabina de operaciones y el hub
  paths.push([[c[0], c[2] - 2.3], [0, -8.4]])
  paths.push([[0.8, c[2] - 2.2], [0.8, -6], [8, -6], [8, -8.5]])
  return paths
}

export function FloorCircuits() {
  const paths = useMemo(buildPaths, [])
  const lineMat = useMemo(() => new THREE.MeshBasicMaterial({ color: hdr('#22d3ee', 2.6), toneMapped: false, transparent: true, opacity: 0.8 }), [])
  const dotMat = useMemo(() => new THREE.MeshBasicMaterial({ color: hdr('#a5f3fc', 5), toneMapped: false }), [])

  const segments = useMemo(() => {
    const out: { pos: [number, number, number]; len: number; rot: number; w: number }[] = []
    paths.forEach((path, pi) => {
      const w = pi % 2 === 1 ? 0.05 : 0.09
      for (let i = 0; i < path.length - 1; i++) {
        const [ax, az] = path[i]
        const [bx, bz] = path[i + 1]
        const len = Math.hypot(bx - ax, bz - az)
        out.push({ pos: [(ax + bx) / 2, 0.012, (az + bz) / 2], len: len + w, rot: Math.atan2(bx - ax, bz - az), w })
      }
    })
    return out
  }, [paths])

  // longitudes acumuladas para mover los pulsos a lo largo de cada ruta
  const routes = useMemo(
    () =>
      paths.map((path) => {
        const cum = [0]
        for (let i = 1; i < path.length; i++) cum.push(cum[i - 1] + Math.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1]))
        return { path, cum, total: cum[cum.length - 1] }
      }),
    [paths],
  )

  const dots = useRef<(THREE.Mesh | null)[]>([])

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime()
    lineMat.opacity = 0.55 + Math.sin(t * 2.2) * 0.25
    routes.forEach((r, i) => {
      const mesh = dots.current[i]
      if (!mesh) return
      const d = ((t * 2.2 + i * 1.7) % (r.total + 2)) - 1
      const dist = Math.max(0, Math.min(r.total, d))
      let k = 1
      while (k < r.cum.length - 1 && r.cum[k] < dist) k++
      const f = (dist - r.cum[k - 1]) / Math.max(0.0001, r.cum[k] - r.cum[k - 1])
      const [ax, az] = r.path[k - 1]
      const [bx, bz] = r.path[k]
      mesh.position.set(ax + (bx - ax) * f, 0.03, az + (bz - az) * f)
      mesh.visible = d > 0 && d < r.total
    })
  })

  return (
    <group>
      {segments.map((s, i) => (
        <mesh key={i} position={s.pos} rotation={[-Math.PI / 2, 0, s.rot]} material={lineMat}>
          <planeGeometry args={[s.w, s.len]} />
        </mesh>
      ))}
      {routes.map((_, i) => (
        <mesh key={i} ref={(m) => { dots.current[i] = m }} material={dotMat}>
          <sphereGeometry args={[0.07, 12, 12]} />
        </mesh>
      ))}
    </group>
  )
}
