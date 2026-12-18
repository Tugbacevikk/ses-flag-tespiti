import { useEffect, useMemo, useRef, useState } from 'react'
import { ESIKLER, analizEt, cagriAc, cagriSil, cagrilariGetir, duzelt, metinDuzelt, ornekAnaliz, rolleriDegistir, satirDuzenle, topluEkle, yenidenFlagle, type CagriOzeti, type IsDurumu } from '../api'
import { bilgi, flagleriCikar, indir, sureYaz, turAranir } from '../lib/flagler'
import { etiketlerdenSpanlar } from '../lib/bilou'
import { Yardim } from '../lib/bildirim'
import { FLAG_TURLERI, FLAGSIZ_ROLLER, type AnalizSonucu, type Flag, type FlagTuru } from '../types'

const KABUL = '.wav,.mp3,.m4a,.ogg,.flac,.webm,.opus,.amr,audio/*'
const KONUSMACI: Record<string, string> = { MUSTERI: 'Müşteri', TEMSILCI: 'Temsilci', SISTEM: 'Anons', BILINMIYOR: 'Emin değilim' }
const ROLLER = ['MUSTERI', 'TEMSILCI', 'SISTEM', 'BILINMIYOR'] as const
const rolSinifi = (k: string) => (k === 'SISTEM' ? 'temsilci sistem' : k === 'TEMSILCI' ? 'temsilci' : 'musteri')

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

const DURUM_AD: Record<string, string> = { sirada: 'sırada', isleniyor: 'işleniyor…', flag_sirada: 'flag\'leniyor…', hata: 'hata' }

function KayitliCagrilar({ onAc }: { onAc: (id: string, ad: string | null) => void }) {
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

function Yukleme({ onSec, onAc, hata }: {
  onSec: (f: File | null) => void; onAc: (id: string, ad: string | null) => void; hata: string | null
}) {
  const [surukle, setSurukle] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  return (
    <div className="yukleme-sayfa">
      <div
        className={`birak-alani ${surukle ? 'aktif' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setSurukle(true) }}
        onDragLeave={() => setSurukle(false)}
        onDrop={(e) => {
          e.preventDefault()
          setSurukle(false)
          const f = e.dataTransfer.files[0]
          if (f) onSec(f)
        }}
        onClick={() => input.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => e.key === 'Enter' && input.current?.click()}
      >
        <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
          <path d="M12 3v12M7 8l5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <h2>Çağrı kaydını buraya bırak</h2>
        <p className="soluk">ya da seçmek için tıkla · WAV, MP3, M4A, OGG, FLAC</p>
        <input ref={input} type="file" accept={KABUL} hidden onChange={(e) => e.target.files?.[0] && onSec(e.target.files[0])} />
      </div>
      <div className="yukleme-alt">
        <button className="dugme ikincil" onClick={() => onSec(null)}>Örnek çağrıyla dene</button>
        <span className="soluk kucuk">Örnek, uydurma bir çağrıdır; gerçek analiz için dosya yükle.</span>
      </div>
      {hata && <div className="hata">{hata}</div>}
      <KayitliCagrilar onAc={onAc} />
      <div className="adimlar">
        <div><span>1</span>Müşteri ve temsilci ayrılır, konuşma yazıya çevrilir</div>
        <div><span>2</span>Şikâyet, iptal, küfür, iade ve sizin tanımladığınız türler bulunur</div>
        <div><span>3</span>Her flag saniyesiyle listelenir; dinleyip doğru / yanlış diyebilirsiniz</div>
      </div>
    </div>
  )
}

function Sonuc({ sonuc, sesUrl, onYeni, onGuncelle, odak }: {
  sonuc: AnalizSonucu; sesUrl: string | null; onYeni: () => void; onGuncelle: (s: AnalizSonucu) => void
  odak?: { id: string; bas: number; n: number } | null // Flag Arama'dan gelince açılacak flag (yalnız o çağrıda)
}) {
  const [flagMesaji, setFlagMesaji] = useState<string | null>(null)
  const [flagleniyor, setFlagleniyor] = useState(false)
  async function flagle() {
    if (!sonuc.cagriId) return null
    setFlagleniyor(true)
    try {
      const { ozet, sonuc: yeni } = await yenidenFlagle(sonuc.cagriId)
      onGuncelle(yeni)
      flagMesajiYaz(ozet)
      return ozet
    } catch (e) {
      setFlagMesaji(e instanceof Error ? e.message : String(e))
      return null
    } finally {
      setFlagleniyor(false)
    }
  }
  function flagMesajiYaz(ozet: { eski_model: string; yeni_model: string; eklenen: number; kalkan: number; sure_ms: number }) {
    const degisim = `${ozet.eklenen} flag eklendi, ${ozet.kalkan} kalktı · ${ozet.sure_ms} ms (ses yeniden çevrilmedi)`
    setFlagMesaji(ozet.eski_model !== ozet.yeni_model ? `${ozet.eski_model} → ${ozet.yeni_model}: ${degisim}`
      : ozet.eklenen || ozet.kalkan ? `Aynı model; kelime listeleri uygulandı: ${degisim}` // listeler model değişmeden de etkiler
        : `Aynı model (${ozet.yeni_model}); değişiklik yok · ${ozet.sure_ms} ms`)
  }
  // transkriptte seçilen kelimeleri kelime listesine ekler ve bu çağrıyı hemen yeniden flag'ler (etkisi görünsün)
  const [listeTuru, setListeTuru] = useState('SIKAYET')
  const [listeMesaji, setListeMesaji] = useState<string | null>(null)
  async function listeyeEkle(tip: 'ara' | 'haric') {
    if (!secim) return
    const metin = sonuc.siralar[secim.sira].kelimeler.slice(secim.bas, secim.bit + 1).map((k) => k.metin).join(' ')
    try {
      const x = await topluEkle(listeTuru, tip, metin)
      setSecim(null)
      const ozet = await flagle()
      const liste = `“${metin}” → ${bilgi(listeTuru).ad} · ${tip === 'ara' ? 'aranacak' : 'hariç'} listesi`
      setListeMesaji(`${x.eklenen ? liste + ' eklendi' : liste + ' (zaten vardı)'}${ozet ? ` · çağrı yeniden flag'lendi: ${ozet.eklenen} eklendi, ${ozet.kalkan} kalktı` : ''}`)
    } catch (e) {
      setListeMesaji(e instanceof Error ? e.message : String(e))
    }
  }
  const [silOnay, setSilOnay] = useState(false)
  async function sil() {
    if (!sonuc.cagriId) return
    if (!silOnay) {
      setSilOnay(true) // ilk tıklama: onay iste (yanlışlıkla silinmesin)
      return
    }
    try {
      await cagriSil(sonuc.cagriId)
      onYeni()
    } catch (e) {
      setFlagMesaji(e instanceof Error ? e.message : String(e))
      setSilOnay(false)
    }
  }
  // ---------------------------------------------------------- insan düzeltmeleri
  const duzenlenebilir = !!sonuc.cagriId && !sonuc.ornek
  const [calisiyor, setCalisiyor] = useState(false)
  const [ekleMod, setEkleMod] = useState(false)
  const [bolMod, setBolMod] = useState(false)
  const [secim, setSecim] = useState<{ sira: number; bas: number; bit: number } | null>(null)
  const siraNo = (i: number) => sonuc.siralar[i].no ?? i
  async function uygula(govde: Parameters<typeof duzelt>[1], mesaj: string) {
    if (!sonuc.cagriId) return
    setCalisiyor(true)
    try {
      onGuncelle(await duzelt(sonuc.cagriId, govde))
      setFlagMesaji(mesaj)
    } catch (e) {
      setFlagMesaji(e instanceof Error ? e.message : String(e))
    } finally {
      setCalisiyor(false)
    }
  }
  function flagIslemi(f: Flag, islem: 'flag_dogru' | 'flag_sil' | 'flag_tur', tur?: FlagTuru) {
    const mesaj = islem === 'flag_dogru' ? `Onaylandı: “${f.metin}”`
      : islem === 'flag_sil' ? `Yanlış flag kaldırıldı: “${f.metin}”`
      : `Tür değişti: “${f.metin}” → ${bilgi(tur!).ad}`
    setSeciliFlag(null)
    uygula({ islem, sira_no: siraNo(f.siraIndex), kelime_bas: f.kelimeBas, kelime_bit: f.kelimeBit, tur }, mesaj)
  }
  const [duzenlenen, setDuzenlenen] = useState<{ i: number; metin: string } | null>(null) // metni düzeltilen sıra
  async function metniKaydet(i: number, metin: string) {
    if (!sonuc.cagriId) return
    setCalisiyor(true)
    try {
      onGuncelle(await metinDuzelt(sonuc.cagriId, siraNo(i), metin))
      setFlagMesaji(metin.trim() ? 'Metin düzeltildi. Bu düzeltmeler ses tanımanın firmaya göre eğitilmesinde kullanılır.' : 'Düzeltme geri alındı.')
      setDuzenlenen(null)
    } catch (e) {
      setFlagMesaji(e instanceof Error ? e.message : String(e))
    } finally {
      setCalisiyor(false)
    }
  }

  async function satirIslem(govde: Parameters<typeof satirDuzenle>[1], mesaj: string) {
    if (!sonuc.cagriId) return
    setCalisiyor(true)
    try {
      onGuncelle(await satirDuzenle(sonuc.cagriId, govde))
      setFlagMesaji(mesaj)
      setSeciliFlag(null)
    } catch (e) {
      setFlagMesaji(e instanceof Error ? e.message : String(e))
    } finally {
      setCalisiyor(false)
    }
  }
  function kelimeTikla(i: number, j: number, bas: number) {
    if (bolMod) {
      if (j === 0) return setFlagMesaji('Satırın ilk kelimesinden bölünmez; yeni satırın İLK kelimesine tıkla.')
      const k = sonuc.siralar[i].kelimeler
      return satirIslem({ islem: 'bol', sira_no: siraNo(i), kelime_bas: j },
        `Bölündü: “…${k[j - 1].metin}” | “${k[j].metin}…” — şimdi yeni satırın konuşmacısını seç.`)
    }
    if (!ekleMod) return saniyeyeGit(bas)
    // ilk tıklama başlangıç; aynı sırada ikinci tıklama aralığı tamamlar; sonrakiler yeni seçim
    setSecim((s) => s && s.sira === i && s.bas === s.bit && j !== s.bas
      ? { sira: i, bas: Math.min(s.bas, j), bit: Math.max(s.bas, j) }
      : { sira: i, bas: j, bit: j })
  }
  function flagEkle(tur: FlagTuru) {
    if (!secim) return
    const kel = sonuc.siralar[secim.sira].kelimeler.slice(secim.bas, secim.bit + 1).map((k) => k.metin).join(' ')
    uygula({ islem: 'flag_ekle', sira_no: siraNo(secim.sira), kelime_bas: secim.bas, kelime_bit: secim.bit, tur },
      `Eklendi: ${bilgi(tur).ad} “${kel}”`)
    setSecim(null)
  }
  function rolDegistir(i: number, rol: (typeof ROLLER)[number]) {
    uygula({ islem: 'konusmaci', sira_no: siraNo(i), konusmaci: rol }, `${sureYaz(sonuc.siralar[i].bas)} sırası artık: ${KONUSMACI[rol]}`)
  }
  async function rolleriCevir() {
    if (!sonuc.cagriId) return
    setCalisiyor(true)
    try {
      onGuncelle(await rolleriDegistir(sonuc.cagriId))
      setFlagMesaji('Müşteri ve temsilci satırları yer değiştirdi (tekrar basarsan geri alır).')
    } catch (e) {
      setFlagMesaji(e instanceof Error ? e.message : String(e))
    } finally {
      setCalisiyor(false)
    }
  }
  const duzeltmeler = sonuc.duzeltmeler ?? []
  const durumu = (f: Flag): 'onayli' | 'elle' | null => {
    const ayni = duzeltmeler.filter((d) => d.sira_no === siraNo(f.siraIndex) && d.kelime_bas === f.kelimeBas && d.kelime_bit === f.kelimeBit)
    if (ayni.some((d) => d.karar === 'eksik' || d.karar === 'tur_degisti')) return 'elle'
    return ayni.some((d) => d.karar === 'dogru') ? 'onayli' : null
  }

  const flagler = useMemo(() => flagleriCikar(sonuc), [sonuc])
  const [gizli, setGizli] = useState<Set<FlagTuru>>(new Set()) // kapatılan türler (özel türler sonradan eklenebilir)
  const [zaman, setZaman] = useState(0)
  const [seciliFlag, setSeciliFlag] = useState<Flag | null>(null)
  const ses = useRef<HTMLAudioElement>(null)
  const siraRef = useRef<(HTMLDivElement | null)[]>([])

  const gorunen = flagler.filter((f) => !gizli.has(f.tur))
  const sayilar = Object.fromEntries(FLAG_TURLERI.map((t) => [t, flagler.filter((f) => f.tur === t).length])) as Record<FlagTuru, number>
  // özel türlerden yalnız bu çağrıda geçenler özet kartı olur (yerleşik dördü hep görünür)
  const kartTurleri = FLAG_TURLERI.filter((t) => bilgi(t).yerlesik || sayilar[t] > 0)

  function git(f: Flag) {
    setSeciliFlag(f)
    setZaman(f.bas)
    if (ses.current) {
      ses.current.currentTime = f.bas
      ses.current.play().catch(() => {})
    }
    siraRef.current[f.siraIndex]?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  // Flag Arama'dan bir flag'e tıklanarak gelindiyse o flag seçili açılır ve metinde ona kayılır
  useEffect(() => {
    if (!odak || odak.id !== sonuc.cagriId || !flagler.length) return
    const en = flagler.reduce((a, b) => (Math.abs(b.bas - odak.bas) < Math.abs(a.bas - odak.bas) ? b : a))
    const t = setTimeout(() => {
      setSeciliFlag(en)
      setZaman(en.bas)
      siraRef.current[en.siraIndex]?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }, 150)
    return () => clearTimeout(t)
  }, [odak?.n, sonuc.cagriId]) // eslint-disable-line react-hooks/exhaustive-deps

  function saniyeyeGit(sn: number) {
    setZaman(sn)
    if (ses.current) ses.current.currentTime = sn
  }

  function filtreDegistir(t: FlagTuru) {
    setGizli((eski) => {
      const yeni = new Set(eski)
      if (yeni.has(t)) yeni.delete(t)
      else if (kartTurleri.some((x) => x !== t && !yeni.has(x))) yeni.add(t) // en az bir tür açık kalsın
      return yeni
    })
  }

  function jsonIndir() {
    const cikti = {
      dosya: sonuc.dosya,
      sure: sonuc.sure,
      flagler: flagler.map(({ tur, metin, bas, bit, siraIndex }) => ({
        tur, metin, baslangic: sureYaz(bas), bitis: sureYaz(bit), bas, bit, konusmaci: sonuc.siralar[siraIndex].konusmaci,
      })),
    }
    indir(sonuc.dosya.replace(/\.[^.]+$/, '') + '_flagler.json', JSON.stringify(cikti, null, 2))
  }

  return (
    <div className="sonuc">
      <div className="sonuc-ust">
        <div>
          <h2 className="dosya-adi">{sonuc.dosya}</h2>
          <div className="soluk kucuk sonuc-meta">
            <span>{sureYaz(sonuc.sure)} · {sonuc.siralar.length} konuşma sırası · {flagler.length} flag</span>
            {duzenlenebilir && (
              <span className="meta-yardim">
                Nasıl düzeltirim?
                <Yardim>
                  <b>Yanlış flag:</b> flag kartında ✗ Yanlış (ya da metindeki ×). <b>Doğruysa</b> ✓ Doğru: inceleme
                  sayılır. <b>Tür yanlış:</b> kartta Tür… <b>Kaçan flag:</b> Flag ekle, sonra metinde ilk ve son kelime;
                  aynı ifade bütün çağrılarda aransın istersen oradan kelime listesine de ekle. <b>Konuşmacı yanlış:</b>{' '}
                  satırın başındaki ad; iki kişi bir satıra karışmışsa Satır böl, yanlış bölündüyse ⤒.
                </Yardim>
              </span>
            )}
            {(sonuc.stt_motoru || (sonuc.model_surumu && sonuc.model_surumu !== 'yok')) && (
              <details className="teknik">
                <summary>Teknik bilgi</summary>
                {sonuc.stt_motoru && <span>Ses tanıma: {sonuc.stt_motoru}</span>}
                {sonuc.model_surumu && sonuc.model_surumu !== 'yok' && <span>Flag modeli: {sonuc.model_surumu}</span>}
              </details>
            )}
          </div>
          {duzenlenebilir && (() => {
            const say = (k: string) => duzeltmeler.filter((d) => d.karar === k).length
            const dogru = say('dogru'), yanlis = say('yanlis'), tur = say('tur_degisti'), eksik = say('eksik')
            if (dogru + yanlis + tur + eksik === 0) return null
            const bulunan = dogru + yanlis + tur
            return (
              <p className="kucuk" role="status">
                Bu çağrıdaki incelemen: {dogru} doğru · {yanlis} yanlış · {tur} türü yanlış · {eksik} kaçırılmış
                {bulunan > 0 && <> → modelin incelenen flag'lerinde isabeti <b>%{Math.round((100 * dogru) / bulunan)}</b></>}
                {say('konusmaci') > 0 && ` · ${say('konusmaci')} konuşmacı düzeltmesi`}
              </p>
            )
          })()}
          {flagMesaji && <p className="kucuk soluk" role="status">{flagMesaji}</p>}
          {sonuc.ornek && <p className="uyari">Bu bir ÖRNEK sonuçtur (uydurma çağrı), gerçek analiz değildir.</p>}
          {sonuc.model_surumu === 'yok' && (
            <p className="uyari">Flag modeli yüklü değil: metin gerçek, ama flag tespiti yapılmadı.</p>
          )}
          {!sonuc.ornek && sonuc.siralar.length === 0 && (
            <p className="uyari">Kayıtta konuşma bulunamadı ya da STT modeli yüklü değil.</p>
          )}
        </div>
        <div className="dugmeler sonuc-eylemler">
          <button className="dugme ikincil" onClick={onYeni} title="Çağrı listesine ve yükleme ekranına dön">← Çağrılar</button>
          <span className="dugme-ayrac" aria-hidden />
          {sonuc.cagriId && (
            <button className="dugme ikincil" onClick={flagle} disabled={flagleniyor}
              title="Saklanmış metni şimdiki flag modeliyle yeniden etiketle; ses tekrar metne çevrilmez">
              {flagleniyor ? 'Flag\'leniyor…' : 'Yeniden flag\'le'}
            </button>
          )}
          {duzenlenebilir && (
            <button className="dugme ikincil" disabled={calisiyor} onClick={rolleriCevir}
              title="Roller toptan ters bulunduysa (ör. giden aramada telefonu ilk açan müşteri): bütün Müşteri ve Temsilci satırlarını yer değiştir">
              Müşteri ↔ Temsilci
            </button>
          )}
          {duzenlenebilir && (
            <button className={`dugme ikincil${bolMod ? ' etkin' : ''}`} aria-pressed={bolMod}
              onClick={() => { setBolMod(!bolMod); setEkleMod(false); setSecim(null) }}
              title="İki kişinin karıştığı satırı böl: yeni satırın ilk kelimesine tıkla">
              {bolMod ? 'Bölmeyi bitir' : 'Satır böl'}
            </button>
          )}
          {duzenlenebilir && (
            <button className={`dugme ikincil${ekleMod ? ' etkin' : ''}`} aria-pressed={ekleMod}
              onClick={() => { setEkleMod(!ekleMod); setBolMod(false); setSecim(null) }}
              title="Modelin kaçırdığı flag'i ekle: metinde ilk ve son kelimeye tıkla, sonra türü seç">
              {ekleMod ? 'Eklemeyi bitir' : 'Flag ekle'}
            </button>
          )}
          <span className="dugme-ayrac" aria-hidden />
          <button className="dugme ikincil" onClick={jsonIndir} title="Bu çağrının flag'lerini dosya olarak indir">İndir (JSON)</button>
          {sonuc.cagriId && (
            <button className={`dugme ikincil sil-dugme${silOnay ? ' tehlike' : ''}`} onClick={sil} onBlur={() => setSilOnay(false)}
              title="KVKK silme talebi: ses, metin ve flag'ler sunucudan kalıcı olarak silinir">
              {silOnay ? 'Emin misin? Tekrar tıkla' : 'Çağrıyı sil'}
            </button>
          )}
        </div>
      </div>

      <div className="ozet" role="group" aria-label="Türe göre flag sayıları (tıkla: gizle / göster)">
        {kartTurleri.map((t) => (
          <button
            key={t}
            className={`ozet-kart ${gizli.has(t) ? 'kapali' : ''}`}
            style={{ '--renk': bilgi(t).renk } as React.CSSProperties}
            onClick={() => filtreDegistir(t)}
            aria-pressed={!gizli.has(t)}
            title={gizli.has(t) ? `${bilgi(t).ad} flag'lerini göster` : `${bilgi(t).ad} flag'lerini gizle`}
          >
            <span className="ozet-sayi">{sayilar[t]}</span>
            <span className="ozet-ad">{bilgi(t).ad}</span>
          </button>
        ))}
      </div>

      <div className="oynatici">
        {sesUrl ? (
          <audio ref={ses} src={sesUrl} controls onTimeUpdate={(e) => setZaman(e.currentTarget.currentTime)} />
        ) : (
          <p className="soluk kucuk">Ses saklanmadığı için bu çağrı dinlenemiyor; zaman çizelgesine ya da bir flag'e tıklayarak metinde gezebilirsin.</p>
        )}
        <ZamanCizelgesi sonuc={sonuc} flagler={gorunen} zaman={zaman} onGit={saniyeyeGit} onFlag={git} />
      </div>

      <div className="iki-sutun">
        <section className={`transkript${ekleMod ? ' ekle-mod' : ''}${bolMod ? ' bol-mod' : ''}`} aria-label="Transkript">
          {bolMod && (
            <div className="secim-cubugu" role="status">
              <span>Bölmek istediğin yerde <b>yeni satırın ilk kelimesine</b> tıkla. Yanlış bölünen iki satırı
                birleştirmek için alttakinin solundaki <b>⤒</b> düğmesini kullan.</span>
            </div>
          )}
          {ekleMod && (
            <div className="secim-cubugu" role="status">
              {!secim ? (
                <span>Eklenecek flag'in <b>ilk</b> kelimesine, sonra <b>son</b> kelimesine tıkla (tek kelimeyse bir kez).</span>
              ) : FLAGSIZ_ROLLER.includes(sonuc.siralar[secim.sira].konusmaci) ? (
                <span>Bu sıra anons; flag eklemek için önce konuşmacıyı Müşteri ya da Temsilci yap.</span>
              ) : (
                <>
                  <span className="secim-metin">“{sonuc.siralar[secim.sira].kelimeler.slice(secim.bas, secim.bit + 1).map((k) => k.metin).join(' ')}”</span>
                  {sonuc.siralar[secim.sira].konusmaci === 'TEMSILCI' && (
                    <span className="soluk kucuk">Temsilci sözüne yalnız temsilcide aranan türler (Küfür ve öyle tanımlanmış özel türler) eklenir; söz müşterinin ise önce satırın konuşmacısını Müşteri yap.</span>
                  )}
                  {FLAG_TURLERI.filter((t) => turAranir(t, sonuc.siralar[secim.sira].konusmaci)).map((t) => (
                    <button key={t} className="mini" style={{ '--renk': bilgi(t).renk } as React.CSSProperties}
                      disabled={calisiyor} onClick={() => flagEkle(t)}>{bilgi(t).ad}</button>
                  ))}
                  <button className="mini" onClick={() => setSecim(null)}>Vazgeç</button>
                  {sonuc.cagriId && (
                    <div className="secim-liste">
                      <span className="soluk kucuk">Bütün çağrılar için kelime listesine ekle:</span>
                      <select className="mini" value={listeTuru} onChange={(e) => setListeTuru(e.target.value)} aria-label="Liste türü">
                        {FLAG_TURLERI.map((t) => <option key={t} value={t}>{bilgi(t).ad}</option>)}
                      </select>
                      <button className="mini" disabled={calisiyor || flagleniyor} onClick={() => void listeyeEkle('ara')}>Aranacaklara ekle</button>
                      <button className="mini" disabled={calisiyor || flagleniyor} onClick={() => void listeyeEkle('haric')}>Hariç tut</button>
                      {!turAranir(listeTuru, sonuc.siralar[secim.sira].konusmaci) && (
                        <span className="soluk kucuk">
                          Not: {bilgi(listeTuru).ad} {sonuc.siralar[secim.sira].konusmaci === 'TEMSILCI' ? 'temsilci' : 'müşteri'} sözünde
                          aranmıyor; bu satırda flag çıkmaz. Kelime Listeleri'nde “Müşteri ve temsilcide” aranan bir tür kullan.
                        </span>
                      )}
                    </div>
                  )}
                </>
              )}
              {!secim && listeMesaji && <span className="kucuk">{listeMesaji}</span>}
            </div>
          )}
          {sonuc.siralar.map((s, i) => (
            <div
              key={i}
              ref={(el) => { siraRef.current[i] = el }}
              className={`sira ${rolSinifi(s.konusmaci)} ${zaman >= s.bas && zaman <= s.bit ? 'calan' : ''}`}
            >
              <div className="sira-bas">
                {duzenlenebilir ? (
                  <select className="konusmaci rol-sec" value={s.konusmaci} disabled={calisiyor}
                    aria-label="Konuşmacıyı düzelt" title="Konuşmacı yanlışsa buradan düzelt"
                    onChange={(e) => rolDegistir(i, e.target.value as (typeof ROLLER)[number])}>
                    {!(ROLLER as readonly string[]).includes(s.konusmaci) && (
                      <option value={s.konusmaci}>{KONUSMACI[s.konusmaci] ?? s.konusmaci}</option>
                    )}
                    {ROLLER.map((r) => <option key={r} value={r}>{KONUSMACI[r]}</option>)}
                  </select>
                ) : (
                  <span className="konusmaci">{KONUSMACI[s.konusmaci] ?? s.konusmaci}</span>
                )}
                <button className="zaman zaman-dugme" onClick={() => saniyeyeGit(s.bas)}>{sureYaz(s.bas)}</button>
                {duzenlenebilir && (
                  <button className="mini metin-duzelt" disabled={calisiyor} aria-label="Metni düzelt"
                    title="Ses tanıma yanlış yazmışsa metni düzelt (düzeltmeler ses tanımanın firmaya göre eğitilmesinde kullanılır)"
                    onClick={() => setDuzenlenen({ i, metin: s.duzeltme?.metin ?? s.kelimeler.map((k) => k.metin).join(' ') })}>✎</button>
                )}
                {duzenlenebilir && i > 0 && (
                  <button className="mini birlestir" disabled={calisiyor} title="Bu satırı bir öncekiyle birleştir"
                    aria-label="Öncekiyle birleştir"
                    onClick={() => satirIslem({ islem: 'birlestir', sira_no: siraNo(i) }, 'Satır bir öncekiyle birleştirildi.')}>⤒</button>
                )}
              </div>
              {duzenlenen?.i === i ? (
                <form className="metin-duzenle" onSubmit={(e) => { e.preventDefault(); void metniKaydet(i, duzenlenen.metin) }}>
                  <textarea value={duzenlenen.metin} rows={2} autoFocus disabled={calisiyor} aria-label="Düzeltilmiş metin"
                    onChange={(e) => setDuzenlenen({ i, metin: e.target.value })}
                    onKeyDown={(e) => {
                      if (e.key === 'Escape') setDuzenlenen(null)
                      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void metniKaydet(i, duzenlenen.metin) }
                    }} />
                  <div className="dugmeler">
                    <button className="mini" type="submit" disabled={calisiyor}>Kaydet</button>
                    <button className="mini" type="button" onClick={() => setDuzenlenen(null)}>Vazgeç</button>
                    {s.duzeltme && (
                      <button className="mini" type="button" disabled={calisiyor} onClick={() => void metniKaydet(i, '')}
                        title={`Ses tanımanın yazdığına dön: “${s.duzeltme.stt}”`}>Düzeltmeyi geri al</button>
                    )}
                    <span className="soluk kucuk">Duyduğunuzu yazın; kelime sayısı aynı kalırsa flag'ler de yeni metne göre güncellenir.</span>
                  </div>
                </form>
              ) : (
              <p className="sira-metin">
                {s.duzeltme && !s.duzeltme.kelimeler_guncel && (
                  <>
                    <span className="duzeltilmis-metin"><span className="duz-etiket">Düzeltilmiş</span>{s.duzeltme.metin}</span>
                    <span className="duz-etiket soluk" title="Flag'ler ses tanımanın yazdığı metne göre (kelime sayısı değişti)">Ses tanıma</span>
                  </>
                )}
                {gruplar(s.kelimeler.map((k) => k.etiket)).map((g) => {
                  const kelimeler = s.kelimeler.slice(g.bas, g.bit + 1).map((k, n) => {
                    const j = g.bas + n
                    const secili = secim?.sira === i && j >= secim.bas && j <= secim.bit
                    return (
                      <span key={j}>
                        {n > 0 && ' '}
                        <span
                          className={`kelime ${zaman >= k.bas && zaman < k.bit ? 'su-an' : ''} ${secili ? 'secim' : ''} ${k.stt_guven != null && k.stt_guven < ESIKLER.stt_dusuk_guven ? 'stt-supheli' : ''}`}
                          onClick={() => kelimeTikla(i, j, k.bas)}
                          title={k.stt_guven != null && k.stt_guven < ESIKLER.stt_dusuk_guven ? `Ses tanıma bu kelimeden emin değil (%${Math.round(k.stt_guven * 100)}): sesi dinleyip kontrol edin` : undefined}
                        >
                          {k.metin}
                        </span>
                      </span>
                    )
                  })
                  const goster = g.tur && !gizli.has(g.tur) && !FLAGSIZ_ROLLER.includes(s.konusmaci)
                  if (!g.tur || !goster) return <span key={g.bas}>{kelimeler} </span>
                  const secili = seciliFlag?.siraIndex === i && seciliFlag.kelimeBas === g.bas
                  const bu = flagler.find((f) => f.siraIndex === i && f.kelimeBas === g.bas)
                  const kaynak = s.kelimeler[g.bas]?.kaynak
                  const listeden = kaynak === 'sozluk' || kaynak === 'liste'
                  const anlamdan = kaynak === 'anlam'
                  const gv = s.kelimeler.slice(g.bas, g.bit + 1).map((k) => k.guven).filter((x): x is number => x != null)
                  const guven = gv.length === g.bit - g.bas + 1 ? gv.reduce((a, b) => a + b, 0) / gv.length : null
                  const emin = guven == null || guven >= ESIKLER.dusuk_guven
                  return (
                    <span key={g.bas}>
                      <mark
                        className={`flag ${secili ? 'secili' : ''}`}
                        style={{ '--renk': bilgi(g.tur).renk } as React.CSSProperties}
                        title={listeden ? `${bilgi(g.tur).ad} (${kaynak === 'liste' ? 'kelime listesinden' : 'küfür listesinden; model kaçırmıştı'})`
                          : anlamdan ? `${bilgi(g.tur).ad} (türün tanımından, anlamdan bulundu${guven != null ? ` · olasılık %${Math.round(guven * 100)}` : ''}) — kontrol edin`
                          : `${bilgi(g.tur).ad}${guven != null ? ` · model güveni %${Math.round(guven * 100)}${emin ? '' : ' — emin değil, kontrol edin'}` : ''}`}
                      >
                        {kelimeler}
                        <sup className="flag-etiket">{bilgi(g.tur).kisa}{listeden ? ' · liste' : anlamdan ? ' · anlam' : ''}{!emin ? ' ?' : ''}</sup>
                        {duzenlenebilir && bu && (
                          <button className="flag-kaldir" disabled={calisiyor} title="Bu flag yanlış: kaldır"
                            aria-label={`${bilgi(g.tur).ad} flag'ini kaldır`}
                            onClick={(e) => { e.stopPropagation(); flagIslemi(bu, 'flag_sil') }}>×</button>
                        )}
                      </mark>{' '}
                    </span>
                  )
                })}
                {s.duzeltme && (
                  <span className="duzeltildi-rozet" title={`Ses tanıma şöyle yazmıştı: “${s.duzeltme.stt}”${s.duzeltme.kelimeler_guncel ? '' : ' — kelime sayısı değiştiği için flag\'ler eski metne göre'}`}>
                    düzeltildi
                  </span>
                )}
              </p>
              )}
            </div>
          ))}
        </section>

        <aside className="flag-liste" aria-label="Flag listesi">
          <h3>Flag'ler <span className="soluk">({gorunen.length})</span></h3>
          {gorunen.length === 0 && <p className="soluk kucuk">Bu filtrede flag yok.</p>}
          <ol>
            {gorunen.map((f, i) => {
              const d = duzenlenebilir ? durumu(f) : null
              return (
                <li key={i}>
                  <div
                    className={`flag-satir ${seciliFlag === f ? 'secili' : ''}`}
                    style={{ '--renk': bilgi(f.tur).renk } as React.CSSProperties}
                  >
                    <button className="flag-ana" onClick={() => git(f)}>
                      <span className="flag-ust">
                        <span className="rozet">
                          {bilgi(f.tur).ad}
                          {sonuc.siralar[f.siraIndex].konusmaci === 'TEMSILCI' && <span className="kim"> · temsilci</span>}
                        </span>
                        <span className="zaman">{sureYaz(f.bas)}</span>
                      </span>
                      <span className="flag-metin">“{f.metin}”</span>
                      <FlagNeden kelimeler={sonuc.siralar[f.siraIndex].kelimeler.slice(f.kelimeBas, f.kelimeBit + 1)} />
                    </button>
                    {duzenlenebilir && (
                      <div className="flag-eylemler">
                        {d ? (
                          <span className="durum-rozet">{d === 'onayli' ? '✓ onaylandı' : 'elle düzeltildi'}</span>
                        ) : (
                          <button className="mini" disabled={calisiyor} onClick={() => flagIslemi(f, 'flag_dogru')}
                            title="Bu flag doğru">✓ Doğru</button>
                        )}
                        <button className="mini" disabled={calisiyor} onClick={() => flagIslemi(f, 'flag_sil')}
                          title="Bu flag yanlış: kaldır">✗ Yanlış</button>
                        <select className="mini" value="" disabled={calisiyor} aria-label="Türü değiştir"
                          onChange={(e) => e.target.value && flagIslemi(f, 'flag_tur', e.target.value as FlagTuru)}>
                          <option value="">Tür…</option>
                          {FLAG_TURLERI.filter((t) => t !== f.tur && turAranir(t, sonuc.siralar[f.siraIndex].konusmaci)).map((t) => (
                            <option key={t} value={t}>{bilgi(t).ad}</option>
                          ))}
                        </select>
                      </div>
                    )}
                  </div>
                </li>
              )
            })}
          </ol>
        </aside>
      </div>
    </div>
  )
}

/** Flag'i ne buldu ve ne kadar emin: kartta tek satır ("model · %68 · kontrol edin"). */
function FlagNeden({ kelimeler }: { kelimeler: AnalizSonucu['siralar'][number]['kelimeler'] }) {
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

function ZamanCizelgesi({ sonuc, flagler, zaman, onGit, onFlag }: {
  sonuc: AnalizSonucu
  flagler: Flag[]
  zaman: number
  onGit: (sn: number) => void
  onFlag: (f: Flag) => void
}) {
  const yuzde = (sn: number) => `${(sn / sonuc.sure) * 100}%`
  return (
    <div className="cizelge-kap">
      <div
        className="cizelge"
        onClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect()
          onGit(((e.clientX - r.left) / r.width) * sonuc.sure)
        }}
        role="slider"
        aria-label="Zaman çizelgesi"
        aria-valuemin={0}
        aria-valuemax={sonuc.sure}
        aria-valuenow={Math.round(zaman)}
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'ArrowRight') onGit(Math.min(sonuc.sure, zaman + 5))
          if (e.key === 'ArrowLeft') onGit(Math.max(0, zaman - 5))
        }}
      >
        {sonuc.siralar.map((s, i) => (
          <div
            key={i}
            className={`cizelge-sira ${rolSinifi(s.konusmaci)}`}
            style={{ left: yuzde(s.bas), width: yuzde(s.bit - s.bas) }}
          />
        ))}
        {flagler.map((f, i) => (
          <button
            key={i}
            className="cizelge-flag"
            style={{ left: yuzde(f.bas), width: `max(6px, ${yuzde(f.bit - f.bas)})`, '--renk': bilgi(f.tur).renk } as React.CSSProperties}
            title={`${bilgi(f.tur).ad} · ${sureYaz(f.bas)} · ${f.metin}`}
            onClick={(e) => { e.stopPropagation(); onFlag(f) }}
          />
        ))}
        <div className="cizelge-imlec" style={{ left: yuzde(zaman) }} />
      </div>
      <div className="cizelge-alt soluk kucuk">
        <span>00:00</span>
        <span className="lejant"><i className="musteri" />Müşteri <i className="temsilci" />Temsilci</span>
        <span>{sureYaz(sonuc.sure)}</span>
      </div>
    </div>
  )
}

/** Kelimeleri flag öbekleri ve aradaki düz parçalar olarak gruplar. */
function gruplar(etiketler: string[]): { tur: FlagTuru | null; bas: number; bit: number }[] {
  const sonuc: { tur: FlagTuru | null; bas: number; bit: number }[] = []
  let i = 0
  for (const sp of etiketlerdenSpanlar(etiketler)) {
    if (sp.bas > i) sonuc.push({ tur: null, bas: i, bit: sp.bas - 1 })
    sonuc.push(sp)
    i = sp.bit + 1
  }
  if (i < etiketler.length) sonuc.push({ tur: null, bas: i, bit: etiketler.length - 1 })
  return sonuc
}
