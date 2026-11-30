import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The status server serves what this builds into `dist`. While the page is worked on, Vite serves it and
// passes the one data address on to the status server on this computer.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, './src') } },
  server: { proxy: { '/status.json': 'http://127.0.0.1:8765' } },
})
