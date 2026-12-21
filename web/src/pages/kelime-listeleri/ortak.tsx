import { useEffect, useRef, useState } from 'react'
import { type AnlamOrnegi, type TurBilgisi } from '../../api'
import { bilgi } from '../../lib/flagler'

export const KIMDE_AD: Record<TurBilgisi['kimde'], string> = {
  MUSTERI: 'Müşteri sözünde', TEMSILCI: 'Temsilci sözünde', HEPSI: 'Müşteri ve temsilcide',
}

/** Türün rengi: kayıtlıysa arayüzün kullandığı renk (özel türde verilmemişse sıradaki), durdurulmuşsa soluk. */

export function renkOf(t: TurBilgisi): string {
  return t.yerlesik || t.aktif ? (t.renk ?? bilgi(t.kod).renk) : (t.renk ?? 'var(--soluk)')
}

/**
 * Kelime listeleri: şirket modeli yeniden eğitmeden kendi kelimeleriyle flag ekler / kaldırır, kendi flag türünü
 * tanımlar (ör. "Rakip firma"). Değişiklik yeni analizlerde hemen geçerli; eski çağrılara "Uygula" ile.
 * Yazma yalnız yönetici rolüyle (diğer roller görür).
 */

export function useGecikmeli<T>(anahtar: string, getir: () => Promise<T>, etkin: boolean, ms = 350): T | null {
  const [deger, setDeger] = useState<T | null>(null)
  const getirRef = useRef(getir)
  getirRef.current = getir
  useEffect(() => {
    if (!etkin) { setDeger(null); return }
    let iptal = false
    const t = setTimeout(() => {
      getirRef.current().then((x) => { if (!iptal) setDeger(x) }).catch(() => { if (!iptal) setDeger(null) })
    }, ms)
    return () => { iptal = true; clearTimeout(t) }
  }, [anahtar, etkin, ms])
  return deger
}

export function ipucuGruplari(metin: string): string[][] {
  return metin.split('+').map((g) => g.split(/[,;\n]+/).map((x) => x.trim()).filter(Boolean)).filter((g) => g.length)
}

export function odakIfadesi(x: AnlamOrnegi): string {
  const k = x.cumle.split(' ')
  if (!x.odak.length) return k.slice(0, 6).join(' ')
  const bas = Math.min(...x.odak), bit = Math.max(...x.odak)
  return k.slice(bas, Math.min(bit + 1, bas + 6)).join(' ')
}
