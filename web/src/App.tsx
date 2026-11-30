import { useState } from 'react'
import { DEMO_MODU } from './api'
import Analiz from './pages/Analiz'
import VeriInceleme from './pages/VeriInceleme'

type Sayfa = 'analiz' | 'veri'

export default function App() {
  const [sayfa, setSayfa] = useState<Sayfa>('analiz')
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
          <button className={sayfa === 'veri' ? 'aktif' : ''} onClick={() => setSayfa('veri')}>Veri İnceleme</button>
        </nav>
        <div className={`baglanti ${DEMO_MODU ? 'demo' : 'canli'}`}>
          <span className="nokta" />{DEMO_MODU ? 'Demo modu' : 'API bağlı'}
        </div>
      </header>
      <main className="icerik">
        {/* İki sayfa da bağlı kalır; sekme değişince yüklenen veri kaybolmaz */}
        <div hidden={sayfa !== 'analiz'}><Analiz /></div>
        <div hidden={sayfa !== 'veri'}><VeriInceleme /></div>
      </main>
    </div>
  )
}
