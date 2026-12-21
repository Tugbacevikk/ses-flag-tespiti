import { etiketlerdenSpanlar } from '../../lib/bilou'
import { type FlagTuru } from '../../types'

export const KABUL = '.wav,.mp3,.m4a,.ogg,.flac,.webm,.opus,.amr,audio/*'

export const KONUSMACI: Record<string, string> = { MUSTERI: 'Müşteri', TEMSILCI: 'Temsilci', SISTEM: 'Anons', BILINMIYOR: 'Emin değilim' }

export const ROLLER = ['MUSTERI', 'TEMSILCI', 'SISTEM', 'BILINMIYOR'] as const

export const rolSinifi = (k: string) => (k === 'SISTEM' ? 'temsilci sistem' : k === 'TEMSILCI' ? 'temsilci' : 'musteri')

export const DURUM_AD: Record<string, string> = { sirada: 'sırada', isleniyor: 'işleniyor…', flag_sirada: 'flag\'leniyor…', hata: 'hata' }

export function gruplar(etiketler: string[]): { tur: FlagTuru | null; bas: number; bit: number }[] {
  const sonuc: { tur: FlagTuru | null; bas: number; bit: number }[] = []
  let i = 0
  for (const sp of etiketlerdenSpanlar(etiketler)) {
    if (sp.bas > i) sonuc.push({ tur: null, bas: i, bit: sp.bas - 1 })
    sonuc.push(sp)
    i = sp.bit + 1
  }
  if (i < etiketler.length) sonuc.push({ tur: null, bas: i, bit: etiketler.length - 1 })
  return sonuc
}
