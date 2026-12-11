import { FLAG_TURLERI, FLAGSIZ_ROLLER, YERLESIK_TURLER, type AnalizSonucu, type Flag, type FlagTuru } from '../types'
import { etiketlerdenSpanlar } from './bilou'

export function flagleriCikar(sonuc: AnalizSonucu): Flag[] {
  const flagler: Flag[] = []
  sonuc.siralar.forEach((sira, siraIndex) => {
    if (FLAGSIZ_ROLLER.includes(sira.konusmaci)) return // anons (IVR) sözleri flag sayılmaz
    for (const s of etiketlerdenSpanlar(sira.kelimeler.map((k) => k.etiket))) {
      const kel = sira.kelimeler.slice(s.bas, s.bit + 1)
      flagler.push({
        tur: s.tur,
        metin: kel.map((k) => k.metin).join(' '),
        bas: kel[0].bas,
        bit: kel[kel.length - 1].bit,
        siraIndex,
        kelimeBas: s.bas,
        kelimeBit: s.bit,
      })
    }
  })
  return flagler
}

export type Kimde = 'MUSTERI' | 'TEMSILCI' | 'HEPSI'
export interface TurGorunumu { ad: string; kisa: string; renk: string; kimde: Kimde; yerlesik: boolean }

export const FLAG_BILGI: Record<FlagTuru, TurGorunumu> = {
  SIKAYET: { ad: 'Şikâyet', kisa: 'ŞİK', renk: 'var(--sikayet)', kimde: 'MUSTERI', yerlesik: true },
  IPTAL: { ad: 'İptal', kisa: 'İPT', renk: 'var(--iptal)', kimde: 'MUSTERI', yerlesik: true },
  KUFUR: { ad: 'Küfür', kisa: 'KÜF', renk: 'var(--kufur)', kimde: 'HEPSI', yerlesik: true },
  IADE: { ad: 'İade', kisa: 'İAD', renk: 'var(--iade)', kimde: 'MUSTERI', yerlesik: true },
}

/** Özel türlerde renk verilmemişse sırayla bunlar. */
export const OZEL_RENKLER = ['#7c3aed', '#0e7490', '#be185d', '#4d7c0f', '#b45309', '#1d4ed8', '#9f1239', '#475569']

/** Türün görünümü; bilinmeyen (ör. silinmiş özel) tür için yedek. */
export function bilgi(t: FlagTuru): TurGorunumu {
  return FLAG_BILGI[t] ?? { ad: t, kisa: t.slice(0, 3), renk: 'var(--soluk)', kimde: 'MUSTERI', yerlesik: false }
}

/** Bu konuşmacının sözünde bu tür aranır mı (backend isleme.aranan_turler ile aynı kural). */
export function turAranir(t: FlagTuru, konusmaci: string): boolean {
  if (FLAGSIZ_ROLLER.includes(konusmaci)) return false
  const kim = bilgi(t).kimde
  return konusmaci === 'TEMSILCI' ? kim !== 'MUSTERI' : kim !== 'TEMSILCI'
}

/** Sunucudaki türleri (GET /api/flag-turleri) kaydeder: FLAG_TURLERI ve FLAG_BILGI yerinde güncellenir. */
export function turleriKaydet(turler: { kod: string; ad: string; kisa: string; renk: string | null; kimde: Kimde; yerlesik: boolean; aktif: boolean }[]) {
  const ozel = turler.filter((t) => !t.yerlesik && t.aktif)
  for (const k of Object.keys(FLAG_BILGI)) if (!FLAG_BILGI[k].yerlesik) delete FLAG_BILGI[k]
  ozel.forEach((t, i) => {
    FLAG_BILGI[t.kod] = { ad: t.ad, kisa: t.kisa, renk: t.renk ?? OZEL_RENKLER[i % OZEL_RENKLER.length], kimde: t.kimde, yerlesik: false }
  })
  FLAG_TURLERI.splice(0, FLAG_TURLERI.length, ...YERLESIK_TURLER, ...ozel.map((t) => t.kod))
}

export function sureYaz(sn: number): string {
  const s = Math.max(0, Math.floor(sn))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}

export function indir(dosyaAdi: string, icerik: string, tip = 'application/json') {
  const url = URL.createObjectURL(new Blob([icerik], { type: tip }))
  const a = document.createElement('a')
  a.href = url
  a.download = dosyaAdi
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** Flag konusu (backend flagapi/altkategori.py; kural tabanlı). */
export const KONU_AD: Record<string, string> = {
  urun: 'Ürün', hizmet: 'Hizmet', personel: 'Personel', fiyat: 'Fiyat / ücret', gecikme: 'Gecikme',
  kalite: 'Kalite / arıza', abonelik: 'Abonelik', siparis: 'Sipariş', uyelik: 'Üyelik',
  ucret_iadesi: 'Ücret iadesi', urun_iadesi: 'Ürün iadesi', geri_odeme: 'Geri ödeme', diger: 'Diğer',
}
export const KONULAR: Record<string, string[]> = {
  SIKAYET: ['urun', 'hizmet', 'personel', 'fiyat', 'gecikme', 'kalite', 'diger'],
  IPTAL: ['abonelik', 'siparis', 'uyelik', 'hizmet', 'diger'],
  IADE: ['ucret_iadesi', 'urun_iadesi', 'geri_odeme', 'diger'],
}
