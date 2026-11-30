import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  base: './',
  // geliştirmede /api istekleri backend'e (uvicorn, port 8000) aktarılır: CORS ayarı gerekmez
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
