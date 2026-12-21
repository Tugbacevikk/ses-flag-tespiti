import { useEffect, useState } from 'react'
import { onizle, type ListeIfadesi, type Onizleme } from '../../api'

export function IfadeListesi({ baslik, aciklama, ornek, ifadeler, mesgul, onEkle, onSil, tur, sayilar, cagriAc }: {
  baslik: string; aciklama: string; ornek: string; ifadeler: ListeIfadesi[]; mesgul: boolean
  onEkle: (metin: string) => Promise<unknown>; onSil: (id: number) => void
  tur: string; sayilar: Record<string, { eslesme: number; cagri: number }>; cagriAc: (id: string, dosya: string) => void
}) {
  const [metin, setMetin] = useState('')
  // yazarken canlı önizleme: ifade kayıtlı çağrılarda nerede geçiyor (virgüllü çoklu girişte yok)
  const [onizleme, setOnizleme] = useState<Onizleme | null>(null)
  const [bakiliyor, setBakiliyor] = useState(false)
  const aranan = metin.trim()
  const onizlenir = aranan.length >= 3 && !/[,;\n]/.test(aranan)
  useEffect(() => {
    if (!onizlenir) { setOnizleme(null); return }
    let iptal = false
    setBakiliyor(true)
    const t = setTimeout(() => {
      onizle(tur, aranan).then((x) => { if (!iptal) setOnizleme(x) }).catch(() => { if (!iptal) setOnizleme(null) })
        .finally(() => { if (!iptal) setBakiliyor(false) })
    }, 400)
    return () => { iptal = true; clearTimeout(t) }
  }, [aranan, onizlenir, tur])
  return (
    <div className="ifade-liste">
      <h4>{baslik} <span className="soluk kucuk">({ifadeler.length})</span></h4>
      <p className="soluk kucuk">{aciklama}</p>
      <form className="ifade-form" onSubmit={(e) => {
        e.preventDefault()
        if (metin.trim().length < 2) return
        // virgülle birden çok ifade yazılabilir; sunucu ayırır, var olanları atlar
        void onEkle(metin).then(() => setMetin(''))
      }}>
        <input value={metin} onChange={(e) => setMetin(e.target.value)} placeholder={ornek} disabled={mesgul}
          aria-label={`${baslik}: yeni ifade`} />
        <button className="dugme" type="submit" disabled={mesgul || metin.trim().length < 2}>Ekle</button>
      </form>
      {onizlenir && (
        <div className="onizleme kucuk" aria-live="polite">
          {bakiliyor && !onizleme ? <span className="soluk">Kayıtlı çağrılarda aranıyor…</span>
            : onizleme && (onizleme.eslesme === 0 ? (
              <span className="soluk">Son {onizleme.taranan_cagri} çağrıda geçmiyor (yeni çağrılarda yine aranır).</span>
            ) : (
              <>
                <b>{onizleme.cagri} çağrıda {onizleme.eslesme} kez geçiyor</b>
                <span className="soluk"> · son {onizleme.taranan_cagri} çağrı tarandı</span>
                <ul>
                  {onizleme.ornekler.map((o, i) => (
                    <li key={i} onClick={() => cagriAc(o.cagri_id, o.dosya)} title={`${o.dosya} · çağrıyı aç`}>
                      <span className="soluk">{o.konusmaci === 'TEMSILCI' ? 'Temsilci' : 'Müşteri'}:</span>{' '}
                      {o.bas_kesik && '… '}{o.once} <mark>{o.eslesen}</mark> {o.sonra}
                    </li>
                  ))}
                </ul>
              </>
            ))}
        </div>
      )}
      <label className={`dosya-yukle kucuk${mesgul ? ' pasif' : ''}`}>
        Dosyadan yükle (.txt / .csv, her satıra bir ifade)
        <input type="file" accept=".txt,.csv,text/plain" disabled={mesgul} onChange={(e) => {
          const dosya = e.target.files?.[0]
          e.target.value = '' // aynı dosya tekrar seçilebilsin
          if (dosya) void dosya.text().then((t) => onEkle(t))
        }} />
      </label>
      <ul className="ifade-cipler">
        {ifadeler.map((x) => (
          <li key={x.id} className={`ifade-cip${sayilar[x.id]?.eslesme === 0 ? ' bulunmadi' : ''}`}
            title={[sayilar[x.id] ? (sayilar[x.id].eslesme ? `${sayilar[x.id].cagri} çağrıda ${sayilar[x.id].eslesme} kez geçiyor` : 'kayıtlı çağrılarda hiç geçmiyor') : '',
              x.ekleyen ? `ekleyen: ${x.ekleyen}` : ''].filter(Boolean).join(' · ') || undefined}>
            {x.ifade}
            {sayilar[x.id] && <span className="cip-sayi">{sayilar[x.id].eslesme}</span>}
            <button className="cip-sil" disabled={mesgul} aria-label={`${x.ifade} sil`} onClick={() => onSil(x.id)}>×</button>
          </li>
        ))}
        {!ifadeler.length && <li className="soluk kucuk">Henüz ifade yok.</li>}
      </ul>
    </div>
  )
}
