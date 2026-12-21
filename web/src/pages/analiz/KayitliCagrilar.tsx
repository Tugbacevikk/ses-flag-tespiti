import { useEffect, useMemo, useState } from 'react'
import { cagrilariGetir, type CagriOzeti } from '../../api'
import { bilgi, sureYaz } from '../../lib/flagler'
import { FLAG_TURLERI, type FlagTuru } from '../../types'
import { DURUM_AD } from './ortak'

type Suzgec = 'hepsi' | 'flagli' | 'flagsiz' | FlagTuru
const kucuk = (m: string) => m.replace(/I/g, 'ı').replace(/İ/g, 'i').toLowerCase()

export function KayitliCagrilar({ onAc }: { onAc: (id: string, ad: string | null) => void }) {
  const [liste, setListe] = useState<CagriOzeti[] | null>(null)
  const [hata, setHata] = useState<string | null>(null)
  const [ara, setAra] = useState('')
  const [suzgec, setSuzgec] = useState<Suzgec>('hepsi')
  useEffect(() => {
    cagrilariGetir().then(setListe).catch((e) => setHata(e instanceof Error ? e.message : String(e)))
  }, [])

  const toplam = (c: CagriOzeti) => Object.values(c.flag_sayilari).reduce((a, b) => a + b, 0)
  // süzgeç çipleri: yalnız listede gerçekten geçen türler
  const turler = useMemo(() => {
    const var_ = new Set((liste ?? []).flatMap((c) => Object.entries(c.flag_sayilari).filter(([, n]) => n > 0).map(([t]) => t)))
    return [...FLAG_TURLERI.filter((t) => var_.has(t)), ...[...var_].filter((t) => !FLAG_TURLERI.includes(t as FlagTuru))] as FlagTuru[]
  }, [liste])

  if (hata) return <section className="kayitli"><p className="kayitli-bos"><b>Kayıtlı çağrılar alınamadı</b>{hata}</p></section>
  if (!liste) return <section className="kayitli" aria-busy="true"><div className="iskelet-kart" /></section>

  const gorunen = liste.filter((c) => {
    if (ara && !kucuk(c.dosya ?? c.id).includes(kucuk(ara))) return false
    if (suzgec === 'flagli') return toplam(c) > 0
    if (suzgec === 'flagsiz') return c.durum === 'bitti' && toplam(c) === 0
    if (suzgec !== 'hepsi') return (c.flag_sayilari[suzgec] ?? 0) > 0
    return true
  })
  const cip = (s: Suzgec, ad: string, renk?: string) => (
    <button key={s} className="suzgec-cip" aria-pressed={suzgec === s} onClick={() => setSuzgec(suzgec === s && s !== 'hepsi' ? 'hepsi' : s)}
      style={renk ? ({ ['--renk' as string]: renk }) : undefined}>
      {renk && <i aria-hidden />}{ad}
    </button>
  )

  return (
    <section className="kayitli" aria-label="Kayıtlı çağrılar">
      <div className="kayitli-ust">
        <h3>Çağrılar <span className="soluk">{liste.length}</span></h3>
        {liste.length > 0 && (
          <input type="search" placeholder="Dosya adında ara" aria-label="Dosya adında ara" value={ara} onChange={(e) => setAra(e.target.value)} />
        )}
        {liste.length > 0 && (
          <div className="kayitli-suzgec" role="group" aria-label="Süzgeç" style={{ flexBasis: '100%' }}>
            {cip('hepsi', 'Hepsi')}
            {cip('flagli', "Flag'li")}
            {cip('flagsiz', "Flag'siz")}
            {turler.map((t) => cip(t, bilgi(t).ad, bilgi(t).renk))}
          </div>
        )}
      </div>
      {liste.length === 0 ? (
        <p className="kayitli-bos"><b>Henüz çağrı yok</b>Sağdaki alana bir kayıt bırakın ya da örnek çağrıyı açın.</p>
      ) : gorunen.length === 0 ? (
        <p className="kayitli-bos"><b>Bu süzgeçte çağrı yok</b>
          <button className="dugme metin" onClick={() => { setAra(''); setSuzgec('hepsi') }}>Süzgeci temizle</button></p>
      ) : (
        <ul>
          {gorunen.slice(0, 200).map((c) => {
            const n = toplam(c)
            const tarih = new Date(c.olusturma)
            return (
              <li key={c.id}>
                <button disabled={c.durum !== 'bitti'} onClick={() => onAc(c.id, c.dosya)}
                  title={c.durum !== 'bitti' ? `Durum: ${DURUM_AD[c.durum] ?? c.durum}` : `${c.dosya ?? c.id} çağrısını aç`}>
                  <span className="kayitli-ad">{c.dosya ?? c.id}</span>
                  <span className="kayitli-turler">
                    {c.durum !== 'bitti' ? <span className="soluk kucuk">{DURUM_AD[c.durum] ?? c.durum}</span>
                      : n === 0 ? <span className="soluk kucuk">flag yok</span>
                      : [...FLAG_TURLERI.filter((t) => c.flag_sayilari[t] > 0).map((t) => [t, c.flag_sayilari[t]] as const),
                         ...Object.entries(c.flag_sayilari).filter(([t, k]) => k > 0 && !FLAG_TURLERI.includes(t as FlagTuru))].map(([t, k]) => (
                        <span key={t} className="rozet" style={{ ['--renk' as string]: bilgi(t as FlagTuru).renk }}
                          title={`${k} ${bilgi(t as FlagTuru).ad}`}>{bilgi(t as FlagTuru).ad} {k}</span>
                      ))}
                  </span>
                  <span className="soluk kucuk kayitli-zaman">
                    <b>{c.sure ? sureYaz(c.sure) : '—'}</b>
                    {tarih.toLocaleString('tr-TR', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })}
                  </span>
                </button>
              </li>
            )
          })}
        </ul>
      )}
      {gorunen.length > 200 && <p className="kayitli-alt">İlk 200 çağrı gösteriliyor; daraltmak için arayın ya da Flag Arama'yı kullanın.</p>}
    </section>
  )
}
