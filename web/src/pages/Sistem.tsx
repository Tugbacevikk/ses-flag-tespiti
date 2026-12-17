import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ESIKLER, ayarlariGetir, ayarlariYukle, sistemAyarlari, sistemAyarlariKaydet, sistemKontrolu,
  type CanliAyar, type KontrolSonucu, type SistemAyarlari,
} from '../api'
import { Yardim, bildir } from '../lib/bildirim'

type Deger = number | boolean
const yuzde = (x: number) => `%${Math.round(x * 100)}`
const yaz = (a: CanliAyar, d: Deger) => (a.tur === 'oran' ? yuzde(d as number) : d ? 'Açık' : 'Kapalı')
const tarih = (s: string) => new Date(s).toLocaleString('tr-TR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })

/** Sistem sayfası: durum denetimi, arayüzden değişen canlı ayarlar, sunucu ayarları ve ayar taşıma. */
export default function Sistem({ onTurlerDegisti }: { onTurlerDegisti: () => void }) {
  const [veri, setVeri] = useState<SistemAyarlari | null>(null)
  const [hata, setHata] = useState<string | null>(null)
  const [taslak, setTaslak] = useState<Record<string, Deger>>({})
  const [kaydediliyor, setKaydediliyor] = useState(false)

  const yukle = () => sistemAyarlari().then((v) => { setVeri(v); setHata(null) }).catch((e: Error) => setHata(e.message))
  useEffect(() => { void yukle() }, [])

  const degisenler = useMemo(() => Object.entries(taslak).filter(([k, v]) => {
    const a = veri?.canli.find((x) => x.anahtar === k)
    return a && a.deger !== v
  }), [taslak, veri])

  async function kaydet(degerler: Record<string, Deger | null>, mesaj: string) {
    setKaydediliyor(true)
    try {
      const r = await sistemAyarlariKaydet(degerler)
      setVeri((v) => (v ? { ...v, canli: r.canli } : v))
      setTaslak({})
      for (const a of r.canli) if (a.anahtar in ESIKLER) (ESIKLER as Record<string, number>)[a.anahtar] = a.deger as number
      bildir(mesaj)
    } catch (e) {
      const m = e instanceof Error ? e.message : String(e)
      bildir(m.includes('(403)') ? 'Ayarları yalnız yönetici değiştirebilir.' : m, 'hata')
    } finally {
      setKaydediliyor(false)
    }
  }

  const gruplar = useMemo(() => {
    const g = new Map<string, CanliAyar[]>()
    for (const a of veri?.canli ?? []) g.set(a.grup, [...(g.get(a.grup) ?? []), a])
    return [...g.entries()]
  }, [veri])

  return (
    <div className="sistem">
      <header className="sayfa-baslik">
        <div>
          <h1>Sistem ayarları</h1>
          <p className="soluk">
            Eşikleri ve filtreleri buradan değiştirin; yeniden başlatma gerekmez, birkaç saniye içinde bütün
            işçilerde geçerli olur. Sunucuya bağlı ayarlar (model, veritabanı, maskeleme) yalnız gösterilir.
          </p>
        </div>
      </header>

      <DurumKarti />

      {hata && <div className="hata">{hata}</div>}
      {!veri && !hata && <div className="iskelet-kart" aria-busy="true" />}

      {veri && (
        <section className="ayar-grup">
          <h2>Canlı ayarlar <span className="soluk kucuk">kaydedince birkaç saniye içinde geçerli</span></h2>
          <div className="ayar-izgara">
            {gruplar.flatMap(([, ayarlar]) => ayarlar).map((a) => (
              <AyarKarti key={a.anahtar} a={a} deger={taslak[a.anahtar] ?? a.deger} mesgul={kaydediliyor}
                degistir={(d) => setTaslak((t) => ({ ...t, [a.anahtar]: d }))}
                varsayilanaDon={() => void kaydet({ [a.anahtar]: null }, `${a.baslik} varsayılana döndü (${yaz(a, a.varsayilan)}).`)} />
            ))}
          </div>
        </section>
      )}

      {veri && (
        <section className="ayar-grup">
          <h2>Sunucu ayarları <span className="soluk kucuk">salt okunur · kurulumda ortam değişkeniyle ayarlanır</span></h2>
          <div className="salt-izgara">
            {veri.salt_okunur.map((s) => (
              <div key={s.baslik} className={`salt-kart ${s.uyari ? 'uyarili' : ''}`} title={s.aciklama}>
                <span className="salt-baslik">{s.baslik}</span>
                <span className="salt-deger">{s.deger}</span>
                <span className="soluk kucuk">{s.aciklama}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="ayar-grup">
        <h2>Ayarları taşı</h2>
        <AyarTasima onTurlerDegisti={onTurlerDegisti} />
      </section>

      {degisenler.length > 0 && (
        <div className="kaydet-cubugu" role="region" aria-label="Kaydedilmemiş değişiklikler">
          <span><b>{degisenler.length}</b> değişiklik kaydedilmedi</span>
          <span className="soluk kucuk">
            {degisenler.map(([k, v]) => {
              const a = veri!.canli.find((x) => x.anahtar === k)!
              return `${a.baslik}: ${yaz(a, a.deger)} → ${yaz(a, v)}`
            }).join(' · ')}
          </span>
          <div className="dugmeler">
            <button className="dugme ikincil" disabled={kaydediliyor} onClick={() => setTaslak({})}>Vazgeç</button>
            <button className="dugme" disabled={kaydediliyor}
              onClick={() => void kaydet(Object.fromEntries(degisenler), 'Ayarlar kaydedildi; yeni analizlerde geçerli.')}>
              {kaydediliyor ? 'Kaydediliyor…' : 'Kaydet'}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

function AyarKarti({ a, deger, mesgul, degistir, varsayilanaDon }: {
  a: CanliAyar; deger: Deger; mesgul: boolean
  degistir: (d: Deger) => void; varsayilanaDon: () => void
}) {
  const kirli = deger !== a.deger
  const id = `ayar-${a.anahtar}`
  return (
    <div className={`ayar-kart ${kirli ? 'kirli' : ''}`}>
      <div className="ayar-ust">
        <div className="ayar-baslik-kap">
          <span className="ayar-grup-cip">{a.grup}</span>
          <label htmlFor={id} className="ayar-baslik">{a.baslik}</label>
        </div>
        {a.tur === 'acik_kapali' ? (
          <button id={id} role="switch" aria-checked={!!deger} className={`anahtar ${deger ? 'acik' : ''}`}
            disabled={mesgul} onClick={() => degistir(!deger)}>
            <span className="anahtar-yazi">{deger ? 'Açık' : 'Kapalı'}</span>
            <span className="anahtar-iz"><span className="anahtar-top" /></span>
          </button>
        ) : (
          <span className="ayar-deger">{yuzde(deger as number)}</span>
        )}
      </div>
      <p className="ayar-aciklama">{a.aciklama}</p>
      {a.tur === 'oran' && (
        <div className="kaydirac">
          <input id={id} type="range" min={a.en_az} max={a.en_cok} step={a.adim} value={deger as number}
            disabled={mesgul} aria-valuetext={yuzde(deger as number)}
            style={{ ['--dolu' as string]: `${(((deger as number) - a.en_az) / (a.en_cok - a.en_az)) * 100}%` }}
            onChange={(e) => degistir(Number(e.target.value))} />
          <span className="varsayilan-isaret" title={`Varsayılan ${yuzde(a.varsayilan as number)}`}
            style={{ left: `${(((a.varsayilan as number) - a.en_az) / (a.en_cok - a.en_az)) * 100}%` }} />
          <div className="kaydirac-alt soluk"><span>{yuzde(a.en_az)}</span><span>{yuzde(a.en_cok)}</span></div>
        </div>
      )}
      {a.ipucu && <p className="ayar-ipucu"><span className="ipucu-ikon" aria-hidden>i</span><span>{a.ipucu}</span></p>}
      <div className="ayar-alt soluk kucuk">
        <span>
          {a.etki} Varsayılan: <b>{yaz(a, a.varsayilan)}</b>
          {a.degisti && a.zaman && <> · {a.degistiren ? `${a.degistiren}, ` : ''}{tarih(a.zaman)} değiştirdi</>}
        </span>
        {a.degisti && !kirli && (
          <button className="dugme metin kucuk" disabled={mesgul} onClick={varsayilanaDon}>Varsayılana dön</button>
        )}
      </div>
    </div>
  )
}

const DURUM_SINIF: Record<KontrolSonucu['durum'], string> = { '✓': 'd-tamam', '!': 'd-uyari', '✗': 'd-sorun' }

function DurumKarti() {
  const [d, setD] = useState<{ hata: number; uyari: number; sonuclar: KontrolSonucu[] } | null>(null)
  const [hata, setHata] = useState<string | null>(null)
  const [bakiyor, setBakiyor] = useState(false)
  const [acik, setAcik] = useState(false)
  const bak = () => {
    setBakiyor(true)
    sistemKontrolu().then((x) => { setD(x); setHata(null); setAcik(x.hata > 0) })
      .catch((e: Error) => setHata(e.message.includes('(403)') ? 'Sistem denetimini yalnız yönetici görebilir.' : e.message))
      .finally(() => setBakiyor(false))
  }
  useEffect(bak, [])
  const tamam = d ? d.sonuclar.length - d.hata - d.uyari : 0
  const genel = !d ? 'd-kontrol' : d.hata ? 'd-sorun' : d.uyari ? 'd-uyari' : 'd-tamam'
  return (
    <section className={`durum-kart ${genel}`}>
      <div className="durum-ust">
        <div className="durum-ozet">
          <span className={`durum-buyuk ${genel}`} aria-hidden>{!d ? '…' : d.hata ? '✗' : d.uyari ? '!' : '✓'}</span>
          <div>
            <h2>{!d ? (hata ? 'Sistem denetimi' : 'Denetleniyor…') : d.hata ? `${d.hata} sorun var` : d.uyari ? 'Çalışıyor, bakılacak şeyler var' : 'Her şey yolunda'}</h2>
            {d && (
              <p className="soluk kucuk">
                <span className="nokta-say d-tamam">{tamam} sorunsuz</span>
                <span className="nokta-say d-uyari">{d.uyari} uyarı</span>
                <span className="nokta-say d-sorun">{d.hata} sorun</span>
              </p>
            )}
            {hata && <p className="soluk kucuk">{hata}</p>}
          </div>
        </div>
        <div className="dugmeler">
          {d && <button className="dugme metin" onClick={() => setAcik((x) => !x)}>{acik ? 'Ayrıntıyı gizle' : 'Ayrıntı'}</button>}
          <button className="dugme ikincil" disabled={bakiyor} onClick={bak}>{bakiyor ? 'Denetleniyor…' : 'Yeniden denetle'}</button>
        </div>
      </div>
      {d && acik && (
        <ul className="denetim-liste">
          {[...d.sonuclar].sort((x, y) => 'X!✓'.indexOf(x.durum === '✗' ? 'X' : x.durum) - 'X!✓'.indexOf(y.durum === '✗' ? 'X' : y.durum)).map((s) => (
            <li key={s.baslik} className={DURUM_SINIF[s.durum]}>
              <span className="denetim-ikon" aria-hidden>{s.durum}</span>
              <div>
                <b>{s.baslik}</b>
                {s.ayrinti && <span className="denetim-ayrinti">{s.ayrinti}</span>}
                {s.cozum && <span className="denetim-cozum">Çözüm: {s.cozum}</span>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function AyarTasima({ onTurlerDegisti }: { onTurlerDegisti: () => void }) {
  const [mod, setMod] = useState<'birlestir' | 'degistir'>('birlestir')
  const [mesgul, setMesgul] = useState(false)
  const dosyaRef = useRef<HTMLInputElement>(null)

  async function indir() {
    setMesgul(true)
    try {
      const veri = await ayarlariGetir()
      const url = URL.createObjectURL(new Blob([JSON.stringify(veri, null, 1)], { type: 'application/json' }))
      const a = document.createElement('a')
      a.href = url
      a.download = `ses-flag-ayarlar-${new Date().toISOString().slice(0, 10)}.json`
      a.click()
      URL.revokeObjectURL(url)
      bildir('Ayar dosyası indirildi.')
    } catch (e) { bildir(e instanceof Error ? e.message : String(e), 'hata') } finally { setMesgul(false) }
  }

  async function yukle(dosya: File) {
    if (mod === 'degistir' && !window.confirm('Bütün özel türler ve bütün kelime listeleri silinip dosyadaki hâl kurulacak. Devam?')) return
    setMesgul(true)
    try {
      const s = await ayarlariYukle(JSON.parse(await dosya.text()), mod)
      onTurlerDegisti()
      bildir(`Yüklendi: ${s.tur_eklenen} tür eklendi, ${s.tur_guncellenen} güncellendi, ${s.ifade_eklenen} ifade eklendi`
        + (mod === 'degistir' ? ` (önce ${s.silinen_tur} tür, ${s.silinen_ifade} ifade silindi)` : '')
        + '. Eski çağrılar için Kelime Listeleri › Uygula.', 'basari')
    } catch (e) {
      bildir(e instanceof SyntaxError ? 'Dosya okunamadı: geçerli bir JSON ayar dosyası değil.' : e instanceof Error ? e.message : String(e), 'hata')
    } finally { setMesgul(false) }
  }

  return (
    <div className="tasima-kart">
      <div className="tasima-yazi">
        <p>
          Özel flag türleri, anlamdan bul ayarları ve bütün kelime listeleri tek dosyada. Test sunucusunda hazırlayıp
          canlıya yükleyin ya da yedek olarak saklayın.
        </p>
        <div className="secenek-grup" role="radiogroup" aria-label="Yükleme biçimi">
          <button role="radio" aria-checked={mod === 'birlestir'} className={mod === 'birlestir' ? 'secili' : ''} onClick={() => setMod('birlestir')}>
            <b>Birleştir</b><span>Var olanlar kalır, eksikler eklenir</span>
          </button>
          <button role="radio" aria-checked={mod === 'degistir'} className={mod === 'degistir' ? 'secili tehlike' : ''} onClick={() => setMod('degistir')}>
            <b>Değiştir</b><span>Önce hepsi silinir, dosyadaki kurulur</span>
          </button>
          <Yardim>Canlı ayarlar (eşikler, filtreler) bu dosyaya dahil değildir; onları bu sayfadan ayarlayın.</Yardim>
        </div>
      </div>
      <div className="dugmeler">
        <button className="dugme ikincil" disabled={mesgul} onClick={() => void indir()}>Ayarları indir</button>
        <button className="dugme" disabled={mesgul} onClick={() => dosyaRef.current?.click()}>Dosyadan yükle…</button>
        <input ref={dosyaRef} type="file" accept="application/json,.json" hidden
          onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (f) void yukle(f)
          }} />
      </div>
    </div>
  )
}
