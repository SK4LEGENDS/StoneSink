import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// `npm run dev` needs the Python server running too: it answers /api
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
