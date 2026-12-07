import tailwind from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const backendPort = Number(process.env.SANVIC_BACKEND_PORT ?? '8000')
if (!Number.isInteger(backendPort) || backendPort < 1 || backendPort > 65535) {
  throw new Error('SANVIC_BACKEND_PORT no es un puerto válido')
}

const local = {
  host: '127.0.0.1',
  strictPort: true,
  cors: false,
  proxy: {
    '^/api/v1(?:/|$)': {
      target: `http://127.0.0.1:${backendPort}`,
      changeOrigin: true,
    },
  },
}

export default defineConfig({
  plugins: [react(), tailwind()],
  server: { ...local, port: 5173 },
  preview: { ...local, port: 4173 },
  test: { include: ['src/**/*.test.ts'] },
})
