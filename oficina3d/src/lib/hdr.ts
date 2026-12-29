import * as THREE from 'three'

/** Color "más brillante que blanco" para que el Bloom lo haga resplandecer. */
export function hdr(hex: string, k = 3) {
  return new THREE.Color(hex).multiplyScalar(k)
}
