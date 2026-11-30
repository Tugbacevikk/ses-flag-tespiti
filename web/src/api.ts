import { demoAnaliz } from './demo'
import type { AnalizSonucu } from './types'

/**
 * VITE_API_URL boşsa demo modunda çalışır (örnek sonuç döner).
 * Backend hazır olunca .env dosyasına yaz:  VITE_API_URL=http://localhost:8000
 */
export const API_URL: string = import.meta.env.VITE_API_URL ?? ''
export const DEMO_MODU = !API_URL

export async function analizEt(dosya: File | null): Promise<AnalizSonucu> {
  if (DEMO_MODU || !dosya) {
    await new Promise((r) => setTimeout(r, 900)) // gerçekçi bekleme
    return demoAnaliz(dosya?.name)
  }
  const form = new FormData()
  form.append('dosya', dosya)
  const cevap = await fetch(`${API_URL}/api/analiz`, { method: 'POST', body: form })
  if (!cevap.ok) throw new Error(`Sunucu hatası (${cevap.status}): ${await cevap.text()}`)
  return cevap.json()
}
