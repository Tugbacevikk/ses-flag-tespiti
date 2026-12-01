// İnceleme yardımcısı: etiket_kurallari.md'ye aykırı GÖRÜNEN durumları işaretler.
// Sadece insan incelemesini hızlandırmak için; karar her zaman inceleyenindir. Çalışan sistemde kullanılmaz.
import type { VeriSatiri } from '../types'
import { etiketlerdenSpanlar } from './bilou'

const kucuk = (s: string) => s.replace(/I/g, 'ı').replace(/İ/g, 'i').toLowerCase()
const DOLGU = new Set(['işte', 'yani', 'şey', 'ya', 'abi', 'hmm', 'hmmm', 'ıı', 'eee', 'efendim', 'bakın', 'hadi'])
const SORU = /^(mi|mı|mu|mü|miyim|mıyım|musunuz|misiniz)$/

export function uyarilar(s: VeriSatiri): string[] {
  const u: string[] = []
  if (s.konusmaci !== 'MUSTERI' && s.konusmaci !== 'TEMSILCI') {
    u.push(`Konuşmacı adı bozuk: "${s.konusmaci}" (satır etiketlenemez)`)
    return u
  }
  if (s.konusmaci !== 'MUSTERI') return u
  const k = s.tokenler.map(kucuk)
  const spanlar = etiketlerdenSpanlar(s.etiketler)

  spanlar.forEach((sp, i) => {
    const onceki = spanlar[i - 1]
    if (onceki && onceki.tur === sp.tur && onceki.bit + 1 === sp.bas)
      u.push(`"${s.tokenler.slice(onceki.bas, sp.bit + 1).join(' ')}" aynı türden bitişik ayrı öbekler: tek öbek olmalı mı?`)
  })
  for (const sp of spanlar) {
    const kel = k.slice(sp.bas, sp.bit + 1).filter((x) => /\p{L}/u.test(x))
    const ozet = `"${s.tokenler.slice(sp.bas, sp.bit + 1).join(' ')}"`
    if (kel.length > 0 && kel.every((x) => DOLGU.has(x))) u.push(`${ozet} sadece dolgu kelimesi: flag olmamalı`)
    if (sp.tur === 'IPTAL') {
      const sonra = k.slice(sp.bit + 1, sp.bit + 3)
      if ([...kel, ...sonra].some((x) => SORU.test(x)) && !kel.some((x) => /^(edersem|istersem|ederse)$/.test(x)))
        u.push(`İPTAL ${ozet} bir soru: niyet var mı, yoksa durum sorusu mu ("iptal mi oldu?" → flag yok)`)
      if (kel.some((x) => /çözüldü|teşekkür|memnun/.test(x))) u.push(`İPTAL ${ozet} olumlu ifade içeriyor`)
    }
    if (sp.tur === 'KUFUR') {
      if (kel.length > 3) u.push(`KÜFÜR ${ozet} uzun: öbek sadece hakaret sözü olmalı`)
      if (kel.some((x) => /^(berbat|kötü|rezalet)/.test(x)) && kel.length > 1)
        u.push(`KÜFÜR ${ozet}: "berbat bir hizmet" gibi sert ama hakaretsiz sözler ŞİKAYET'tir`)
    }
    if (sp.tur === 'SIKAYET' && kel.some((x) => /^iptal/.test(x)) && kel.some((x) => /istiyorum|edin|kapat/.test(x)))
      u.push(`ŞİKAYET ${ozet} iptal talebi gibi: İPTAL olmalı mı?`)
    if (sp.tur === 'SIKAYET' && kel.some((x) => /^iade/.test(x)) && kel.some((x) => /^(edin|ediniz|istiyorum|etmek|talep)/.test(x)))
      u.push(`ŞİKAYET ${ozet} iade talebi gibi: İADE olmalı mı?`)
    if (sp.tur === 'IADE' && kel.some((x) => /^(yatmadı|gelmedi|onaylanmadı|yapılmadı|yapmadılar)$/.test(x)))
      u.push(`İADE ${ozet} iadenin yapılmamasına sitem gibi: ŞİKAYET olmalı mı?`)
  }

  // iptal isteği/tehdidi geçen her yer bir İPTAL öbeğinin içinde mi? (satırda başka İPTAL olması yetmez)
  const iptalKapsar = (i: number) => spanlar.some((sp) => sp.tur === 'IPTAL' && sp.bas <= i && i <= sp.bit)
  k.forEach((x, i) => {
    const sonraki = k.slice(i + 1, i + 4).join(' ')
    const ifade =
      (x === 'iptal' && /^(etmek |ettirmek |ettirmeyi |etmeyi )?(istiyorum|edin|ediniz|et\b)/.test(sonraki)) ||
      (/^(başka|diğer)$/.test(x) && /^(firmaya|operatöre|şirkete|bankaya) geç/.test(sonraki)) ||
      (/^(hattımı|aboneliğimi|üyeliğimi)$/.test(x) && /^kapat/.test(sonraki))
    if (ifade && !iptalKapsar(i)) u.push(`"${s.tokenler.slice(i, i + 4).join(' ')}…" iptal isteği/tehdidi gibi ama İPTAL etiketli değil`)
  })
  return u
}
