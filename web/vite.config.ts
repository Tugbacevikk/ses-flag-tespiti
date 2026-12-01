import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  // Backend adresi: varsayılan 8001 (8000'i sesli-asistan-gateway kullanıyor).
  // Değiştirmek için web/.env:  BACKEND_URL=http://localhost:8002
  const env = loadEnv(mode, process.cwd(), '')
  const backend = env.BACKEND_URL || 'http://localhost:8001'
  return {
    plugins: [react()],
    base: './',
    // geliştirmede /api istekleri backend'e aktarılır: CORS ayarı gerekmez
    server: { proxy: { '/api': backend } },
  }
})
