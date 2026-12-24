import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const api = process.env.SLSAW_API ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': api, '/health': api } },
  build: { target: 'es2022' },
  test: { environment: 'jsdom', globals: true, setupFiles: './src/test-setup.ts' },
})
