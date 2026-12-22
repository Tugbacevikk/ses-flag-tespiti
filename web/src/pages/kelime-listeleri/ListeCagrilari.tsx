import { useEffect, useState } from 'react'
import { flagAra, yenidenFlagle, type AramaSonucu } from '../../api'
import { sureYaz } from '../../lib/flagler'

export function AtlananCagrilar({ cagrilar, cagriAc }: {
  cagrilar: { cagri_id: string; dosya: string }[]; cagriAc: (id: string, dosya: string) => void
}) {
  const [sonuc, setSonuc] = useState<Record<string, string>>({})
  async function flagle(id: string) {
    setSonuc((x) => ({ ...x, [id]: '…' }))
    try {
      const { ozet } = await yenidenFlagle(id)
      setSonuc((x) => ({ ...x, [id]: `${ozet.eklenen} eklendi, ${ozet.kalkan} kalktı` }))
    } catch (e) {
      setSonuc((x) => ({ ...x, [id]: e instanceof Error ? e.message : String(e) }))
    }
  }
  return (
    <details className="atlananlar kucuk">
      <summary>{cagrilar.length} incelenmiş çağrı atlandı — göster</summary>
      <p className="soluk">
        Bunlarda biri ✓ / ✗ ya da düzeltme yapmış; toplu işlem onlara dokunmaz. Listeyi bu çağrılara da uygulamak
        istersen tek tek “Yeniden flag'le”ye bas: insan düzeltmeleri korunur, yalnız liste flag'leri güncellenir.
      </p>
      <ul>
        {cagrilar.map((c) => (
          <li key={c.cagri_id}>
            <button className="metin-dugme" onClick={() => cagriAc(c.cagri_id, c.dosya)} title="Çağrıyı aç">{c.dosya}</button>
            <button className="mini" disabled={sonuc[c.cagri_id] === '…'} onClick={() => void flagle(c.cagri_id)}>Yeniden flag'le</button>
            {sonuc[c.cagri_id] && <span className="soluk">{sonuc[c.cagri_id]}</span>}
          </li>
        ))}
      </ul>
    </details>
  )
}

/** Özel türün anlam tanımı: doluysa (ve sunucuda açıksa) listede olmayan söyleyişler de anlamdan bulunur (K-031). */
/** Yazarken bekleyip (ms) tek istek atan yardımcı; eski cevaplar yenisinin üzerine yazmaz. */

export function ListeCagrilari({ tur, cagriAc, yenile, anlamDahil = false }: {
  tur: string; cagriAc: (id: string, dosya: string) => void; yenile: string; anlamDahil?: boolean
}) {
  const [veri, setVeri] = useState<{ toplam: number; satirlar: AramaSonucu[] } | null>(null)
  const [hata, setHata] = useState<string | null>(null)
  useEffect(() => {
    let iptal = false
    // özel tür: türün bütün flag'leri (liste, anlam, elle eklenen); yerleşik tür: yalnız listenin ekledikleri
    const istekler = anlamDahil ? [flagAra({ turler: [tur], boyut: 500 })]
      : [flagAra({ turler: [tur], kaynak: 'liste', boyut: 500 })]
    Promise.all(istekler)
      .then((cs) => {
        if (iptal) return
        const satirlar = cs.flatMap((c) => c.sonuclar).sort((a, b) => b.tarih.localeCompare(a.tarih) || a.bas - b.bas)
        setVeri({ toplam: cs.reduce((t, c) => t + c.toplam, 0), satirlar })
        setHata(null)
      })
      .catch((e) => { if (!iptal) setHata(e instanceof Error ? e.message : String(e)) })
    return () => { iptal = true }
  }, [tur, yenile, anlamDahil])

  if (hata) return <p className="hata kucuk">{hata}</p>
  if (!veri) return null
  // çağrı başına topla (en yeni çağrı önce gelir)
  const cagrilar: { id: string; dosya: string; tarih: string; flagler: AramaSonucu[] }[] = []
  for (const f of veri.satirlar) {
    const c = cagrilar.find((x) => x.id === f.cagri_id)
    if (c) c.flagler.push(f)
    else cagrilar.push({ id: f.cagri_id, dosya: f.dosya, tarih: f.tarih, flagler: [f] })
  }
  return (
    <div className="liste-cagrilari">
      <h4>
        {anlamDahil ? 'Bu türle flag\'lenen ses dosyaları' : 'Bu listeden flag\'lenen ses dosyaları'}{' '}
        <span className="soluk kucuk">({cagrilar.length} çağrı · {veri.toplam} flag{veri.toplam > veri.satirlar.length ? `, ilk ${veri.satirlar.length} gösteriliyor` : ''})</span>
      </h4>
      {!cagrilar.length ? (
        <p className="soluk kucuk">
          Henüz yok. Yeni analizlerde kendiliğinden bulunur; eski çağrılar için aşağıdaki “Uygula”ya bas.
        </p>
      ) : (
        <table className="arama-tablo kucuk">
          <thead><tr><th>Ses dosyası</th><th>Tarih</th><th>Flag</th>{anlamDahil && <th>Bulan</th>}<th>Geçen ifadeler</th></tr></thead>
          <tbody>
            {cagrilar.map((c) => (
              <tr key={c.id} onClick={() => cagriAc(c.id, c.dosya)} title="Çağrıyı aç">
                <td>{c.dosya}</td>
                <td>{new Date(c.tarih).toLocaleDateString('tr-TR')}</td>
                <td>{c.flagler.length}</td>
                {anlamDahil && (
                  <td className="soluk">
                    {[...new Set(c.flagler.map((f) => f.kaynak === 'anlam' ? 'anlam' : f.kaynak === 'liste' ? 'liste' : 'diğer'))].join(', ')}
                  </td>
                )}
                <td>
                  {c.flagler.slice(0, 3).map((f) => (
                    <span key={f.flag_id} className="liste-ornek">
                      “{f.metin}” <span className="soluk">{f.konusmaci === 'TEMSILCI' ? 'temsilci' : 'müşteri'} · {sureYaz(f.bas)}</span>
                    </span>
                  ))}
                  {c.flagler.length > 3 && <span className="soluk"> +{c.flagler.length - 3}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
