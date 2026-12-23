/** Backend istemcisi: adres, API anahtarı, zaman aşımlı istek ve arka plan görevi izleme. */

/**
 * Backend adresi. Boşsa aynı adres kullanılır (geliştirmede Vite /api isteklerini localhost:8001'e aktarır,
 * bkz. vite.config.ts). Farklı sunucu için web/.env:  VITE_API_URL=http://sunucu:8000
 */
export const API_URL: string = import.meta.env.VITE_API_URL ?? ''


export class BackendYokHatasi extends Error {}

/** API anahtarı (backend'de API_ANAHTARI/OKUR_ANAHTARI tanımlıysa gerekir). Sekme kapanınca unutulur. */
const ANAHTAR_YERI = 'flag-api-anahtari'
function anahtar(): string | null {
  try {
    return sessionStorage.getItem(ANAHTAR_YERI)
  } catch {
    return null
  }
}
function anahtarKaydet(a: string | null) {
  try {
    if (a) sessionStorage.setItem(ANAHTAR_YERI, a)
    else sessionStorage.removeItem(ANAHTAR_YERI)
  } catch {
    /* depolama yoksa yalnız bu istek için kullanılır */
  }
}

export async function istek<T>(yol: string, init?: RequestInit, zamanAsimiMs = 30000, ikinciDeneme = false): Promise<T> {
  let cevap: Response
  try {
    const basliklar = new Headers(init?.headers)
    const a = anahtar()
    if (a) basliklar.set('Authorization', `Bearer ${a}`)
    cevap = await fetch(`${API_URL}${yol}`, { ...init, headers: basliklar, signal: AbortSignal.timeout(zamanAsimiMs) })
  } catch {
    throw new BackendYokHatasi(
      "Backend'e ulaşılamadı. Sunucuyu başlat: cd backend && uvicorn flagapi.api:app --port 8001",
    )
  }
  const tip = cevap.headers.get('content-type') ?? ''
  if (!cevap.ok && [502, 503, 504].includes(cevap.status) && !tip.includes('json')) {
    // ara sunucu (Vite proxy, nginx) var ama arkasındaki backend kapalı
    throw new BackendYokHatasi(
      "Backend'e ulaşılamadı. Sunucuyu başlat: cd backend && uvicorn flagapi.api:app --port 8001",
    )
  }
  if (cevap.status === 401 && !ikinciDeneme) {
    anahtarKaydet(null)
    const girilen = window.prompt('Bu sunucu API anahtarı istiyor. Anahtarı gir:')
    if (girilen) {
      anahtarKaydet(girilen.trim())
      return istek<T>(yol, init, zamanAsimiMs, true)
    }
  }
  if (!cevap.ok) {
    const govde = tip.includes('json') ? ((await cevap.json()) as { detail?: unknown }).detail : await cevap.text()
    throw new Error(`Sunucu hatası (${cevap.status}): ${typeof govde === 'string' ? govde : JSON.stringify(govde)}`)
  }
  if (!tip.includes('json')) throw new BackendYokHatasi('Bu adreste backend yok (JSON yerine sayfa döndü).')
  return cevap.json() as Promise<T>
}


/** Arka plan görevi (sunucuda işçi çalıştırır): yeniden flag'leme, anlam önizleme… */
export interface GorevDurumu {
  id: string
  tur: string
  durum: 'sirada' | 'calisiyor' | 'bitti' | 'hata'
  ilerleme: Record<string, unknown>
  sonuc: unknown
  hata: string | null
}

/** Görev başlatan istek: kısa sürerse sonuç hemen gelir; sürerse sunucu 202 + görev kimliği döner, burada izlenir. */
export async function gorevIstegi<T>(yol: string, init: RequestInit, enCokMs = 10 * 60_000): Promise<T> {
  const ilk = await istek<T | { gorev_id: string; durum: string }>(yol, init)
  if (!ilk || typeof ilk !== 'object' || !('gorev_id' in ilk)) return ilk as T
  const son = Date.now() + enCokMs
  while (Date.now() < son) {
    await new Promise((r) => setTimeout(r, 1000))
    const g = await istek<GorevDurumu>(`/api/gorevler/${ilk.gorev_id}`)
    if (g.durum === 'bitti') return g.sonuc as T
    if (g.durum === 'hata') throw new Error(g.hata ?? 'görev başarısız')
  }
  throw new Error('görev çok uzun sürdü; sonucu daha sonra tekrar deneyin')
}

export const JSON_BASLIK = { 'Content-Type': 'application/json' }
