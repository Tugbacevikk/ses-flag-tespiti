import { useEffect, useState } from 'react'
import { flagTurleri, saglikKontrol, type Saglik } from './api'
import { turleriKaydet } from './lib/flagler'
import Analiz from './pages/Analiz'
import FlagArama from './pages/FlagArama'
import KelimeListeleri from './pages/KelimeListeleri'
import Sistem from './pages/Sistem'
import VeriInceleme from './pages/VeriInceleme'
import { Bildirimler } from './lib/bildirim'

type Sayfa = 'analiz' | 'ara' | 'listeler' | 'veri' | 'sistem'

export default function App() {
  const [sayfa, setSayfa] = useState<Sayfa>('analiz')
  const [acilacak, setAcilacak] = useState<{ id: string; dosya: string; n: number; bas?: number } | null>(null)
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
    ? `Sunucu bağlı${saglik.model_surumu === 'yok' ? ' · flag modeli yok' : ''}`
    : 'Sunucuya ulaşılamıyor'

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
          <button className={sayfa === 'sistem' ? 'aktif' : ''} onClick={() => setSayfa('sistem')}>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden className="sekme-ikon">
              <circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" />
            </svg>
            Sistem
          </button>
        </nav>
        <div className={`baglanti ${baglanti}`} title={saglik ? `STT: ${saglik.stt_motoru ?? '?'} · model: ${saglik.model_surumu ?? '?'}` : undefined}>
          <span className="nokta" />{baglantiMetni}
        </div>
      </header>
      <main className="icerik">
        {/* İki sayfa da bağlı kalır; sekme değişince yüklenen veri kaybolmaz */}
        <div hidden={sayfa !== 'analiz'}><Analiz acilacak={acilacak} /></div>
        <div hidden={sayfa !== 'ara'}>
          <FlagArama cagriAc={(id, dosya, bas) => { setAcilacak((x) => ({ id, dosya, bas, n: (x?.n ?? 0) + 1 })); setSayfa('analiz') }} />
        </div>
        <div hidden={sayfa !== 'listeler'}>{sayfa === 'listeler' && <KelimeListeleri onDegisti={turleriYukle} anlamAcik={!!saglik?.anlam}
          cagriAc={(id, dosya) => { setAcilacak((x) => ({ id, dosya, n: (x?.n ?? 0) + 1 })); setSayfa('analiz') }} />}</div>
        <div hidden={sayfa !== 'veri'}><VeriInceleme /></div>
        <div hidden={sayfa !== 'sistem'}>{sayfa === 'sistem' && <Sistem onTurlerDegisti={turleriYukle} />}</div>
      </main>
      <Bildirimler />
      <footer className="alt-bilgi">
        Ses tanıma: Whisper (MIT; yedek: Powered by mihu) · Konuşmacı ayırma: pyannote, WeSpeaker · Eğitim verisi: YODAS (CC BY 3.0) ve diğerleri — ayrıntı NOTICE.md
      </footer>
    </div>
  )
}
