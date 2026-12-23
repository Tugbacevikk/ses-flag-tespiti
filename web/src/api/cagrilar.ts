/** Çağrılar: sağlık, yükleme ve analiz, kayıtlı çağrılar, düzeltmeler, flag ve metin arama. */
import { demoAnaliz } from '../demo'
import type { AnalizSonucu, DuzeltmeIslemi, FlagTuru } from '../types'
import { API_URL, gorevIstegi, istek } from './istemci'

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
