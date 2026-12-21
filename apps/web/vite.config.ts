import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), 'ASK_WEB_')
  const proxy = command === 'serve' && {
    '/api/': {
      target: env.ASK_WEB_PROXY_TARGET || 'http://127.0.0.1:8000',
      rewrite: (path: string) => path.replace(/^\/api/, ''),
      changeOrigin: true,
    },
  }

  return {
    envPrefix: 'VITE_ASK_',
    plugins: [react(), tailwindcss()],
    server: proxy ? { proxy } : undefined,
    test: { environment: 'jsdom', testTimeout: 15_000 },
  }
})
