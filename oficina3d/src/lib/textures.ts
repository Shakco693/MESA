import * as THREE from 'three'

/** Generador pseudoaleatorio determinista para que las texturas no cambien entre recargas. */
export function rng(seed: number) {
  let s = seed % 2147483647
  if (s <= 0) s += 2147483646
  return () => (s = (s * 16807) % 2147483647) / 2147483647
}

const cache = new Map<string, THREE.CanvasTexture>()

function make(key: string, w: number, h: number, draw: (ctx: CanvasRenderingContext2D) => void) {
  const hit = cache.get(key)
  if (hit) return hit
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d')!
  draw(ctx)
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.anisotropy = 8
  cache.set(key, tex)
  return tex
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath()
  ctx.roundRect(x, y, w, h, r)
}

// Texto decorativo de los hologramas: guiños al código real de la Mesa (mesa/consenso.py,
// mesa/risk.py). No se muestra ningún número: lo que es dato va en el HUD, leído del servicio.
const CODE = [
  'votos = consenso.reunir(agentes)',
  'if favor - contra < margen:',
  '    return ESPERAR',
  'sl, tp = 2.5 * atr, 4.5 * atr',
  'if sl_demasiado_cerca(sl, spread):',
  '    veto("SL < 4 spreads")',
  'if dist_ema50 > 2.5 * atr:',
  '    veto("no se persigue el precio")',
  'lote = riesgo.tamano(equity, sl)',
  'orden = broker.enviar(simbolo, lado)',
  'bitacora.evento(rol, "listo")',
]

/** Panel holográfico con código y una mini gráfica. */
export function holoTexture(seed: number, kind: 'code' | 'chart' | 'mixed' = 'mixed') {
  return make(`holo-${seed}-${kind}`, 512, 320, (ctx) => {
    const r = rng(seed)
    ctx.clearRect(0, 0, 512, 320)
    roundRect(ctx, 4, 4, 504, 312, 22)
    ctx.fillStyle = 'rgba(110, 210, 245, 0.34)'
    ctx.fill()
    ctx.lineWidth = 4
    ctx.strokeStyle = 'rgba(120, 230, 255, 0.85)'
    ctx.stroke()
    ctx.fillStyle = 'rgba(225, 252, 255, 1)'
    ctx.font = '600 18px "JetBrains Mono", ui-monospace, monospace'
    if (kind !== 'chart') {
      const lines = kind === 'code' ? 11 : 6
      for (let i = 0; i < lines; i++) {
        const line = CODE[Math.floor(r() * CODE.length)]
        ctx.globalAlpha = 0.65 + r() * 0.35
        ctx.fillText(line, 26 + (line.startsWith('  ') ? 18 : 0), 42 + i * 25)
      }
      ctx.globalAlpha = 1
    }
    if (kind !== 'code') {
      const top = kind === 'chart' ? 40 : 190
      const h = kind === 'chart' ? 230 : 100
      ctx.strokeStyle = 'rgba(120, 230, 255, 0.35)'
      ctx.lineWidth = 1
      for (let g = 0; g < 4; g++) {
        ctx.beginPath()
        ctx.moveTo(26, top + (g * h) / 3)
        ctx.lineTo(486, top + (g * h) / 3)
        ctx.stroke()
      }
      ctx.beginPath()
      let y = top + h * 0.6
      for (let x = 26; x <= 486; x += 20) {
        y = Math.min(top + h - 6, Math.max(top + 6, y + (r() - 0.55) * 34))
        if (x === 26) ctx.moveTo(x, y)
        else ctx.lineTo(x, y)
      }
      ctx.strokeStyle = 'rgba(80, 230, 255, 1)'
      ctx.lineWidth = 4
      ctx.stroke()
      for (let b = 0; b < 8; b++) {
        const bh = 10 + r() * 40
        ctx.fillStyle = b % 3 === 0 ? 'rgba(251, 191, 106, 0.9)' : 'rgba(80, 230, 255, 0.8)'
        ctx.fillRect(330 + b * 19, top - 16 - bh + 50 - (kind === 'chart' ? 0 : 40), 12, bh)
      }
    }
  })
}

/** Señalética con texto luminoso. */
export function signTexture(text: string, accent = '#22d3ee') {
  return make(`sign-${text}-${accent}`, 1024, 160, (ctx) => {
    ctx.clearRect(0, 0, 1024, 160)
    roundRect(ctx, 6, 6, 1012, 148, 40)
    ctx.fillStyle = 'rgba(255,255,255,0.92)'
    ctx.fill()
    ctx.lineWidth = 6
    ctx.strokeStyle = accent
    ctx.stroke()
    ctx.fillStyle = '#16324a'
    ctx.font = '700 64px Inter, ui-sans-serif, system-ui, sans-serif'
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(text, 512, 84)
  })
}

/** Horizonte urbano al atardecer para los ventanales. */
export function skylineTexture() {
  return make('skyline', 2048, 768, (ctx) => {
    const g = ctx.createLinearGradient(0, 0, 0, 768)
    g.addColorStop(0, '#0b1636')
    g.addColorStop(0.45, '#2b2a6b')
    g.addColorStop(0.72, '#7a4b9a')
    g.addColorStop(0.86, '#f08a6a')
    g.addColorStop(1, '#ffc58a')
    ctx.fillStyle = g
    ctx.fillRect(0, 0, 2048, 768)
    const r = rng(7)
    for (let layer = 0; layer < 2; layer++) {
      let x = 0
      while (x < 2048) {
        const w = 40 + r() * 110
        const h = (layer === 0 ? 180 : 260) + r() * (layer === 0 ? 260 : 380)
        const top = 768 - h
        ctx.fillStyle = layer === 0 ? '#2a2c5c' : '#141834'
        ctx.fillRect(x, top, w, h)
        if (r() > 0.6) {
          ctx.fillRect(x + w / 2 - 2, top - 60, 4, 60)
        }
        for (let wy = top + 14; wy < 760; wy += 18) {
          for (let wx = x + 8; wx < x + w - 8; wx += 14) {
            if (r() > (layer === 0 ? 0.75 : 0.62)) {
              ctx.fillStyle = r() > 0.8 ? 'rgba(120,220,255,0.9)' : 'rgba(255,214,150,0.85)'
              ctx.fillRect(wx, wy, 6, 8)
            }
          }
        }
        x += w + 4 + r() * 18
      }
    }
  })
}

/** Follaje para los jardines verticales. */
export function foliageTexture() {
  return make('foliage', 512, 1024, (ctx) => {
    ctx.fillStyle = '#1f4d2b'
    ctx.fillRect(0, 0, 512, 1024)
    const r = rng(42)
    const greens = ['#2f7a3d', '#3c9449', '#4fae55', '#68c06a', '#2a6a35', '#7fd07a']
    for (let i = 0; i < 2600; i++) {
      ctx.fillStyle = greens[Math.floor(r() * greens.length)]
      ctx.beginPath()
      const x = r() * 512
      const y = r() * 1024
      ctx.ellipse(x, y, 6 + r() * 14, 3 + r() * 7, r() * Math.PI, 0, Math.PI * 2)
      ctx.fill()
    }
  })
}

/** Pantalla de métricas para los paneles traseros. */
export function metricsTexture(seed: number, title: string) {
  return make(`metrics-${seed}-${title}`, 768, 432, (ctx) => {
    const r = rng(seed)
    ctx.fillStyle = '#0d1a26'
    ctx.fillRect(0, 0, 768, 432)
    ctx.fillStyle = '#7fe7ff'
    ctx.font = '700 28px Inter, ui-sans-serif, system-ui, sans-serif'
    ctx.fillText(title, 28, 46)
    // Tarjetas decorativas: etiquetas sí, cifras NO. Una pantalla de pared con números inventados
    // junto a un panel de cuenta real es justo lo que no debe pasar aquí; las cifras van en el HUD.
    const cards = ['Consenso', 'Riesgo', 'Ejecución']
    cards.forEach((c, i) => {
      const x = 28 + i * 240
      ctx.fillStyle = 'rgba(34, 211, 238, 0.12)'
      ctx.beginPath()
      ctx.roundRect(x, 70, 220, 96, 14)
      ctx.fill()
      ctx.fillStyle = '#9fb7c9'
      ctx.font = '500 18px Inter, sans-serif'
      ctx.fillText(c, x + 16, 100)
      // barras abstractas en lugar de un número
      for (let b = 0; b < 5; b++) {
        const h = 8 + r() * 34
        ctx.fillStyle = i === 2 ? 'rgba(251, 191, 106, 0.8)' : 'rgba(230, 247, 255, 0.75)'
        ctx.fillRect(x + 16 + b * 20, 150 - h, 12, h)
      }
    })
    ctx.strokeStyle = '#22d3ee'
    ctx.lineWidth = 4
    ctx.beginPath()
    let y = 330
    for (let x = 28; x <= 740; x += 24) {
      y = Math.min(410, Math.max(200, y + (r() - 0.5) * 50))
      if (x === 28) ctx.moveTo(x, y)
      else ctx.lineTo(x, y)
    }
    ctx.stroke()
  })
}
