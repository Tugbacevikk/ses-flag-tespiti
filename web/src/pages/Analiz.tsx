import { useEffect, useState } from 'react'
import { analizEt, cagriAc, ornekAnaliz, type IsDurumu } from '../api'
import { type AnalizSonucu } from '../types'
import { Yukleme } from './analiz/Yukleme'
import { Sonuc } from './analiz/Sonuc'

export default function Analiz({ acilacak }: { acilacak?: { id: string; dosya: string; n: number; bas?: number } | null } = {}) {
  const [dosya, setDosya] = useState<File | null>(null)
  const [sesUrl, setSesUrl] = useState<string | null>(null)
  const [sonuc, setSonuc] = useState<AnalizSonucu | null>(null)
  const [yukleniyor, setYukleniyor] = useState(false)
  const [hata, setHata] = useState<string | null>(null)
  const [durum, setDurum] = useState<IsDurumu['durum'] | null>(null)
  const [kayitliSes, setKayitliSes] = useState<string | null>(null) // listeden açılan çağrının sesi (backend'den)

  useEffect(() => () => { if (sesUrl) URL.revokeObjectURL(sesUrl) }, [sesUrl])

  async function baslat(f: File | null) {
    setHata(null)
    setDosya(f)
    setDurum(null)
    setSesUrl(f ? URL.createObjectURL(f) : null)
    setYukleniyor(true)
    try {
      // dosya yoksa örnek; dosya varsa HER ZAMAN gerçek analiz (backend yoksa hata, sahte sonuç yok)
      setSonuc(f ? await analizEt(f, setDurum) : await ornekAnaliz())
    } catch (e) {
      setHata(e instanceof Error ? e.message : String(e))
    } finally {
      setYukleniyor(false)
    }
  }

  async function kayitliAc(id: string, ad: string | null) {
    setHata(null)
    setDosya(null)
    setDurum(null)
    setYukleniyor(true)
    try {
      const { sonuc: s, sesUrl: url } = await cagriAc(id)
      setSesUrl(null)
      setSonuc({ ...s, dosya: s.dosya ?? ad ?? undefined })
      setKayitliSes(url)
    } catch (e) {
      setHata(e instanceof Error ? e.message : String(e))
    } finally {
      setYukleniyor(false)
    }
  }

  // Flag Arama'dan bir çağrı seçilince aç (n: aynı çağrı ikinci kez seçilse de tetiklensin)
  useEffect(() => {
    if (acilacak) void kayitliAc(acilacak.id, acilacak.dosya)
  }, [acilacak?.n]) // eslint-disable-line react-hooks/exhaustive-deps

  function sifirla() {
    setKayitliSes(null)
    setSonuc(null)
    setDosya(null)
    setSesUrl(null)
    setHata(null)
  }

  if (yukleniyor) {
    return (
      <div className="bos-durum">
        <div className="donen" aria-hidden />
        <p><strong>{dosya?.name ?? 'Örnek çağrı'}</strong> {dosya ? 'analiz ediliyor…' : 'yükleniyor…'}</p>
        {dosya && (
          <p className="soluk">
            {durum === 'sirada' ? 'Sırada bekliyor.' : durum === 'isleniyor' ? 'Ses metne çevriliyor, flag modeli çalışıyor.' : 'Yükleniyor.'}
          </p>
        )}
      </div>
    )
  }

  if (!sonuc) return <Yukleme onSec={baslat} onAc={kayitliAc} hata={hata} />

  return <Sonuc sonuc={sonuc} sesUrl={sesUrl ?? kayitliSes} onYeni={sifirla} onGuncelle={setSonuc}
    odak={acilacak?.bas != null ? { id: acilacak.id, bas: acilacak.bas, n: acilacak.n } : null} />
}
