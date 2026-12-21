import { useState } from 'react'
import { type TurBilgisi } from '../../api'
import { OZEL_RENKLER } from '../../lib/flagler'
import { KIMDE_AD } from './ortak'

export function YeniTur({ mesgul, onEkle }: {
  mesgul: boolean; onEkle: (ad: string, kimde: TurBilgisi['kimde'], renk: string) => Promise<void>
}) {
  const [ad, setAd] = useState('')
  const [kimde, setKimde] = useState<TurBilgisi['kimde']>('MUSTERI')
  const [renk, setRenk] = useState(OZEL_RENKLER[0])
  return (
    <form className="yeni-tur" onSubmit={(e) => {
      e.preventDefault()
      if (ad.trim().length >= 2) void onEkle(ad.trim(), kimde, renk).then(() => setAd(''))
    }}>
      <h4>Yeni flag türü</h4>
      <input value={ad} onChange={(e) => setAd(e.target.value)} placeholder="ör. Rakip firma" maxLength={40}
        disabled={mesgul} aria-label="Yeni tür adı" />
      <div className="dugmeler">
        <select className="mini" value={kimde} onChange={(e) => setKimde(e.target.value as TurBilgisi['kimde'])}
          aria-label="Nerede aransın">
          {Object.entries(KIMDE_AD).map(([k, a]) => <option key={k} value={k}>{a}</option>)}
        </select>
        <input type="color" className="renk-sec" value={renk} onChange={(e) => setRenk(e.target.value)} aria-label="Renk" />
        <button className="dugme" type="submit" disabled={mesgul || ad.trim().length < 2}>Ekle</button>
      </div>
    </form>
  )
}
