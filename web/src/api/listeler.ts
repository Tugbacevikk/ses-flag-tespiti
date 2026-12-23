/** Kelime listeleri, özel flag türleri, anlamdan bul (önizleme, ipucu), ayar dosyası. */
import { JSON_BASLIK, gorevIstegi, istek } from './istemci'

// ---------------------------------------------------------------- Kelime listeleri ve özel flag türleri
// Model yeniden eğitilmeden şirketin kendi kelimeleriyle flag eklemesi/kaldırması (backend flagapi/listeler.py).

export interface TurBilgisi {
  kod: string
  ad: string
  kisa: string
  renk: string | null
  kimde: 'MUSTERI' | 'TEMSILCI' | 'HEPSI'
  yerlesik: boolean
  aktif: boolean
  tanim?: string | null // anlamdan bul tanımı (yalnız özel tür)
  ipucu?: string | null // ipucu kelimeleri (virgülle, "+" ile gruplar): anlam flag'i yalnız uyan cümlede
  anlam_esik?: number | null // türe özel anlam eşiği (boşsa genel)
  celisen?: string[] // çelişen türler: aynı sözde bunlardan biri varsa bu tür flag'lenmez
  ara: number // aranacak ifade sayısı
  haric: number // hariç tutulacak ifade sayısı
}

export interface ListeIfadesi {
  id: number
  tur: string
  tip: 'ara' | 'haric'
  ifade: string
  ekleyen: string | null
  zaman: string
}

export interface UygulamaDurumu {
  durum: 'hic' | 'calisiyor' | 'bitti' | 'hata'
  toplam?: number
  yapilan?: number
  eklenen?: number
  kalkan?: number
  hata?: number
  atlanan_incelenmis?: number
  atlananlar?: { cagri_id: string; dosya: string }[] // incelenmiş olduğu için atlanan çağrılar
  mesaj?: string
}


export const flagTurleri = () => istek<TurBilgisi[]>('/api/flag-turleri', undefined, 5000)
export const turEkle = (govde: { ad: string; renk?: string | null; kimde: TurBilgisi['kimde']; tanim?: string }) =>
  istek<TurBilgisi>('/api/flag-turleri', { method: 'POST', headers: JSON_BASLIK, body: JSON.stringify(govde) })
export const turGuncelle = (kod: string, govde: Partial<Pick<TurBilgisi, 'ad' | 'renk' | 'kimde' | 'aktif' | 'tanim' | 'ipucu' | 'anlam_esik' | 'celisen'>>) =>
  istek<TurBilgisi>(`/api/flag-turleri/${kod}`, { method: 'PATCH', headers: JSON_BASLIK, body: JSON.stringify(govde) })
export const turSil = (kod: string) => istek(`/api/flag-turleri/${kod}`, { method: 'DELETE' })
export const listeleriGetir = () => istek<ListeIfadesi[]>('/api/listeler')
export const ifadeEkle = (tur: string, tip: ListeIfadesi['tip'], ifade: string) =>
  istek<ListeIfadesi>('/api/listeler', { method: 'POST', headers: JSON_BASLIK, body: JSON.stringify({ tur, tip, ifade }) })
export const ifadeSil = (id: number) => istek(`/api/listeler/${id}`, { method: 'DELETE' })
export const listeleriUygula = () => istek<UygulamaDurumu>('/api/listeler/uygula', { method: 'POST' })
export const uygulamaDurumu = () => istek<UygulamaDurumu>('/api/listeler/uygula')

/** Ayarlar (özel türler + anlam ayarları + bütün listeler): test → canlı taşıma, yedek. */
export interface AyarYuklemeSonucu {
  tur_eklenen: number
  tur_guncellenen: number
  ifade_eklenen: number
  ifade_atlanan: number
  silinen_tur: number
  silinen_ifade: number
}
export const ayarlariGetir = () => istek<Record<string, unknown>>('/api/ayarlar/disa-aktar')
export const ayarlariYukle = (veri: unknown, mod: 'birlestir' | 'degistir') =>
  istek<AyarYuklemeSonucu>(`/api/ayarlar/ice-aktar?mod=${mod}`, {
    method: 'POST', headers: JSON_BASLIK, body: JSON.stringify(veri),
  })
export interface TopluSonuc { eklenen: number; zaten_var: number; gecersiz: string[]; gecersiz_sayi: number }
/** Çok ifade tek seferde (satır, virgül ya da noktalı virgülle ayrılmış); var olanlar atlanır. */
export const topluEkle = (tur: string, tip: ListeIfadesi['tip'], metin: string) =>
  istek<TopluSonuc>('/api/listeler/toplu', { method: 'POST', headers: JSON_BASLIK, body: JSON.stringify({ tur, tip, metin }) })

export interface Onizleme {
  taranan_cagri: number
  eslesme: number
  cagri: number
  ornekler: { cagri_id: string; dosya: string; konusmaci: string; saniye: number | null; once: string; eslesen: string; sonra: string; bas_kesik: boolean }[]
}
/** Eklemeden önce: ifade son çağrılarda kaç yerde geçiyor (GET /api/listeler/onizle). */
export interface AnlamOrnegi {
  cagri_id: string
  dosya: string
  konusmaci: string
  saniye: number | null
  cumle: string
  odak: number[] // ipucuna uyan kelime sıraları (cümlede)
  olasilik: number
  bulunur: boolean // eşiği geçiyor mu
}
export interface AnlamOnizleme {
  /** ipucusuz bakıldıysa: modelin ilgili bulduğu (≥ 0,5) cümlelerden dinamik öneri */
  ipucu_onerisi?: { oneri: string; ilgili: number; kapsanan: number; diger: number; diger_uyan: number } | null
  taranan_cagri: number
  taranan_cumle: number
  ipucuna_uyan: number
  haric: number
  puanlanan: number
  kesildi: boolean
  esik: number
  bulunan: number
  cagri: number
  dagilim: Record<string, number> // eşik → o eşikte bulunacak cümle sayısı
  ornekler: AnlamOrnegi[]
}
/** Kaydetmeden önce: bu tanım + ipucu + eşikle mevcut çağrılarda hangi cümleler bulunurdu (model çalışır). */
export const anlamOnizle = (govde: { tur?: string; tanim: string; ipucu?: string; esik?: number; en_cok_cumle?: number }) =>
  gorevIstegi<AnlamOnizleme>('/api/anlam/onizle', { method: 'POST', headers: JSON_BASLIK, body: JSON.stringify(govde) })
export const ipucuOner = (kod: string, tanim?: string) =>
  istek<{ oneri: string | null; ifade_sayisi: number; kapsanan?: number }>(
    `/api/flag-turleri/${kod}/ipucu-oner${tanim ? `?${new URLSearchParams({ tanim })}` : ''}`)
export const onizle = (tur: string, ifade: string) =>
  istek<Onizleme>(`/api/listeler/onizle?${new URLSearchParams({ tur, ifade })}`)
/** Türün her ifadesinin son çağrılarda kaç yerde / kaç çağrıda geçtiği (anahtar: ifade id). */
export const ifadeSayilari = (tur: string) =>
  istek<{ taranan_cagri: number; ifadeler: Record<string, { eslesme: number; cagri: number }> }>(
    `/api/listeler/sayilar?${new URLSearchParams({ tur })}`)


export interface IpucuKapsam { ifade_sayisi: number; kapsanan: number; kapsanmayan: string[]; gruplar: string[][] }
export const ipucuKapsam = (tur: string, ipucu: string) =>
  istek<IpucuKapsam>(`/api/listeler/ipucu-kapsam?${new URLSearchParams({ tur, ipucu })}`)
export interface CumleDeneme {
  kelimeler: string[]
  liste: { ifade: string; bas: number; bit: number }[]
  haric: { ifade: string; bas: number; bit: number }[]
  ipucu: { var: boolean; uyan: number[]; eksik_gruplar: number[]; gruplar: string[][] }
  anlam_bakar: boolean
}
export const cumleDene = (tur: string, metin: string, ipucu?: string) => {
  const p = new URLSearchParams({ tur, metin })
  if (ipucu !== undefined) p.set('ipucu', ipucu)
  return istek<CumleDeneme>(`/api/listeler/dene?${p}`)
}
