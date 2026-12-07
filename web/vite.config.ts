import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitest/config'
import { svelte } from '@sveltejs/vite-plugin-svelte'
import { svelteTesting } from '@testing-library/svelte/vite'

// VITE_API overrides the API origin; defaults to the local FastAPI dev server.
export default defineConfig({
  plugins: [svelte(), svelteTesting()],
  server: { port: 5173 },
  // Not the default `assets`: the API owns `/assets/{id}` (uploaded images) and, mounted on one
  // origin in production, would answer the bundle's requests with a JSON 404.
  // Two pages: the app (index.html, served at /app/) and the public front page (landing.html,
  // served at / by api/app/main.py).
  build: {
    assetsDir: 'static',
    rolldownOptions: {
      input: {
        main: fileURLToPath(new URL('./index.html', import.meta.url)),
        landing: fileURLToPath(new URL('./landing.html', import.meta.url)),
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/setupTests.ts'],
    include: ['src/**/*.{test,spec}.{ts,js}'],
  },
})
