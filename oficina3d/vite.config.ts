import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// La vista se sirve desde el propio panel de la Mesa (http://127.0.0.1:8777/oficina/), así que se
// compila directamente dentro de mesa/static/ y las rutas de los assets cuelgan de /oficina/.
export default defineConfig({
  base: '/oficina/',
  build: {
    outDir: '../mesa/static/oficina',
    emptyOutDir: true,
  },
  plugins: [react(), tailwindcss()],
  // en desarrollo (npm run dev) las peticiones de datos van al servicio real
  server: {
    proxy: { '/api': 'http://127.0.0.1:8777' },
  },
})
