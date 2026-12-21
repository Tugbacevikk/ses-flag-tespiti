import { useRef, useState } from 'react'
import { KABUL } from './ortak'
import { KayitliCagrilar } from './KayitliCagrilar'

export function Yukleme({ onSec, onAc, hata }: {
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
