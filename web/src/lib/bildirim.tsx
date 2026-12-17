import { useEffect, useState } from 'react'

/** Kısa süreli bildirimler (sağ alt köşe). Herhangi bir yerden: bildir('Kaydedildi'). */
export type BildirimTuru = 'basari' | 'hata' | 'bilgi'
interface Bildirim { id: number; metin: string; tur: BildirimTuru }

let sayac = 0
const dinleyiciler = new Set<(b: Bildirim) => void>()

export function bildir(metin: string, tur: BildirimTuru = 'basari') {
  const b = { id: ++sayac, metin, tur }
  dinleyiciler.forEach((d) => d(b))
}

const IKON: Record<BildirimTuru, string> = { basari: '✓', hata: '!', bilgi: 'i' }

export function Bildirimler() {
  const [liste, setListe] = useState<Bildirim[]>([])
  useEffect(() => {
    const ekle = (b: Bildirim) => {
      setListe((x) => [...x.slice(-3), b])
      setTimeout(() => setListe((x) => x.filter((y) => y.id !== b.id)), b.tur === 'hata' ? 8000 : 4000)
    }
    dinleyiciler.add(ekle)
    return () => { dinleyiciler.delete(ekle) }
  }, [])
  return (
    <div className="bildirimler" role="status" aria-live="polite">
      {liste.map((b) => (
        <div key={b.id} className={`bildirim ${b.tur}`}>
          <span className="bildirim-ikon" aria-hidden>{IKON[b.tur]}</span>
          <span>{b.metin}</span>
          <button className="bildirim-kapat" aria-label="Kapat" onClick={() => setListe((x) => x.filter((y) => y.id !== b.id))}>×</button>
        </div>
      ))}
    </div>
  )
}

/** Küçük "?" yardım balonu: üzerine gelince ya da odaklanınca açıklama gösterir. */
export function Yardim({ children }: { children: React.ReactNode }) {
  return (
    <span className="yardim" tabIndex={0} aria-label="Açıklama">
      ?
      <span className="yardim-balon" role="tooltip">{children}</span>
    </span>
  )
}
