import { useEffect, useState } from 'react'
import { flagTurleri, saglikKontrol, type Saglik } from './api'
import { turleriKaydet } from './lib/flagler'
import Analiz from './pages/Analiz'
import FlagArama from './pages/FlagArama'
import KelimeListeleri from './pages/KelimeListeleri'
import VeriInceleme from './pages/VeriInceleme'

type Sayfa = 'analiz' | 'ara' | 'listeler' | 'veri'

export default function App() {
  const [sayfa, setSayfa] = useState<Sayfa>('analiz')
  const [acilacak, setAcilacak] = useState<{ id: string; dosya: string; n: number } | null>(null)
  const [saglik, setSaglik] = useState<Saglik | null | undefined>(undefined)
  const [, setTurSurumu] = useState(0) // özel türler yüklenince/değişince sayfalar yeniden çizilsin
  const turleriYukle = () => {
    flagTurleri().then((t) => { turleriKaydet(t); setTurSurumu((n) => n + 1) }).catch(() => {})
  }
  useEffect(turleriYukle, [])
  useEffect(() => {
    const kontrol = () => saglikKontrol().then(setSaglik)
    kontrol()
    const t = setInterval(kontrol, 15000)
    return () => clearInterval(t)
  }, [])
  const baglanti = saglik === undefined ? 'kontrol' : saglik ? 'canli' : 'yok'
  const baglantiMetni = saglik === undefined ? 'Kontrol ediliyor' : saglik
    ? `API bağlı${saglik.model_surumu === 'yok' ? ' · flag modeli yok' : ''}`
    : 'Backend yok'

  return (
    <div className="uygulama">
      <header className="ust-bar">
        <div className="logo">
          <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden>
            <rect x="2" y="9" width="2.6" height="6" rx="1.3" fill="currentColor" />
            <rect x="6.5" y="5" width="2.6" height="14" rx="1.3" fill="currentColor" />
            <rect x="11" y="2" width="2.6" height="20" rx="1.3" fill="var(--sikayet)" />
            <rect x="15.5" y="6" width="2.6" height="12" rx="1.3" fill="var(--iptal)" />
            <rect x="20" y="9.5" width="2.6" height="5" rx="1.3" fill="var(--kufur)" />
          </svg>
          <span>Ses Flag Tespiti</span>
        </div>
        <nav className="sekmeler" aria-label="Sayfalar">
          <button className={sayfa === 'analiz' ? 'aktif' : ''} onClick={() => setSayfa('analiz')}>Ses Analizi</button>
          <button className={sayfa === 'ara' ? 'aktif' : ''} onClick={() => setSayfa('ara')}>Flag Arama</button>
          <button className={sayfa === 'listeler' ? 'aktif' : ''} onClick={() => setSayfa('listeler')}>Kelime Listeleri</button>
          <button className={sayfa === 'veri' ? 'aktif' : ''} onClick={() => setSayfa('veri')}>Veri İnceleme</button>
        </nav>
        <div className={`baglanti ${baglanti}`} title={saglik ? `STT: ${saglik.stt_motoru ?? '?'} · model: ${saglik.model_surumu ?? '?'}` : undefined}>
          <span className="nokta" />{baglantiMetni}
        </div>
      </header>
      <main className="icerik">
        {/* İki sayfa da bağlı kalır; sekme değişince yüklenen veri kaybolmaz */}
        <div hidden={sayfa !== 'analiz'}><Analiz acilacak={acilacak} /></div>
        <div hidden={sayfa !== 'ara'}>
          <FlagArama cagriAc={(id, dosya) => { setAcilacak((x) => ({ id, dosya, n: (x?.n ?? 0) + 1 })); setSayfa('analiz') }} />
        </div>
        <div hidden={sayfa !== 'listeler'}>{sayfa === 'listeler' && <KelimeListeleri onDegisti={turleriYukle} anlamAcik={!!saglik?.anlam}
          cagriAc={(id, dosya) => { setAcilacak((x) => ({ id, dosya, n: (x?.n ?? 0) + 1 })); setSayfa('analiz') }} />}</div>
        <div hidden={sayfa !== 'veri'}><VeriInceleme /></div>
      </main>
      <footer className="alt-bilgi">
        Ses tanıma: Whisper (MIT; yedek: Powered by mihu) · Konuşmacı ayırma: pyannote, WeSpeaker · Eğitim verisi: YODAS (CC BY 3.0) ve diğerleri — ayrıntı NOTICE.md
      </footer>
    </div>
  )
}
