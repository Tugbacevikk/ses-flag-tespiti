/** Veri İnceleme: eğitim verisi (BILOU) dosyalarını açma ve kaydetme. */
import type { VeriSatiri } from '../types'
import { istek } from './istemci'

// ---------------------------------------------------------------- Veri İnceleme dosyaları (data/bilou)

export interface VeriDosyasi {
  ad: string
  satir: number
  kontrollu: { kontrol_edilen: number; duzeltilen: number; son_kayit: number } | null
}

export async function veriListesi(): Promise<{ klasor: string; dosyalar: VeriDosyasi[] } | null> {
  try {
    return await istek('/api/veri', undefined, 5000)
  } catch {
    return null
  }
}

export async function veriAc(ad: string): Promise<{ ad: string; kaynak: string; satirlar: VeriSatiri[] }> {
  return istek(`/api/veri/${encodeURIComponent(ad)}`)
}

export async function veriKaydet(ad: string, satirlar: VeriSatiri[]): Promise<{ ad: string; kaydedildi: string }> {
  return istek(`/api/veri/${encodeURIComponent(ad)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ satirlar }),
  })
}
