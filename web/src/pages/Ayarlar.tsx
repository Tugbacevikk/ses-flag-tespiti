import { useEffect, useMemo, useRef, useState } from 'react'
import { ESIKLER, sistemAyarlari, sistemAyarlariKaydet, type CanliAyar } from '../api'
import { bildir } from '../lib/bildirim'
import { AyarTasima } from './Sistem'

type Deger = number | boolean

/** Bölümler: sunucudaki ayar grupları bu sırayla ve bu açıklamalarla gösterilir; bilinmeyen grup sona eklenir. */
const BOLUMLER: { grup: string; id: string; aciklama: string }[] = [
  { grup: "Flag'ler", id: 'flagler', aciklama: 'Modelin bulduğu flag\'lerin ne zaman "kontrol edin" diye işaretleneceği ve hangi filtrelerden geçeceği.' },
  { grup: 'Anlamdan bul', id: 'anlam', aciklama: 'Tanımı yazılmış özel türlerde, kelime listesinde olmayan cümlelerin anlamdan bulunması.' },
  { grup: 'Ses tanıma', id: 'ses-tanima', aciklama: 'Ses tanımanın emin olmadığı kelimelerin metinde nasıl gösterileceği.' },
  { grup: 'Kapasite', id: 'kapasite', aciklama: 'Ekran kartı olmayan sunucularda çağrı sayısı yetişmiyorsa işi hafifletmek için.' },
  { grup: 'Yükleme', id: 'yukleme', aciklama: 'Sisteme gelen ses dosyalarının sınırları.' },
  { grup: 'Veri saklama', id: 'saklama', aciklama: 'Ses ve metnin ne kadar tutulacağı (KVKK). Temizlik her gece kendiliğinden çalışır.' },
]
const TASIMA_ID = 'tasima'
const HIZLI: Record<string, number[]> = { max_sure_dk: [30, 60, 120], ses_saklama_gun: [7, 30, 90], metin_saklama_gun: [90, 180, 365] }

const yuzde = (x: number) => `%${Math.round(x * 100)}`
const ayarYaz = (a: CanliAyar, d: Deger) =>
  a.tur === 'oran' ? yuzde(d as number) : a.tur === 'sayi' ? `${d} ${a.birim ?? ''}`.trim() : d ? 'Açık' : 'Kapalı'
const tarih = (s: string) => new Date(s).toLocaleString('tr-TR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })

/** Ayarlar: arayüzden değişen, yeniden başlatma gerektirmeyen ayarlar ve ayar dosyası taşıma. */
export default function Ayarlar({ onTurlerDegisti }: { onTurlerDegisti: () => void }) {
  const [canli, setCanli] = useState<CanliAyar[] | null>(null)
  const [hata, setHata] = useState<string | null>(null)
  const [taslak, setTaslak] = useState<Record<string, Deger>>({})
  const [kaydediliyor, setKaydediliyor] = useState(false)
  const [aktif, setAktif] = useState<string>(BOLUMLER[0].id)

  useEffect(() => {
    sistemAyarlari().then((v) => { setCanli(v.canli); setHata(null) }).catch((e: Error) => setHata(e.message))
  }, [])

  const bolumler = useMemo(() => {
    if (!canli) return []
    const bilinen = BOLUMLER.map((b) => ({ ...b, ayarlar: canli.filter((a) => a.grup === b.grup) })).filter((b) => b.ayarlar.length)
    const diger = canli.filter((a) => !BOLUMLER.some((b) => b.grup === a.grup))
    return diger.length ? [...bilinen, { grup: 'Diğer', id: 'diger', aciklama: '', ayarlar: diger }] : bilinen
  }, [canli])

  const degisenler = useMemo(() => Object.entries(taslak).filter(([k, v]) => canli?.find((a) => a.anahtar === k)?.deger !== v), [taslak, canli])

  // menüde, ekranda görünen bölüm işaretli olsun
  const izleyici = useRef<IntersectionObserver | null>(null)
  useEffect(() => {
    izleyici.current?.disconnect()
    izleyici.current = new IntersectionObserver((girdiler) => {
      const gorunen = girdiler.filter((g) => g.isIntersecting).sort((x, y) => x.boundingClientRect.top - y.boundingClientRect.top)[0]
      if (gorunen) setAktif(gorunen.target.id)
    }, { rootMargin: '-80px 0px -60% 0px' })
    document.querySelectorAll('.ayar-bolum').forEach((b) => izleyici.current!.observe(b))
    return () => izleyici.current?.disconnect()
  }, [bolumler.length])

  async function kaydet(degerler: Record<string, Deger | null>, mesaj: string) {
    setKaydediliyor(true)
    try {
      const r = await sistemAyarlariKaydet(degerler)
      setCanli(r.canli)
      setTaslak({})
      for (const a of r.canli) if (a.anahtar in ESIKLER) (ESIKLER as Record<string, number>)[a.anahtar] = a.deger as number
      bildir(mesaj, 'basari')
    } catch (e) {
      const m = e instanceof Error ? e.message : String(e)
      bildir(m.includes('(403)') ? 'Ayarları yalnız yönetici değiştirebilir.' : m, 'hata')
    } finally {
      setKaydediliyor(false)
    }
  }
  const hepsiniKaydet = () => void kaydet(Object.fromEntries(degisenler), `${degisenler.length} ayar kaydedildi; birkaç saniye içinde geçerli.`)

  // Ctrl/Cmd+S kaydeder, Esc taslağı bırakır
  useEffect(() => {
    const tus = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's' && degisenler.length) { e.preventDefault(); hepsiniKaydet() }
      if (e.key === 'Escape' && degisenler.length && !(e.target instanceof HTMLInputElement && e.target.type === 'number')) setTaslak({})
    }
    window.addEventListener('keydown', tus)
    return () => window.removeEventListener('keydown', tus)
  })

  return (
    <div className="ayarlar">
      <header className="sayfa-baslik">
        <div>
          <h1>Ayarlar</h1>
          <p className="soluk">Değişiklikler yeniden başlatma gerektirmez; kaydettikten birkaç saniye sonra bütün işçilerde geçerli olur.
            Kurulumda belirlenen ayarlar (modeller, veritabanı, maskeleme) Sistem sayfasında görünür.</p>
        </div>
      </header>

      <nav className="ayar-menu" aria-label="Ayar bölümleri">
        {bolumler.map((b) => {
          const n = degisenler.filter(([k]) => b.ayarlar.some((a) => a.anahtar === k)).length
          return (
            <a key={b.id} href={`#${b.id}`} className={aktif === b.id ? 'aktif' : ''}
              onClick={(e) => { e.preventDefault(); document.getElementById(b.id)?.scrollIntoView({ behavior: 'smooth' }); setAktif(b.id) }}>
              {b.grup}{n > 0 && <span className="degisti-say">{n} değişti</span>}
            </a>
          )
        })}
        {canli && (
          <a href={`#${TASIMA_ID}`} className={aktif === TASIMA_ID ? 'aktif' : ''}
            onClick={(e) => { e.preventDefault(); document.getElementById(TASIMA_ID)?.scrollIntoView({ behavior: 'smooth' }); setAktif(TASIMA_ID) }}>
            Ayar dosyası
          </a>
        )}
      </nav>

      <div className="ayar-bolumler">
        {hata && <div className="hata">{hata.includes('(403)') ? 'Ayarları yalnız yönetici görebilir.' : hata}</div>}
        {!canli && !hata && <div className="iskelet-kart" aria-busy="true" />}
        {bolumler.map((b) => (
          <section key={b.id} id={b.id} className="ayar-bolum" aria-labelledby={`${b.id}-b`}>
            <header>
              <h2 id={`${b.id}-b`}>{b.grup}</h2>
              {b.aciklama && <p>{b.aciklama}</p>}
            </header>
            <div className="ayar-kutu">
              {b.ayarlar.map((a) => (
                <AyarSatiri key={a.anahtar} a={a} deger={taslak[a.anahtar] ?? a.deger} mesgul={kaydediliyor}
                  degistir={(d) => setTaslak((t) => ({ ...t, [a.anahtar]: d }))}
                  varsayilanaDon={() => void kaydet({ [a.anahtar]: null }, `${a.baslik} varsayılana döndü (${ayarYaz(a, a.varsayilan)}).`)} />
              ))}
            </div>
          </section>
        ))}
        {canli && (
          <section id={TASIMA_ID} className="ayar-bolum" aria-labelledby="tasima-b">
            <header>
              <h2 id="tasima-b">Ayar dosyası</h2>
            </header>
            <AyarTasima onTurlerDegisti={onTurlerDegisti} />
          </section>
        )}
      </div>

      {degisenler.length > 0 && canli && (
        <div className="kaydet-cubugu" role="region" aria-label="Kaydedilmemiş değişiklikler" style={{ gridColumn: '1 / -1' }}>
          <span><b>{degisenler.length}</b> değişiklik kaydedilmedi</span>
          <span className="soluk kucuk">
            {degisenler.map(([k, v]) => {
              const a = canli.find((x) => x.anahtar === k)!
              return `${a.baslik}: ${ayarYaz(a, a.deger)} → ${ayarYaz(a, v)}`
            }).join(' · ')}
          </span>
          <div className="dugmeler">
            <button className="dugme ikincil" disabled={kaydediliyor} onClick={() => setTaslak({})}>Vazgeç <kbd>Esc</kbd></button>
            <button className="dugme" disabled={kaydediliyor} onClick={hepsiniKaydet}>{kaydediliyor ? 'Kaydediliyor…' : 'Kaydet'}</button>
          </div>
        </div>
      )}
    </div>
  )
}

function AyarSatiri({ a, deger, mesgul, degistir, varsayilanaDon }: {
  a: CanliAyar; deger: Deger; mesgul: boolean; degistir: (d: Deger) => void; varsayilanaDon: () => void
}) {
  const kirli = deger !== a.deger
  const id = `ayar-${a.anahtar}`
  const oran = (x: number) => ((x - a.en_az) / (a.en_cok - a.en_az)) * 100
  return (
    <div className={`ayar-satir ${kirli ? 'kirli' : ''}`}>
      <div>
        <h3>
          <label htmlFor={id}>{a.baslik}</label>
          {a.degisti && !kirli && <span className="degisti-etiket" title="Varsayılandan farklı">varsayılan değil</span>}
        </h3>
        <p className="ayar-aciklama soluk">{a.aciklama}</p>
        {a.ipucu && <p className="ayar-ipucu"><span className="ipucu-ikon" aria-hidden>i</span><span>{a.ipucu}</span></p>}
        <div className="ayar-alt">
          <span>{a.etki} Varsayılan: <b>{ayarYaz(a, a.varsayilan)}</b>
            {a.degisti && a.zaman && <> · {a.degistiren ? `${a.degistiren}, ` : ''}{tarih(a.zaman)}</>}</span>
          {a.degisti && !kirli && (
            <button className="dugme metin kucuk" disabled={mesgul} onClick={varsayilanaDon}>Varsayılana dön</button>
          )}
        </div>
      </div>
      <div className="ayar-kontrol">
        {a.tur === 'acik_kapali' && (
          <button id={id} role="switch" aria-checked={!!deger} className={`anahtar ${deger ? 'acik' : ''}`}
            disabled={mesgul} onClick={() => degistir(!deger)}>
            <span className="anahtar-yazi">{deger ? 'Açık' : 'Kapalı'}</span>
            <span className="anahtar-iz"><span className="anahtar-top" /></span>
          </button>
        )}
        {a.tur === 'oran' && (
          <>
            <span className="ayar-deger" aria-hidden>{yuzde(deger as number)}</span>
            <div className="kaydirac">
              <input id={id} type="range" min={a.en_az} max={a.en_cok} step={a.adim} value={deger as number}
                disabled={mesgul} aria-valuetext={yuzde(deger as number)}
                style={{ ['--dolu' as string]: `${oran(deger as number)}%` }}
                onChange={(e) => degistir(Number(e.target.value))} />
              <span className="varsayilan-isaret" title={`Varsayılan ${yuzde(a.varsayilan as number)}`}
                style={{ left: `${oran(a.varsayilan as number)}%` }} />
              <div className="kaydirac-alt soluk"><span>{yuzde(a.en_az)}</span><span>{yuzde(a.en_cok)}</span></div>
            </div>
          </>
        )}
        {a.tur === 'sayi' && <SayiGiris key={String(deger)} a={a} id={id} deger={deger as number} mesgul={mesgul} degistir={degistir} />}
      </div>
    </div>
  )
}

function SayiGiris({ a, id, deger, mesgul, degistir }: { a: CanliAyar; id: string; deger: number; mesgul: boolean; degistir: (d: number) => void }) {
  const [yazi, setYazi] = useState(String(deger)) // değer dışarıdan değişince bileşen key ile yeniden kurulur
  const sinirla = (x: number) => Math.min(a.en_cok, Math.max(a.en_az, Math.round(x)))
  const bitir = () => {
    const x = Number(yazi.replace(',', '.'))
    if (Number.isFinite(x) && yazi.trim()) degistir(sinirla(x))
    else setYazi(String(deger))
  }
  return (
    <>
      <div className="sayi-giris">
        <button type="button" disabled={mesgul || deger <= a.en_az} aria-label="Azalt" onClick={() => degistir(sinirla(deger - a.adim))}>−</button>
        <input id={id} type="number" inputMode="numeric" min={a.en_az} max={a.en_cok} step={a.adim} value={yazi} disabled={mesgul}
          onChange={(e) => setYazi(e.target.value)} onBlur={bitir}
          onKeyDown={(e) => { if (e.key === 'Enter') bitir() }} />
        <span>{a.birim}</span>
        <button type="button" disabled={mesgul || deger >= a.en_cok} aria-label="Artır" onClick={() => degistir(sinirla(deger + a.adim))}>+</button>
      </div>
      {HIZLI[a.anahtar] && (
        <div className="hizli-secim" role="group" aria-label="Hazır değerler">
          {HIZLI[a.anahtar].map((x) => (
            <button key={x} type="button" aria-pressed={deger === x} disabled={mesgul} onClick={() => degistir(x)}>{x} {a.birim}</button>
          ))}
        </div>
      )}
      <span className="soluk kucuk">{a.en_az}–{a.en_cok} {a.birim}</span>
    </>
  )
}
