import { FLAGSIZ_ROLLER, type AnalizSonucu, type Flag, type FlagTuru } from '../types'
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

export const FLAG_BILGI: Record<FlagTuru, { ad: string; kisa: string; renk: string }> = {
  SIKAYET: { ad: 'Şikâyet', kisa: 'ŞİK', renk: 'var(--sikayet)' },
  IPTAL: { ad: 'İptal', kisa: 'İPT', renk: 'var(--iptal)' },
  KUFUR: { ad: 'Küfür', kisa: 'KÜF', renk: 'var(--kufur)' },
  IADE: { ad: 'İade', kisa: 'İAD', renk: 'var(--iade)' },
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
