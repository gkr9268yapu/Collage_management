import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'
import { oneScale } from './scale.ts'

// The portal is served by the college's own server at /portal/ (backend/app/portal.py).
// `npm run dev` shows changes at once and sends the data requests to the server on port 8000.
const server = 'http://localhost:8000'

export default defineConfig({
  base: '/portal/',
  plugins: [react()],
  css: { postcss: { plugins: [oneScale()] } },
  server: {
    port: 5174,
    fs: { allow: ['..'] }, // the answer fonts are shared with the app (mobile/assets/answer_fonts)
    proxy: { '/api': server, '/privacy': server, '/portal/brand': server },
  },
  build: { chunkSizeWarningLimit: 700 },
  test: { environment: 'jsdom', globals: true, setupFiles: './src/test/setup.ts', css: false },
})
