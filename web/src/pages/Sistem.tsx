import { useEffect, useRef, useState } from 'react'
import { ayarlariGetir, ayarlariYukle, sistemAyarlari, sistemKontrolu, type KontrolSonucu, type SistemAyarlari } from '../api'
import { Yardim, bildir } from '../lib/bildirim'

/** Sistem sayfası: durum denetimi ve kurulumda belirlenen (salt okunur) ayarlar. Değişen ayarlar: Ayarlar sayfası. */
export default function Sistem({ ayarlaraGit }: { ayarlaraGit: () => void }) {
  const [veri, setVeri] = useState<SistemAyarlari | null>(null)
  const [hata, setHata] = useState<string | null>(null)
  useEffect(() => {
    sistemAyarlari().then((v) => { setVeri(v); setHata(null) }).catch((e: Error) => setHata(e.message))
  }, [])
  const degisen = veri?.canli.filter((a) => a.degisti).length ?? 0

  return (
    <div className="sistem">
      <header className="sayfa-baslik">
        <div>
          <h1>Sistem</h1>
          <p className="soluk">Sunucunun durumu ve kurulumda belirlenen ayarlar. Bunlar ortam değişkenleriyle değişir; eşikler,
            filtreler ve saklama süreleri Ayarlar sayfasındadır.</p>
        </div>
      </header>

      <DurumKarti />

      <div className="sistem-ayar-bag">
        <span>Eşikler, filtreler, yükleme sınırı ve saklama süreleri
          {veri && <span className="soluk"> · {degisen ? `${degisen} ayar varsayılandan farklı` : 'hepsi varsayılan'}</span>}</span>
        <button className="dugme ikincil" onClick={ayarlaraGit}>Ayarlara git</button>
      </div>

      {hata && <div className="hata">{hata}</div>}
      {!veri && !hata && <div className="iskelet-kart" aria-busy="true" />}

      {veri && (
        <section className="ayar-grup">
          <h2>Kurulum ayarları <span className="soluk kucuk">salt okunur · ortam değişkeniyle ayarlanır</span></h2>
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

export function AyarTasima({ onTurlerDegisti }: { onTurlerDegisti: () => void }) {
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
          <Yardim>Eşikler, filtreler ve saklama süreleri bu dosyaya dahil değildir; onları bu sayfadaki bölümlerden ayarlayın.</Yardim>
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
