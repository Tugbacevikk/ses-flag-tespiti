import { useEffect, useState } from 'react'
import { cagrilariGetir, type CagriOzeti } from '../../api'
import { bilgi, sureYaz } from '../../lib/flagler'
import { FLAG_TURLERI, type FlagTuru } from '../../types'
import { DURUM_AD } from './ortak'

export function KayitliCagrilar({ onAc }: { onAc: (id: string, ad: string | null) => void }) {
  const [liste, setListe] = useState<CagriOzeti[] | null>(null)
  const [hata, setHata] = useState<string | null>(null)
  const [ara, setAra] = useState('')
  useEffect(() => {
    cagrilariGetir().then(setListe).catch((e) => setHata(e instanceof Error ? e.message : String(e)))
  }, [])
  if (hata) return <p className="kucuk soluk">Kayıtlı çağrılar alınamadı: {hata}</p>
  if (!liste) return <p className="kucuk soluk">Kayıtlı çağrılar yükleniyor…</p>
  if (!liste.length) return null
  const kucuk = (m: string) => m.replace(/I/g, 'ı').replace(/İ/g, 'i').toLowerCase()
  const gorunen = liste.filter((c) => !ara || kucuk(c.dosya ?? c.id).includes(kucuk(ara)))
  return (
    <section className="kayitli" aria-label="Kayıtlı çağrılar">
      <div className="kayitli-ust">
        <h3>Kayıtlı çağrılar ({liste.length})</h3>
        <input type="search" placeholder="Dosya adında ara…" value={ara} onChange={(e) => setAra(e.target.value)} />
      </div>
      <ul>
        {gorunen.slice(0, 100).map((c) => {
          const toplam = Object.values(c.flag_sayilari).reduce((a, b) => a + b, 0)
          return (
            <li key={c.id}>
              <button disabled={c.durum !== 'bitti'} onClick={() => onAc(c.id, c.dosya)}
                title={c.durum !== 'bitti' ? `durum: ${c.durum}` : 'Aç'}>
                <span className="kayitli-ad">{c.dosya ?? c.id}</span>
                <span className="kayitli-turler">
                  {c.durum !== 'bitti' ? <span className="soluk kucuk">{DURUM_AD[c.durum] ?? c.durum}</span>
                    : toplam === 0 ? <span className="soluk kucuk">flag yok</span>
                    : [...FLAG_TURLERI.filter((t) => c.flag_sayilari[t] > 0).map((t) => [t, c.flag_sayilari[t]] as const),
                       ...Object.entries(c.flag_sayilari).filter(([t, n]) => n > 0 && !FLAG_TURLERI.includes(t as FlagTuru))].map(([t, n]) => (
                      <span key={t} className="rozet" style={{ ['--renk' as string]: bilgi(t as FlagTuru).renk }}
                        title={`${n} ${bilgi(t as FlagTuru).ad}`}>{bilgi(t as FlagTuru).kisa} {n}</span>
                    ))}
                </span>
                <span className="soluk kucuk kayitli-zaman">
                  {c.sure ? sureYaz(c.sure) : '—'}
                  {' · '}{new Date(c.olusturma).toLocaleString('tr-TR', { dateStyle: 'short', timeStyle: 'short' })}
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
