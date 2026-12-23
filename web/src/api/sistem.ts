/** Sistem: canlı ayarlar ve sistem kontrolü (Ayarlar ve Sistem sayfaları). */
import { JSON_BASLIK, istek } from './istemci'

// ---------------------------------------------------------------- sistem (Ayarlar sayfası)
export interface CanliAyar {
  anahtar: string
  baslik: string
  aciklama: string
  tur: 'oran' | 'acik_kapali' | 'sayi'
  grup: string
  birim?: string
  en_az: number
  en_cok: number
  adim: number
  ipucu: string
  etki: string
  deger: number | boolean
  varsayilan: number | boolean
  degisti: boolean
  degistiren: string | null
  zaman: string | null
}
export interface SaltOkunurAyar { baslik: string; deger: string; aciklama: string; uyari?: boolean }
export interface SistemAyarlari { canli: CanliAyar[]; salt_okunur: SaltOkunurAyar[] }
export const sistemAyarlari = () => istek<SistemAyarlari>('/api/sistem-ayarlari')
/** Değer null → varsayılana (sunucu ayarına) dön. */
export const sistemAyarlariKaydet = (degerler: Record<string, number | boolean | null>) =>
  istek<{ degisen: string[]; canli: CanliAyar[] }>('/api/sistem-ayarlari', {
    method: 'PUT', headers: JSON_BASLIK, body: JSON.stringify(degerler),
  })
export interface KontrolSonucu { durum: '✓' | '!' | '✗'; baslik: string; ayrinti: string; cozum: string }
export const sistemKontrolu = () =>
  istek<{ hata: number; uyari: number; sonuclar: KontrolSonucu[] }>('/api/kontrol', undefined, 60000)

// canlı yardımcılar (Kelime Listeleri › Anlamdan bul): model çalışmaz, anında
