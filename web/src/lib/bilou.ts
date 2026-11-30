// src/bilou.py'deki mantığın TypeScript karşılığı.
import { FLAG_TURLERI, type Etiket, type FlagTuru } from '../types'

export interface Span {
  tur: FlagTuru
  bas: number // token index (dahil)
  bit: number // token index (dahil)
}

function ayir(et: Etiket): [string, FlagTuru] | null {
  if (et === 'O' || !et.includes('-')) return null
  const [on, tur] = [et.slice(0, 1), et.slice(2)]
  if (!(FLAG_TURLERI as readonly string[]).includes(tur)) return null
  return [on, tur as FlagTuru]
}

/** BILOU etiket dizisini öbeklere çevirir. Bozuk dizilere karşı affedicidir. */
export function etiketlerdenSpanlar(etiketler: Etiket[]): Span[] {
  const spanlar: Span[] = []
  let aktif: Span | null = null
  const kapat = () => {
    if (aktif) spanlar.push(aktif)
    aktif = null
  }
  etiketler.forEach((et, i) => {
    const p = ayir(et)
    if (!p) return kapat()
    const [on, tur] = p
    if (on === 'U') {
      kapat()
      spanlar.push({ tur, bas: i, bit: i })
    } else if (on === 'B') {
      kapat()
      aktif = { tur, bas: i, bit: i }
    } else if ((on === 'I' || on === 'L') && aktif && aktif.tur === tur && aktif.bit === i - 1) {
      aktif.bit = i
      if (on === 'L') kapat()
    } else {
      kapat()
      aktif = { tur, bas: i, bit: i }
      if (on === 'L') kapat()
    }
  })
  kapat()
  return spanlar
}

/** Öbek listesinden BILOU etiketleri üretir. */
export function spanlardanEtiketler(uzunluk: number, spanlar: Span[]): Etiket[] {
  const et: Etiket[] = Array(uzunluk).fill('O')
  for (const s of spanlar) {
    if (s.bas === s.bit) et[s.bas] = `U-${s.tur}`
    else {
      et[s.bas] = `B-${s.tur}`
      for (let k = s.bas + 1; k < s.bit; k++) et[k] = `I-${s.tur}`
      et[s.bit] = `L-${s.tur}`
    }
  }
  return et
}

/**
 * [bas, bit] aralığını verilen türle etiketler (tur=null → temizler).
 * Aralıkla çakışan eski öbekler kırpılır/bölünür; geri kalanlar korunur.
 */
export function araligiEtiketle(etiketler: Etiket[], bas: number, bit: number, tur: FlagTuru | null): Etiket[] {
  if (bas > bit) [bas, bit] = [bit, bas]
  // her token için öbek kimliği
  const kimlik: (number | null)[] = Array(etiketler.length).fill(null)
  const turler: FlagTuru[] = []
  etiketlerdenSpanlar(etiketler).forEach((s, id) => {
    turler[id] = s.tur
    for (let k = s.bas; k <= s.bit; k++) kimlik[k] = id
  })
  let yeniId = turler.length
  if (tur) {
    // Bitişik (arada boşluk olmadan dokunan) aynı tür öbek varsa ona katıl: kelimeleri tek tek
    // etiketlemek "U U U" yerine tek öbek üretsin. Arada noktalama varsa (iki ayrı şikâyet) birleşmez.
    const sol = bas > 0 ? kimlik[bas - 1] : null
    const sag = bit + 1 < kimlik.length ? kimlik[bit + 1] : null
    const komsu = [sol, sag].find((id) => id !== null && turler[id] === tur)
    if (komsu !== undefined && komsu !== null) {
      yeniId = komsu
      // iki yandaki aynı tür öbekler de bu id'ye katılır
      for (const id of [sol, sag]) if (id !== null && id !== komsu && turler[id] === tur) kimlik.forEach((x, i) => { if (x === id) kimlik[i] = komsu })
    } else turler[yeniId] = tur
  }
  for (let k = bas; k <= bit; k++) kimlik[k] = tur ? yeniId : null

  // ardışık aynı kimlik = bir öbek
  const spanlar: Span[] = []
  let i = 0
  while (i < kimlik.length) {
    const id = kimlik[i]
    if (id === null) {
      i++
      continue
    }
    let j = i
    while (j + 1 < kimlik.length && kimlik[j + 1] === id) j++
    spanlar.push({ tur: turler[id], bas: i, bit: j })
    i = j + 1
  }
  return spanlardanEtiketler(etiketler.length, spanlar)
}

export function etiketTuru(et: Etiket): FlagTuru | null {
  return ayir(et)?.[1] ?? null
}
