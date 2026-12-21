import { ESIKLER } from '../../api'
import { type AnalizSonucu } from '../../types'

export function FlagNeden({ kelimeler }: { kelimeler: AnalizSonucu['siralar'][number]['kelimeler'] }) {
  const kaynak = kelimeler[0]?.kaynak
  const gv = kelimeler.map((k) => k.guven).filter((x): x is number => x != null)
  const guven = gv.length === kelimeler.length && gv.length ? gv.reduce((a, b) => a + b, 0) / gv.length : null
  const ne = kaynak === 'liste' || kaynak === 'sozluk' ? 'kelime listesinden' : kaynak === 'anlam' ? 'tanımdan (anlamdan bul)' : 'model'
  const emin = kaynak === 'liste' || kaynak === 'sozluk' || (guven != null && guven >= ESIKLER.dusuk_guven && kaynak !== 'anlam')
  return (
    <span className={`flag-neden${emin || guven == null ? '' : ' kontrol'}`}>
      {ne}{guven != null && ` · %${Math.round(guven * 100)}`}{!emin && guven != null && ' · kontrol edin'}
    </span>
  )
}
