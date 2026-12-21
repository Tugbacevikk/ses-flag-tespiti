import { demoAnaliz } from './demo'
import type { AnalizSonucu, DuzeltmeIslemi, FlagTuru, VeriSatiri } from './types'

/**
 * Backend adresi. Boşsa aynı adres kullanılır (geliştirmede Vite /api isteklerini localhost:8001'e aktarır,
 * bkz. vite.config.ts). Farklı sunucu için web/.env:  VITE_API_URL=http://sunucu:8000
 */
export const API_URL: string = import.meta.env.VITE_API_URL ?? ''

export interface Saglik {
  durum: string
  kimlik?: 'anahtar' | 'kapali'
  kuyruk: { tur: string; bekleyen: number; islenmekte: number }
  stt_motoru?: string
  model_surumu?: string
  esikler?: { dusuk_guven: number; stt_dusuk_guven: number }
  anlam?: boolean // anlamdan bul (ANLAM_MODELI) açık mı
}

/** Güven eşikleri (sunucudan; sağlık kontrolünde güncellenir). */
export const ESIKLER = { dusuk_guven: 0.7, stt_dusuk_guven: 0.5 }

export interface IsDurumu {
  id: string
  cagri_id: string
  durum: 'sirada' | 'isleniyor' | 'bitti' | 'hata'
  deneme: number
  hata: string | null
}

export class BackendYokHatasi extends Error {}

/** API anahtarı (backend'de API_ANAHTARI/OKUR_ANAHTARI tanımlıysa gerekir). Sekme kapanınca unutulur. */
const ANAHTAR_YERI = 'flag-api-anahtari'
function anahtar(): string | null {
  try {
    return sessionStorage.getItem(ANAHTAR_YERI)
  } catch {
    return null
  }
}
function anahtarKaydet(a: string | null) {
  try {
    if (a) sessionStorage.setItem(ANAHTAR_YERI, a)
    else sessionStorage.removeItem(ANAHTAR_YERI)
  } catch {
    /* depolama yoksa yalnız bu istek için kullanılır */
  }
}

async function istek<T>(yol: string, init?: RequestInit, zamanAsimiMs = 30000, ikinciDeneme = false): Promise<T> {
  let cevap: Response
  try {
    const basliklar = new Headers(init?.headers)
    const a = anahtar()
    if (a) basliklar.set('Authorization', `Bearer ${a}`)
    cevap = await fetch(`${API_URL}${yol}`, { ...init, headers: basliklar, signal: AbortSignal.timeout(zamanAsimiMs) })
  } catch {
    throw new BackendYokHatasi(
      "Backend'e ulaşılamadı. Sunucuyu başlat: cd backend && uvicorn flagapi.api:app --port 8001",
    )
  }
  const tip = cevap.headers.get('content-type') ?? ''
  if (!cevap.ok && [502, 503, 504].includes(cevap.status) && !tip.includes('json')) {
    // ara sunucu (Vite proxy, nginx) var ama arkasındaki backend kapalı
    throw new BackendYokHatasi(
      "Backend'e ulaşılamadı. Sunucuyu başlat: cd backend && uvicorn flagapi.api:app --port 8001",
    )
  }
  if (cevap.status === 401 && !ikinciDeneme) {
    anahtarKaydet(null)
    const girilen = window.prompt('Bu sunucu API anahtarı istiyor. Anahtarı gir:')
    if (girilen) {
      anahtarKaydet(girilen.trim())
      return istek<T>(yol, init, zamanAsimiMs, true)
    }
  }
  if (!cevap.ok) {
    const govde = tip.includes('json') ? ((await cevap.json()) as { detail?: unknown }).detail : await cevap.text()
    throw new Error(`Sunucu hatası (${cevap.status}): ${typeof govde === 'string' ? govde : JSON.stringify(govde)}`)
  }
  if (!tip.includes('json')) throw new BackendYokHatasi('Bu adreste backend yok (JSON yerine sayfa döndü).')
  return cevap.json() as Promise<T>
}

/** Backend ayakta mı? Değilse null. */
export async function saglikKontrol(): Promise<Saglik | null> {
  try {
    const s = await istek<Saglik>('/api/saglik', undefined, 3000)
    if (s.esikler) Object.assign(ESIKLER, s.esikler)
    return s
  } catch {
    return null
  }
}

/** Gerçek analiz: dosyayı yükler, iş bitene kadar durumunu sorar, transkripti döndürür. */
export async function analizEt(dosya: File, onDurum?: (d: IsDurumu['durum']) => void): Promise<AnalizSonucu> {
  const form = new FormData()
  form.append('dosya', dosya)
  const { cagri_id, is_id } = await istek<{ cagri_id: string; is_id: string }>(
    '/api/calls', { method: 'POST', body: form }, 300000,
  )
  const son = Date.now() + 30 * 60 * 1000
  for (let bekleme = 500; ; bekleme = Math.min(bekleme * 1.5, 3000)) {
    const d = await istek<IsDurumu>(`/api/jobs/${is_id}`)
    onDurum?.(d.durum)
    if (d.durum === 'bitti') break
    if (d.durum === 'hata') throw new Error(`Analiz başarısız: ${d.hata ?? 'bilinmeyen hata'}`)
    if (Date.now() > son) throw new Error('Analiz 30 dakikada bitmedi; kuyruk dolu olabilir.')
    await new Promise((r) => setTimeout(r, bekleme))
  }
  const sonuc = await istek<AnalizSonucu>(`/api/calls/${cagri_id}/transcript`)
  return { ...sonuc, cagriId: cagri_id }
}

/** Örnek (demo) sonuç: backend gerektirmez, açıkça "örnek" olarak işaretlenir. */
export async function ornekAnaliz(): Promise<AnalizSonucu> {
  await new Promise((r) => setTimeout(r, 600))
  return { ...demoAnaliz(), ornek: true }
}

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

/** Arka plan görevi (sunucuda işçi çalıştırır): yeniden flag'leme, anlam önizleme… */
export interface GorevDurumu {
  id: string
  tur: string
  durum: 'sirada' | 'calisiyor' | 'bitti' | 'hata'
  ilerleme: Record<string, unknown>
  sonuc: unknown
  hata: string | null
}

/** Görev başlatan istek: kısa sürerse sonuç hemen gelir; sürerse sunucu 202 + görev kimliği döner, burada izlenir. */
async function gorevIstegi<T>(yol: string, init: RequestInit, enCokMs = 10 * 60_000): Promise<T> {
  const ilk = await istek<T | { gorev_id: string; durum: string }>(yol, init)
  if (!ilk || typeof ilk !== 'object' || !('gorev_id' in ilk)) return ilk as T
  const son = Date.now() + enCokMs
  while (Date.now() < son) {
    await new Promise((r) => setTimeout(r, 1000))
    const g = await istek<GorevDurumu>(`/api/gorevler/${ilk.gorev_id}`)
    if (g.durum === 'bitti') return g.sonuc as T
    if (g.durum === 'hata') throw new Error(g.hata ?? 'görev başarısız')
  }
  throw new Error('görev çok uzun sürdü; sonucu daha sonra tekrar deneyin')
}

/** KVKK silme talebi: çağrının sesi, metni, flag'leri ve incelemeleri kalıcı olarak silinir. */
export async function cagriSil(cagriId: string): Promise<void> {
  await istek(`/api/calls/${cagriId}`, { method: 'DELETE' })
}

/** Saklanmış metni şimdiki flag modeliyle yeniden etiketler (ses yeniden metne çevrilmez), güncel transkripti döner. */
export async function yenidenFlagle(cagriId: string): Promise<{ ozet: { eski_model: string; yeni_model: string; eklenen: number; kalkan: number; sure_ms: number }; sonuc: AnalizSonucu }> {
  const ozet = await gorevIstegi<{ eski_model: string; yeni_model: string; eklenen: number; kalkan: number; sure_ms: number }>(
    `/api/calls/${cagriId}/flagle`, { method: 'POST' },
  )
  const sonuc = await istek<AnalizSonucu>(`/api/calls/${cagriId}/transcript`)
  return { ozet, sonuc: { ...sonuc, cagriId } }
}

/** Bütün Müşteri ↔ Temsilci satırlarını ters çevirir (roller toptan ters bulunduysa). Tekrar basınca geri alır. */
export async function rolleriDegistir(cagriId: string): Promise<AnalizSonucu> {
  const sonuc = await istek<AnalizSonucu>(`/api/calls/${cagriId}/rolleri-degistir`, { method: 'POST' })
  return { ...sonuc, cagriId }
}

/**
 * İnsan düzeltmesi: flag'i sil / türünü değiştir / eksik flag ekle / doğru diye onayla / konuşmacıyı değiştir.
 * Backend transkripti ve flag'leri hemen günceller, düzeltmeyi kaydeder (yeniden flag'lemede korunur).
 */
export async function duzelt(cagriId: string, govde: {
  islem: DuzeltmeIslemi
  sira_no: number
  kelime_bas?: number
  kelime_bit?: number
  tur?: FlagTuru
  konusmaci?: 'MUSTERI' | 'TEMSILCI' | 'SISTEM' | 'BILINMIYOR'
}): Promise<AnalizSonucu> {
  const sonuc = await istek<AnalizSonucu>(`/api/calls/${cagriId}/duzelt`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(govde),
  })
  return { ...sonuc, cagriId }
}

/** Kayıtlı çağrı özeti (liste) */
export interface CagriOzeti {
  id: string
  dosya: string | null
  durum: string
  sure: number | null
  olusturma: string
  flag_sayilari: Record<string, number>
}

/** Kayıtlı çağrılar (en yeni önce). ara: dosya adında geçen metin (istemci tarafında süzülür). */
export async function cagrilariGetir(boyut = 200): Promise<CagriOzeti[]> {
  const r = await istek<{ cagrilar: CagriOzeti[] }>(`/api/calls?boyut=${boyut}`)
  return r.cagrilar
}

/** Kayıtlı bir çağrıyı aç (yeniden yüklemeden): transkript + sesin adresi. */
export async function cagriAc(cagriId: string): Promise<{ sonuc: AnalizSonucu; sesUrl: string | null }> {
  const sonuc = await istek<AnalizSonucu & { ses_var?: boolean }>(`/api/calls/${cagriId}/transcript`)
  // ses saklanmıyorsa (SES_SAKLA=hayir, varsayılan) oynatıcı yerine bilgi gösterilir
  const sesUrl = sonuc.ses_var === false ? null : `${API_URL}/api/calls/${cagriId}/audio`
  return { sonuc: { ...sonuc, cagriId }, sesUrl }
}

/** Satır düzeni: "bol" — sıra kelime_bas'tan ikiye bölünür; "birlestir" — sıra bir öncekine eklenir. */
export async function satirDuzenle(cagriId: string, govde: { islem: 'bol' | 'birlestir'; sira_no: number; kelime_bas?: number }): Promise<AnalizSonucu> {
  const sonuc = await istek<AnalizSonucu>(`/api/calls/${cagriId}/satir`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(govde),
  })
  return { ...sonuc, cagriId }
}

/** Konuşma sırasının metnini düzelt (boş metin geri alır). */
export async function metinDuzelt(cagriId: string, siraNo: number, metin: string): Promise<AnalizSonucu> {
  const sonuc = await istek<AnalizSonucu>(`/api/calls/${cagriId}/metin`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sira_no: siraNo, metin }),
  })
  return { ...sonuc, cagriId }
}

export interface AramaSonucu {
  flag_id: number
  cagri_id: string
  dosya: string
  tarih: string
  tur: FlagTuru
  metin: string
  konusmaci: string
  bas: number
  bit: number
  sira_no: number
  guven?: number | null // modelin flag'e güveni 0–1 (sözlük/elle eklenende yok)
  kaynak?: 'model' | 'sozluk' | 'liste' | 'anlam'
  alt_kategori?: string | null // konu (kural tabanlı): urun, gecikme, abonelik, ucret_iadesi…
  cumle?: string | null // flag'in geçtiği cümlenin tamamı (flag metni yalnız bir parçası olabilir)
}

export interface AramaCevabi {
  toplam: number
  sayfa: number
  ozet: Partial<Record<FlagTuru, number>>
  cagri_sayisi: number
  sonuclar: AramaSonucu[]
}

/** Bütün çağrılarda flag arama (GET /api/ara). */
export async function flagAra(suzgec: {
  turler: FlagTuru[]; q?: string; dosya?: string; konusmaci?: string; basTarih?: string; bitTarih?: string; sayfa?: number
  dusukGuven?: boolean // yalnız modelin emin olmadığı, henüz incelenmemiş flag'ler (en az emin olunan önce)
  konu?: string // alt kategori
  kaynak?: 'model' | 'liste' | 'sozluk' | 'anlam' // flag'i ne buldu
  /** birden çok tür: herhangi (birleşim) · cagri (hepsi aynı çağrıda) · sira (hepsi aynı sözde) */
  eslesme?: 'herhangi' | 'cagri' | 'sira'
  boyut?: number
}): Promise<AramaCevabi> {
  const p = new URLSearchParams()
  suzgec.turler.forEach((t) => p.append('tur', t))
  if (suzgec.q) p.set('q', suzgec.q)
  if (suzgec.dosya) p.set('dosya', suzgec.dosya)
  if (suzgec.konusmaci) p.set('konusmaci', suzgec.konusmaci)
  if (suzgec.basTarih) p.set('bas_tarih', suzgec.basTarih)
  if (suzgec.bitTarih) p.set('bit_tarih', suzgec.bitTarih)
  if (suzgec.konu) p.set('alt_kategori', suzgec.konu)
  if (suzgec.kaynak) p.set('kaynak', suzgec.kaynak)
  if (suzgec.eslesme && suzgec.eslesme !== 'herhangi' && suzgec.turler.length > 1) p.set('eslesme', suzgec.eslesme)
  if (suzgec.dusukGuven) {
    p.set('en_cok_guven', String(ESIKLER.dusuk_guven))
    p.set('incelenmemis', 'true')
    p.set('sirala', 'guven')
  }
  p.set('sayfa', String(suzgec.sayfa ?? 1))
  p.set('boyut', String(suzgec.boyut ?? 50))
  return istek<AramaCevabi>(`/api/ara?${p.toString()}`)
}

/** Bütün konuşma metninde arama (flag koymaz). eslesme: kelimeler içindeki [bas, bit] (iki uç dahil). */
export interface MetinSonucu {
  cagri_id: string; dosya: string; tarih: string; konusmaci: string; sira_no: number; bas: number
  kelimeler: string[]; eslesme: [number, number]; eslesen_flag: string[]; cumle_flag: string[]
}
export interface MetinAramaCevabi {
  toplam: number; sayfa: number; taranan_cagri: number; cagri_sayisi: number; flagsiz_sayi: number
  sonuclar: MetinSonucu[]
}
export function metinAra(s: { q: string; konusmaci?: string; dosya?: string; basTarih?: string; bitTarih?: string
  flagsiz?: boolean; sayfa?: number }): Promise<MetinAramaCevabi> {
  const p = new URLSearchParams({ q: s.q })
  if (s.konusmaci) p.set('konusmaci', s.konusmaci)
  if (s.dosya) p.set('dosya', s.dosya)
  if (s.basTarih) p.set('bas_tarih', s.basTarih)
  if (s.bitTarih) p.set('bit_tarih', s.bitTarih)
  if (s.flagsiz) p.set('flagsiz', 'true')
  if (s.sayfa) p.set('sayfa', String(s.sayfa))
  return istek<MetinAramaCevabi>(`/api/metin-ara?${p.toString()}`)
}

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

const JSON_BASLIK = { 'Content-Type': 'application/json' }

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
