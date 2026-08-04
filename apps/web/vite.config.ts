import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
    clearMocks: true,
    // The full research workbench mounts several audit cards and performs
    // multiple mocked query transitions; CI and constrained desktop runners
    // need a bounded but realistic per-test budget.
    testTimeout: 15000,
  },
})
