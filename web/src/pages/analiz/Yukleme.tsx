import { useRef, useState } from 'react'
import { KABUL } from './ortak'
import { KayitliCagrilar } from './KayitliCagrilar'

export function Yukleme({ onSec, onAc, hata }: {
  onSec: (f: File | null) => void; onAc: (id: string, ad: string | null) => void; hata: string | null
}) {
  const [surukle, setSurukle] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  return (
    <div className="giris">
      <KayitliCagrilar onAc={onAc} />
      <aside className="giris-yan" aria-label="Yeni çağrı">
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
          onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), input.current?.click())}
        >
          <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden>
            <path d="M12 3v12M7 8l5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <h2>{surukle ? 'Bırakınca analiz başlar' : 'Çağrı kaydı yükle'}</h2>
          <p className="soluk">Sürükleyip bırak ya da seçmek için tıkla<br />WAV, MP3, M4A, OGG, FLAC</p>
          <input ref={input} type="file" accept={KABUL} hidden onChange={(e) => e.target.files?.[0] && onSec(e.target.files[0])} />
        </div>
        {hata && <div className="hata">{hata}</div>}
        <button className="dugme ikincil ornek-dugme" onClick={() => onSec(null)}
          title="Uydurma bir çağrı açılır; gerçek analiz için dosya yükleyin">Örnek çağrıyı aç</button>
        <div className="nasil">
          <h3>Bir çağrıda ne olur?</h3>
          <ol>
            <li>Müşteri ve temsilci ayrılır, konuşma yazıya çevrilir.</li>
            <li>Şikâyet, iptal, küfür, iade ve tanımladığınız türler işaretlenir.</li>
            <li>Her flag'i dinleyip doğru ya da yanlış diye işaretlersiniz; model bundan öğrenir.</li>
          </ol>
        </div>
      </aside>
    </div>
  )
}
